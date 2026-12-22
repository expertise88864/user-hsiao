#!/usr/bin/env python3
"""One review per pull request (user decision 2026-10-15).

Reviews the whole PR range merge-base(main, head)..head with the repository's
read-only Gemini wrapper tools/gemini_review.py (Gemini 4 Neon since 2026-12-19, high since 2026-12-23,
model and read-only run verified by the wrapper),
then records the outcome on GitHub instead of in commits:

* a PR comment with the verdict, exact base/head SHAs, session and findings;
* a commit status ``gemini-review/gemini-4-neon-high`` on the exact head SHA, which
  ``_delivery.py`` checks before promoting that SHA to main.

Usage (clean checkout of the exact, already pushed codex/* head):
    python tools/pr_review.py                       # first round; opens the PR if missing
    python tools/pr_review.py --resume              # after fixing CONFIRMED findings
    python tools/pr_review.py --mode deep --ctx task.txt
    python tools/pr_review.py --pr 12               # backfill a PR (HEAD must equal its head)
    python tools/pr_review.py --pr 12 --checkout DIR  # backfill with THIS checkout's tooling, reviewing DIR
    python tools/pr_review.py --pending             # list PRs whose head is not approved
    python tools/pr_review.py --retry-record        # re-post a verdict GitHub did not accept
    python tools/pr_review.py --resume --rebuttal r.txt  # once per head: evidence for REJECTED findings

Backfilling a PR published under an older review rule must not run that PR's own
(old) wrapper and verifier: check its head out in a separate worktree
(``git worktree add --detach DIR <head>``) and run the CURRENT tool against it with
``--checkout DIR``. The tooling (this file, the wrapper, _delivery_policy.json) comes from
the checkout the command runs in; every git call and the clean-tree check use DIR. The
``.codex-review`` state stays in this tooling checkout, where tools/gemini_review.py keeps it
(it reviews DIR through CODEX_REVIEW_TARGET, which must be a worktree of this repository).

Exit codes: 0 APPROVE, 2 REQUEST_CHANGES, 3 quota pending, 1 blocked/error.
Quota pending is not approval; rerun when quota returns (same PR, same head).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
CONTEXT = "gemini-review/gemini-4-neon-high"   # 使用者 2026-12-23:xhigh 太花額度,改 high
# Statuses recorded before the 2026-12-19 switch (gpt-6.3-astra / medium), the 2026-12-12
# switch (gpt-6.2-astra / medium) and the 2026-11-18 switch (gpt-6.1-sol / xhigh). A success
# under one of these is an APPROVE by the model in force at the time and still counts as
# reviewed for --pending (never for promotion: _delivery.py reads CONTEXT only); their
# quota-pending is re-reviewed with the current model. New verdicts go only under CONTEXT.
PAST_CONTEXTS = ("gemini-review/gemini-4-neon-xhigh", "codex-review/gpt-6.3-astra", "codex-review/gpt-6.2-astra", "codex-review/gpt-6.1-sol")
MODEL = "gemini-4-neon"
EFFORT = "high"
MARKER = "<!-- codex-pr-review -->"
# Set by --checkout: the separate work tree being reviewed. None = the tooling checkout (ROOT).
CHECKOUT: Path | None = None
SHA = re.compile(r"^[0-9a-f]{40}$")
# Conversation ids written by tools/gemini_review.py.
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
QUOTA = re.compile(r"usage limit|rate limit|try again at|quota", re.I)
BASE_IN_STATUS = re.compile(r"base=([0-9a-f]{40})")
# A quota/usage message that still says it is retrying did not end the run.
RETRYING = re.compile(r"retry|retrying|reconnect", re.I)
# Wording of an exhausted plan, as opposed to a transient rate limit.
EXHAUSTED = re.compile(r"usage limit|try again at|quota exceeded|insufficient_quota", re.I)
MAX_COMMENT = 60000
# Diff markers, indented or not (same pattern as the wrapper's rebuttal check): a rebuttal
# is evidence text and must never smuggle a patch into the reviewer prompt.
DIFF_MARKER = re.compile(r"^[ \t]*(diff --git[ \t]|@@|index [0-9a-f]+\.\.|(?:---|\+\+\+)[ \t]+\S)", re.M)


class Blocked(RuntimeError):
    pass


def repo_dir() -> Path:
    """The work tree under review: --checkout when given, otherwise this tooling checkout."""
    return CHECKOUT or ROOT


def state_dir() -> Path:
    """Review state (.codex-review): always this tooling checkout, where the wrapper writes it."""
    return ROOT / ".codex-review"


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo_dir(), text=True, encoding="utf-8").strip()


def origin_url(directory: Path) -> str:
    result = subprocess.run(["git", "-C", str(directory), "remote", "get-url", "origin"],
                            capture_output=True, text=True, encoding="utf-8")
    url = result.stdout.strip() if result.returncode == 0 else ""
    return re.sub(r"(\.git)?/*$", "", url).lower()


def common_dir(directory: Path) -> Path | None:
    result = subprocess.run(["git", "-C", str(directory), "rev-parse", "--path-format=absolute",
                             "--git-common-dir"], capture_output=True, text=True, encoding="utf-8")
    return Path(result.stdout.strip()).resolve() if result.returncode == 0 and result.stdout.strip() else None


def use_checkout(directory: str) -> None:
    """Validate --checkout DIR (a work tree of this same repository) and select it."""
    global CHECKOUT
    path = Path(directory).resolve()
    inside = subprocess.run(["git", "-C", str(path), "rev-parse", "--is-inside-work-tree"],
                            capture_output=True, text=True, encoding="utf-8")
    if not path.is_dir() or inside.returncode != 0 or inside.stdout.strip() != "true":
        raise Blocked(f"--checkout is not a git work tree: {path}")
    top = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"],
                         capture_output=True, text=True, encoding="utf-8").stdout.strip()
    if not top or Path(top).resolve() != path:
        raise Blocked(f"--checkout must be the root of its work tree: {top or path}")
    mine, theirs = origin_url(ROOT), origin_url(path)
    if not mine or mine != theirs:
        raise Blocked("--checkout belongs to a different repository (origin remote differs)")
    # tools/gemini_review.py reviews DIR only when it shares this checkout's git directory
    # (a `git worktree add` of this repository); refuse a separate clone here, before any review.
    if common_dir(path) != common_dir(ROOT):
        raise Blocked("--checkout must be a worktree of this checkout (git worktree add --detach DIR <head>), "
                      "not a separate clone")
    CHECKOUT = path


def repository() -> str:
    repo = json.loads((ROOT / "_delivery_policy.json").read_text(encoding="utf-8"))["repository"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise Blocked("Invalid repository in _delivery_policy.json")
    return repo


def token() -> str:
    value = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if value:
        return value
    result = subprocess.run(
        ["git", "credential", "fill"], cwd=ROOT, input="protocol=https\nhost=github.com\n\n",
        text=True, capture_output=True, timeout=30,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "Never"},
    )
    found = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line).get("password", "")
    if result.returncode != 0 or not found:
        raise Blocked("No GitHub credential available (git credential helper or GH_TOKEN)")
    return found


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise Blocked("GitHub API redirects are not accepted")


class API:
    def __init__(self, repo: str):
        self.repo = repo
        self.base = "https://api.github.com/repos/" + repo
        self.auth = token()

    def call(self, method: str, path: str, body: dict | None = None):
        if not path.startswith("/") or "://" in path:
            raise Blocked("Only relative repository API paths are accepted")
        request = urllib.request.Request(
            self.base + path, method=method,
            data=None if body is None else json.dumps(body).encode("utf-8"),
            headers={"Authorization": "Bearer " + self.auth, "User-Agent": "pr-review",
                     "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
        try:
            with urllib.request.build_opener(NoRedirect).open(request, timeout=60) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise Blocked(f"GitHub API {method} {path}: HTTP {exc.code} {exc.read()[:300]!r}") from exc
        return json.loads(raw) if raw else None


def bash() -> str:
    """Git for Windows' bash; System32\\bash.exe is WSL and cannot run the wrapper."""
    if os.name == "nt":
        exec_path = Path(git("--exec-path"))
        for parent in exec_path.parents:
            candidate = parent / "bin" / "bash.exe"
            if candidate.is_file():
                return str(candidate)
    found = shutil.which("bash")
    if not found:
        raise Blocked("bash not found")
    return found


def wrapper() -> str:
    for rel in ("tools/gemini_review.py", "scripts/gemini_review.py"):
        if (ROOT / rel).is_file():
            return rel
    raise Blocked("No Gemini review wrapper (tools/ or scripts/gemini_review.py) in this repository")


def find_pr(api: API, branch: str, number: int | None) -> dict | None:
    if number:
        return api.call("GET", f"/pulls/{number}")
    owner = api.repo.split("/")[0]
    rows = api.call("GET", f"/pulls?state=open&base=main&head={owner}:{branch}")
    return rows[0] if rows else None


def open_pr(api: API, branch: str, base: str, head: str) -> dict:
    subjects = git("log", "--reverse", "--format=%s", f"{base}..{head}").splitlines()
    title = subjects[0] if len(subjects) == 1 else (subjects[0] if subjects else branch)
    body = ("Opened by tools/pr_review.py for one whole-PR review "
            f"(`{MODEL}` / `{EFFORT}`, read-only). The verdict is posted below and as the "
            f"`{CONTEXT}` commit status on the exact head SHA.\n\nCommits:\n"
            + "\n".join(f"- {s}" for s in subjects)
            + "\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)")
    return api.call("POST", "/pulls", {"title": title[:200], "head": branch, "base": "main", "body": body})


def provider_quota_error(raw: str) -> bool:
    """Quota only from the CLI's own terminal error, never from reviewed content.

    Agent messages and command output (for example a diff mentioning "quota")
    arrive as other JSON events and must not turn a failure into quota-pending.
    Quota-pending needs affirmative evidence that quota ended the run: the CLI's
    last output (wrapper lines aside) must itself be a quota error. A rate limit
    the CLI recovered from, followed by more activity, another error, a crash
    line or silence, is an ERROR (fail closed), never publishable quota-pending.
    The last line must also be terminal: a `turn.failed` event naming quota, or an
    error stating the plan is exhausted (usage limit / try again at); anything
    still retrying, or a bare transient rate-limit error, is not."""
    lines = [line.strip() for line in raw.splitlines()]
    lines = [line for line in lines if line and not line.startswith(("[codex-review]", "[gemini-review]"))]
    if not lines:
        return False
    text = lines[-1]
    try:
        event = json.loads(text)
    except ValueError:
        event = None
    if isinstance(event, dict):
        kind = event.get("type")
        if kind not in ("error", "turn.failed"):
            return False
        text = json.dumps(event.get("message") or event.get("error") or "", ensure_ascii=False)
        failed_turn = kind == "turn.failed"
    elif text.upper().startswith("ERROR"):
        failed_turn = False
    else:
        return False
    if RETRYING.search(text):
        return False
    return bool((QUOTA if failed_turn else EXHAUSTED).search(text))


def run_review(mode: str, base: str, head: str, ctx: str | None,
               resume_session: str | None, previous_head: str | None = None,
               rebuttal: str | None = None) -> tuple[str, str, str]:
    """Return (verdict, session_id, last_message)."""
    env = {**os.environ, "CODEX_REVIEW_TIP": head, "CODEX_REVIEW_BASE": base}
    env.pop("CODEX_REVIEW_PREV_TIP", None)
    env.pop("CODEX_REVIEW_REBUTTAL_FILE", None)
    if resume_session and previous_head:
        # The wrapper must review every change since the last verdict, not only fixes.
        env["CODEX_REVIEW_PREV_TIP"] = previous_head
    if resume_session and rebuttal:
        # Evidence for findings Claude Code REJECTED; the reviewer re-checks it itself.
        env["CODEX_REVIEW_REBUTTAL_FILE"] = rebuttal
    # The wrapper always comes from the tooling checkout (ROOT), so a backfill of an old head
    # is judged by the current rule; CODEX_REVIEW_TARGET says which work tree is reviewed.
    env.pop("CODEX_REVIEW_REPO", None)
    env.pop("CODEX_REVIEW_TARGET", None)
    if CHECKOUT is not None:
        env["CODEX_REVIEW_TARGET"] = str(CHECKOUT)
    args = [sys.executable, "-X", "utf8", (ROOT / wrapper()).as_posix()]
    args += ["resume", resume_session] if resume_session else [mode, base]
    args += [ctx] if ctx else []  # updated context reaches the reviewer on resume too
    state = state_dir()
    # A wrapper that refuses before calling the CLI leaves the previous round's
    # files behind; they must never be read as this head's verdict or quota error.
    for stale in ("last_message.txt", "last_raw.log"):
        (state / stale).unlink(missing_ok=True)
    rc = subprocess.run(args, cwd=repo_dir(), env=env, stdin=subprocess.DEVNULL).returncode
    message = (state / "last_message.txt").read_text(encoding="utf-8", errors="replace") \
        if (state / "last_message.txt").is_file() else ""
    raw = (state / "last_raw.log").read_text(encoding="utf-8", errors="replace") \
        if (state / "last_raw.log").is_file() else ""
    session = (state / "last_session_id").read_text(encoding="utf-8").strip() \
        if (state / "last_session_id").is_file() else "unavailable"
    if rc == 0:
        return "APPROVE", session, message
    if rc == 2:
        return "REQUEST_CHANGES", session, message
    if not message.strip() and (rc == 4 or provider_quota_error(raw)):
        # rc 4: tools/gemini_review.py saw the CLI end on a quota/rate-limit error with no result.
        return "QUOTA_PENDING", session, raw[-2000:]
    return "ERROR", session, message or raw[-2000:]


def record(api: API, pr: dict, verdict: str, base: str, head: str, session: str,
           message: str, resume: bool, rebuttal: bool = False) -> None:
    state = {"APPROVE": "success", "REQUEST_CHANGES": "failure",
             "QUOTA_PENDING": "pending", "ERROR": "error"}[verdict]
    prefix = "quota-pending" if verdict == "QUOTA_PENDING" else verdict
    api.call("POST", f"/statuses/{head}", {
        "state": state, "context": CONTEXT,
        "description": f"{prefix} base={base}"[:140],
        "target_url": pr["html_url"]})
    findings = message.strip() or "(no review message)"
    if len(findings) > MAX_COMMENT:
        findings = findings[:MAX_COMMENT] + "\n\n…(truncated)"
    note = {"QUOTA_PENDING": "Gemini quota exhausted. **Pending is not approval**; rerun "
                             "`python tools/pr_review.py` on this head when quota returns.",
            "ERROR": "Review did not produce a verified verdict; this round does not count."}.get(verdict, "")
    body = (f"{MARKER}\n### Gemini PR review: **{verdict}**\n\n"
            f"| | |\n|---|---|\n| model / effort | `{MODEL}` / `{EFFORT}` (read-only, identity verified) |\n"
            f"| range | `{base}..{head}` |\n| round | {('resume + rebuttal' if rebuttal else 'resume') if resume else 'first'} |\n"
            f"| session | `{session}` |\n\n"
            + (note + "\n\n" if note else "")
            + "Findings are validated by Claude Code before any fix (CONFIRMED / REJECTED / UNCERTAIN).\n\n"
            + "<details><summary>Review output</summary>\n\n```text\n"
            + findings.replace("```", "ˋˋˋ") + "\n```\n</details>")
    api.call("POST", f"/issues/{pr['number']}/comments", {"body": body})


def owner_statuses(api: API, sha: str, context: str) -> list:
    owner = api.repo.split("/")[0].lower()
    rows = api.call("GET", f"/commits/{sha}/statuses?per_page=100") or []
    return [s for s in rows if s.get("context") == context
            and str(s.get("creator", {}).get("login", "")).lower() == owner]


def reviewed_base(api: API, sha: str) -> str:
    """Base of the newest owner review status on this head (any verdict), or ''.

    The current context is consulted first, then the pre-switch contexts, so a backfill
    recovers the original base from an old quota-pending (or other) status."""
    for context in (CONTEXT, *PAST_CONTEXTS):
        for status in sorted(owner_statuses(api, sha, context), key=lambda s: s["id"], reverse=True):
            match = BASE_IN_STATUS.search(str(status.get("description", "")))
            if match:
                return match.group(1)
    return ""


def latest_status(api: API, sha: str) -> dict | None:
    """The owner status that decides whether this head still needs a review.

    The newest owner status under the current context decides (a success only if that
    newest one is a success, so a newer quota-pending or failure is not hidden by an older
    APPROVE). Only with no current-context status at all does the newest owner status under a
    pre-switch context decide; its success is an APPROVE by the model in force at the time."""
    for context in (CONTEXT, *PAST_CONTEXTS):
        rows = owner_statuses(api, sha, context)
        if rows:
            return max(rows, key=lambda s: s["id"])
    return None


def all_prs(api: API) -> list:
    rows = []
    for page in range(1, 51):
        batch = api.call("GET", f"/pulls?state=all&base=main&per_page=100&page={page}") or []
        rows.extend(batch)
        if len(batch) < 100:
            return rows
    raise Blocked("More than 5000 PRs; pending list would be incomplete")


# Before 2026-10-15 every commit was reviewed on its own and the verdict lived in its
# trailers: "...: passed", or "Claude-Opus-5-Review: pending" later cleared by an
# audit commit naming it ("Claude-Opus-5-Reviewed-Commit: <sha>"). Such PRs are
# reviewed; they just predate the per-PR status this tool records.
LEGACY_PASSED = re.compile(r"^(?:Claude-Opus-5-Review|Codex-Review): passed\s*$", re.M)
LEGACY_PENDING = re.compile(r"^Claude-Opus-5-Review: pending\s*$", re.M)
LEGACY_AUDIT = re.compile(r"^Claude-Opus-5-Reviewed-Commit: ([0-9a-f]{40})\s*$", re.M)


def legacy_reviewed(commits: list, audited: set) -> bool:
    """True when every commit of a PR carries pre-2026-10-15 per-commit review evidence."""
    def ok(c: dict) -> bool:
        msg = c["commit"]["message"]
        return bool(LEGACY_PASSED.search(msg) or LEGACY_AUDIT.search(msg)
                    or (LEGACY_PENDING.search(msg) and c["sha"] in audited))
    return bool(commits) and all(ok(c) for c in commits)


def pr_commits(api: API, number: int, expected: int) -> list | None:
    """Every commit of a PR, or None when the full list cannot be read (GitHub stops
    listing at 250 commits); such a PR is never excluded from the pending list."""
    rows = []
    for page in range(1, 4):
        batch = api.call("GET", f"/pulls/{number}/commits?per_page=100&page={page}") or []
        rows.extend(batch)
        if len(batch) < 100:
            break
    return rows if rows and len(rows) == expected else None


def list_pending(api: API) -> int:
    rows = all_prs(api)
    subprocess.run(["git", "fetch", "--no-tags", "-q", "origin", "main"], cwd=repo_dir(), check=True)
    audited = set(LEGACY_AUDIT.findall(git("log", "FETCH_HEAD", "--format=%B")))
    count = legacy = unshipped = 0
    for pr in rows:
        head = pr["head"]["sha"]
        status = latest_status(api, head)
        if status and status["state"] == "success":
            continue
        if not pr.get("merged_at") and pr["state"] == "closed":
            unshipped += 1  # closed without merging: nothing of it reached main
            continue
        if pr.get("merged_at") and legacy_reviewed(
                pr_commits(api, pr["number"], int(api.call("GET", f"/pulls/{pr['number']}")["commits"])) or [],
                audited):
            legacy += 1
            continue
        label = status["description"] if status else "never reviewed"
        merged = "merged" if pr.get("merged_at") else pr["state"]
        print(f"#{pr['number']} [{merged}] {head[:12]} {label} — {pr['title']}")
        count += 1
    print(f"{count} PR(s) without an APPROVE status on their head "
          f"(not listed: {legacy} reviewed per commit before 2026-10-15, "
          f"{unshipped} closed without merging)")
    return 0


def resume_base(saved: dict, head: str, rebuttal: bool = False) -> str | None:
    """The head of the last verdict in this session; a resume reviews saved..head.

    An unchanged head may resume only with a rebuttal of a REQUEST_CHANGES verdict
    (user decision 2026-10-15), once per head; it then returns None (nothing new
    to review, only the rejected findings to re-examine)."""
    previous = str(saved.get("head", ""))
    if not SHA.fullmatch(previous):
        raise Blocked("The recorded review has no reviewed head; run a first round")
    if rebuttal and previous != head:
        # A rebuttal answers the verdict on this exact head; new commits get an ordinary
        # --resume first, and its verdict is what may then be rebutted (once).
        raise Blocked("--rebuttal only answers the last verdict on this unchanged head; "
                      "run --resume for the new commits first")
    if previous == head:
        if not rebuttal:
            raise Blocked("No new commits since the last verdict; push the fixes, or pass "
                          "--rebuttal with evidence for REJECTED findings")
        if saved.get("verdict") != "REQUEST_CHANGES":
            raise Blocked("Only a REQUEST_CHANGES verdict can be rebutted")
        if saved.get("rebutted_head") == head:
            raise Blocked("This head was already rebutted once; change the code or accept the findings")
        return None
    if subprocess.run(["git", "merge-base", "--is-ancestor", previous, head], cwd=repo_dir()).returncode != 0:
        raise Blocked("The last reviewed head is not an ancestor of this head; run a first round")
    return previous


def finish(api: API, pr: dict, entry: dict, binding: Path, unrecorded: Path) -> int:
    verdict, head = entry["verdict"], entry["head"]
    record(api, pr, verdict, entry["base"], head, entry["session"], entry["message"],
           entry["resume"], entry.get("rebuttal", False))
    if verdict in ("APPROVE", "REQUEST_CHANGES"):
        # Remember the head this session last judged, only once GitHub has the verdict;
        # the next --resume reviews every commit after it (fixes and anything else).
        binding.write_text(json.dumps({"repo": api.repo, "pr": pr["number"],
                                       "session": entry["bound_session"], "head": head,
                                       "verdict": verdict, "model": entry.get("model"),
                                       "effort": entry.get("effort"), "context": entry.get("context"),
                                       "prompt_verified": entry.get("prompt_verified") is True,
                                       "rebutted_head": head if entry.get("same_head_rebuttal") else ""}),
                           encoding="utf-8")
    unrecorded.unlink(missing_ok=True)
    print(f"[pr-review] {verdict} recorded on PR #{pr['number']} and status {CONTEXT}@{head[:12]}")
    return {"APPROVE": 0, "REQUEST_CHANGES": 2, "QUOTA_PENDING": 3}.get(verdict, 1)


def provenance_matches(entry: dict) -> bool:
    """True when an unrecorded verdict was produced under the review rule now in force.
    A review verdict also needs the wrapper's verification flag (``prompt_verified``, see
    verified_provenance); a quota or error round made no verdict and is re-posted as is."""
    if not (entry.get("model") == MODEL and entry.get("effort") == EFFORT
            and entry.get("context") == CONTEXT):
        return False
    return entry.get("verdict") not in ("APPROVE", "REQUEST_CHANGES") or entry.get("prompt_verified") is True


def require_current_binding(saved: dict) -> None:
    """A resume continues only a session whose last verdict was a prompt-verified review
    under the current rule; otherwise the new round would approve the whole PR after
    seeing only the newest commits."""
    if not (saved.get("model") == MODEL and saved.get("effort") == EFFORT
            and saved.get("context") == CONTEXT and saved.get("prompt_verified") is True):
        raise Blocked(f"The recorded session is not a prompt-verified {MODEL}/{EFFORT} review; "
                      "run a first round")


def verified_provenance(verdict: str, session: str = "", message: str = "") -> dict:
    """Model/effort/context a verdict was produced under (user decision 2026-12-19).

    tools/gemini_review.py exits 0 (APPROVE) or 2 (REQUEST_CHANGES) only after it audited the
    run as read-only and proved from the local conversation record that every generation was
    gemini-4-neon at the pinned high enum; otherwise it exits 6 and the round is an ERROR. The
    codex-era last_identity.json no longer exists: that exit code is the proof. Since the switch
    ``prompt_verified`` therefore means "verdict from a wrapper-verified run" (the prompt goes to
    the agy binary as one argument, not through a batch shim); the key keeps its name so codex-era
    bindings and unrecorded verdicts, which name another model, still fail closed.
    A counted verdict still needs the wrapper's outputs of this run (a non-empty last message
    and a conversation UUID); without them the round does not count. A quota or error round
    never ran a verified session; it carries the identity this tool requested (never posted
    as a review)."""
    if verdict not in ("APPROVE", "REQUEST_CHANGES"):
        return {"model": MODEL, "effort": EFFORT, "context": CONTEXT, "prompt_verified": False}
    if not message.strip():
        raise Blocked("The wrapper left no review message for this verdict; this round does not count")
    if not UUID.fullmatch(session.lower()):
        raise Blocked("The wrapper left no conversation id for this verdict; this round does not count")
    return {"model": MODEL, "effort": EFFORT, "context": CONTEXT, "prompt_verified": True}


def retry_record(api: API, pr: dict, head: str, binding: Path, unrecorded: Path) -> int:
    if not unrecorded.is_file():
        raise Blocked("No unrecorded verdict in this checkout")
    entry = json.loads(unrecorded.read_text(encoding="utf-8"))
    if entry.get("repo") != api.repo or entry.get("pr") != pr["number"] or entry.get("head") != head:
        raise Blocked("The unrecorded verdict is for another PR or head")
    if not provenance_matches(entry):
        raise Blocked(f"The unrecorded verdict was not produced by {MODEL}/{EFFORT} under {CONTEXT} "
                      "(or has no recorded provenance); it cannot be posted: run a fresh review")
    return finish(api, pr, entry, binding, unrecorded)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=("diff", "targeted", "deep"), default="targeted")
    parser.add_argument("--ctx", help="task-context file (summary, acceptance, tests; never a diff)")
    parser.add_argument("--resume", action="store_true", help="continue the recorded session")
    parser.add_argument("--rebuttal", help="with --resume: evidence for REJECTED findings (never a diff); "
                                           "allows one re-examination of an unchanged head")
    parser.add_argument("--pr", type=int, help="PR number (default: open PR of the current branch)")
    parser.add_argument("--checkout", metavar="DIR",
                        help="with --pr: review the PR head checked out in DIR (a separate work tree of "
                             "this repository) using THIS checkout's current wrapper and tooling")
    parser.add_argument("--pending", action="store_true", help="list PRs whose head lacks APPROVE")
    parser.add_argument("--retry-record", action="store_true",
                        help="re-post a verdict whose GitHub recording failed (no new review)")
    args = parser.parse_args()
    try:
        if args.ctx:
            # The wrapper runs with the reviewed checkout as cwd: a relative path would point
            # somewhere else. Resolve against the caller's cwd, as for the rebuttal file.
            ctx_path = Path(args.ctx).resolve()
            if not ctx_path.is_file():
                raise Blocked(f"--ctx file not found: {ctx_path}")
            args.ctx = str(ctx_path)
        if args.checkout and not args.pr:
            raise Blocked("--checkout is only for a backfill: pass it together with --pr N")
        if args.checkout and args.pending:
            raise Blocked("--checkout cannot be combined with --pending")
        api = API(repository())
        if args.pending:
            return list_pending(api)
        if args.checkout:
            use_checkout(args.checkout)
        head = git("rev-parse", "HEAD")
        if git("status", "--porcelain", "--untracked-files=all"):
            raise Blocked("Working tree must be clean: the review covers committed history only")
        subprocess.run(["git", "fetch", "--no-tags", "-q", "origin", "main"], cwd=repo_dir(), check=True)
        if args.pr:
            pr = find_pr(api, "", args.pr)
            if pr["head"]["sha"] != head:
                # Never switch this tooling checkout to the old head: that would also swap in the
                # old wrapper and verifier. Review it in a separate work tree instead.
                raise Blocked(
                    f"The reviewed checkout is not PR #{args.pr}'s head {pr['head']['sha']}. Make a separate "
                    f"work tree with `git worktree add --detach DIR {pr['head']['sha']}` and run "
                    f"`python {(ROOT / 'tools' / 'pr_review.py').as_posix()} --pr {args.pr} --checkout DIR`")
        else:
            branch = git("branch", "--show-current")
            if not branch.startswith("codex/"):
                raise Blocked("Run on a codex/* branch (or pass --pr for a backfill)")
            remote = subprocess.run(["git", "ls-remote", "origin", f"refs/heads/{branch}"], cwd=repo_dir(),
                                    capture_output=True, text=True, check=True).stdout.split()
            if not remote or remote[0] != head:
                raise Blocked("Push this exact head to origin first; the PR must show what was reviewed")
            pr = find_pr(api, branch, None)
        base = git("merge-base", git("rev-parse", "FETCH_HEAD"), head)
        if base == head and args.pr:
            # Backfill of a head already published to main: reuse the base the PR's
            # recorded review covered, else the PR's own base.
            base = reviewed_base(api, head) or git("merge-base", pr["base"]["sha"], head)
        if not SHA.fullmatch(base) or base == head:
            raise Blocked("Nothing to review: head has no commits beyond main")
        if pr is None:
            pr = open_pr(api, branch, base, head)
            print(f"[pr-review] opened PR #{pr['number']}: {pr['html_url']}")
        print(f"[pr-review] PR #{pr['number']} range {base[:12]}..{head[:12]} model={MODEL}/{EFFORT}")
        # The wrapper resumes the session recorded in this checkout; make sure that
        # session belongs to this PR, never to another PR reviewed here earlier.
        state_dir().mkdir(exist_ok=True)
        binding = state_dir() / "pr_review.json"
        unrecorded = state_dir() / "pr_review_unrecorded.json"
        if args.retry_record:
            return retry_record(api, pr, head, binding, unrecorded)
        if unrecorded.is_file():
            leftover = json.loads(unrecorded.read_text(encoding="utf-8"))
            if leftover.get("head") == head:
                if provenance_matches(leftover):
                    raise Blocked("A verdict for this head was not recorded on GitHub; run --retry-record")
                # Produced under another rule (for example before the 2026-11-18 switch): it can never
                # be posted, so it must not block a fresh review of the same head.
                print("[pr-review] discarding an unrecorded verdict from another review rule")
                unrecorded.unlink()
        resume_session = None
        previous_head = None
        rebuttal = None
        if args.rebuttal:
            if not args.resume:
                raise Blocked("--rebuttal continues a session: use it with --resume")
            rebuttal = str(Path(args.rebuttal).resolve())
            text = Path(rebuttal).read_text(encoding="utf-8")
            if not text.strip() or len(text) > 20000 or DIFF_MARKER.search(text):
                raise Blocked("The rebuttal must be non-empty evidence text (<= 20000 chars), never a diff")
        if args.resume:
            saved = json.loads(binding.read_text(encoding="utf-8")) if binding.is_file() else {}
            recorded = state_dir() / "last_session_id"
            current = recorded.read_text(encoding="utf-8").strip().lower() if recorded.is_file() else ""
            resume_session = str(saved.get("session", "")).lower()
            if saved.get("pr") != pr["number"] or saved.get("repo") != api.repo \
                    or not resume_session or resume_session != current:
                raise Blocked("The recorded review session is not this PR's; run a first round")
            require_current_binding(saved)
            previous_head = resume_base(saved, head, bool(rebuttal))
        else:
            binding.unlink(missing_ok=True)
        verdict, session, message = run_review(args.mode, base, head, args.ctx, resume_session,
                                               previous_head, rebuttal)
        # Keep the verdict until GitHub has it: a failed POST is retried with
        # --retry-record instead of being lost (or blocking the next --resume).
        entry = {"repo": api.repo, "pr": pr["number"], "verdict": verdict, "base": base, "head": head,
                 **verified_provenance(verdict, session, message), "session": session, "bound_session": resume_session or session,
                 "message": message, "resume": args.resume, "rebuttal": bool(rebuttal),
                 "same_head_rebuttal": bool(rebuttal) and previous_head is None}
        unrecorded.write_text(json.dumps(entry), encoding="utf-8")
        return finish(api, pr, entry, binding, unrecorded)
    except (Blocked, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"[pr-review] BLOCKED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
