"""tools/pr_review.py after the 2026-11-18 switch to gpt-6.2-astra/medium, the 2026-12-12 switch to
gpt-6.3-astra/medium and the 2026-12-19 switch to Gemini 4 Neon/high (tools/gemini_review.py).
Offline; no GitHub, Codex or Gemini calls."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("pr_review", ROOT / "tools" / "pr_review.py")
pr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pr)

OLD = "codex-review/gpt-6.1-sol"
PREV = "codex-review/gpt-6.2-astra"
ASTRA = "codex-review/gpt-6.3-astra"
HEAD_A, HEAD_B, BASE = "a" * 40, "b" * 40, "c" * 40
CID = "4672e066-3cae-4efd-935b-719b63d1d245"   # a conversation id as tools/gemini_review.py writes it


def status(ident, context, state, description, login="owner"):
    return {"id": ident, "context": context, "state": state, "description": description,
            "creator": {"login": login}}


class FakeAPI:
    repo = "owner/repo"

    def __init__(self, statuses=None):
        self.statuses = statuses or {}
        self.posts = []

    def call(self, method, path, body=None):
        if method == "POST":
            self.posts.append((path, body))
            return {}
        if path.startswith("/commits/"):
            return self.statuses.get(path.split("/")[2], [])
        raise AssertionError(path)


class PastContextTests(unittest.TestCase):
    def test_contexts_are_the_new_one_plus_every_codex_status(self):
        self.assertEqual(pr.CONTEXT, "gemini-review/gemini-4-neon-high")
        self.assertEqual((pr.MODEL, pr.EFFORT), ("gemini-4-neon", "high"))
        self.assertEqual(pr.PAST_CONTEXTS, ("gemini-review/gemini-4-neon-xhigh", ASTRA, PREV, OLD))

    def test_pending_treats_gpt63_like_every_other_retired_context(self):
        """2026-12-19: a gpt-6.3-astra APPROVE counts as reviewed for --pending; its
        quota-pending is still listed, to be re-reviewed with Gemini 4 Neon / high."""
        api = FakeAPI({HEAD_A: [status(1, ASTRA, "success", f"APPROVE base={BASE}")],
                       HEAD_B: [status(2, ASTRA, "pending", f"quota-pending base={BASE}")]})
        prs = [{"number": n, "state": "open", "merged_at": None, "title": f"t{n}", "head": {"sha": sha}}
               for n, sha in ((1, HEAD_A), (2, HEAD_B))]
        out = io.StringIO()
        with mock.patch.object(pr, "all_prs", return_value=prs), \
             mock.patch.object(pr.subprocess, "run"), mock.patch.object(pr, "git", return_value=""), \
             contextlib.redirect_stdout(out):
            pr.list_pending(api)
        text = out.getvalue()
        self.assertNotIn("#1 ", text)
        self.assertIn(f"#2 [open] {HEAD_B[:12]} quota-pending base={BASE}", text)
        self.assertEqual(pr.reviewed_base(FakeAPI({HEAD_B: [status(2, ASTRA, "pending", f"quota-pending base={BASE}")]}),
                                          HEAD_B), BASE)

    def test_pending_skips_old_context_success_and_lists_old_quota_pending(self):
        api = FakeAPI({
            HEAD_A: [status(1, OLD, "success", f"APPROVE base={BASE}")],
            HEAD_B: [status(2, OLD, "pending", f"quota-pending base={BASE}")],
            "d" * 40: [],
            "e" * 40: [status(3, OLD, "success", "APPROVE", login="intruder")],
        })
        prs = [{"number": n, "state": "open", "merged_at": None, "title": f"t{n}", "head": {"sha": sha}}
               for n, sha in ((1, HEAD_A), (2, HEAD_B), (3, "d" * 40), (4, "e" * 40))]
        out = io.StringIO()
        with mock.patch.object(pr, "all_prs", return_value=prs), \
             mock.patch.object(pr.subprocess, "run"), mock.patch.object(pr, "git", return_value=""), \
             contextlib.redirect_stdout(out):
            pr.list_pending(api)
        text = out.getvalue()
        self.assertNotIn("#1 ", text)
        self.assertIn(f"#2 [open] {HEAD_B[:12]} quota-pending base={BASE}", text)
        self.assertIn("#3 [open]", text)
        self.assertIn("never reviewed", text)
        # A success from someone other than the owner never counts, under any context.
        self.assertIn("#4 [open]", text)
        self.assertIn("3 PR(s) without an APPROVE status", text)

    def test_latest_status_newest_current_wins_else_newest_past(self):
        def latest(rows):
            return pr.latest_status(FakeAPI({HEAD_A: rows}), HEAD_A)
        # An old-context success alone counts; a newer current-context verdict replaces it.
        self.assertEqual(latest([status(1, OLD, "success", "APPROVE")])["id"], 1)
        rows = [status(1, OLD, "success", "APPROVE"), status(5, pr.CONTEXT, "failure", "REQUEST_CHANGES")]
        self.assertEqual(latest(rows)["id"], 5)
        rows = [status(1, OLD, "success", "APPROVE"), status(5, pr.CONTEXT, "pending", "quota-pending")]
        self.assertEqual(latest(rows)["state"], "pending")
        # A current APPROVE followed by a newer current quota-pending is not hidden by the older success.
        rows = [status(2, pr.CONTEXT, "success", "APPROVE"), status(6, pr.CONTEXT, "pending", "quota-pending")]
        self.assertEqual(latest(rows)["id"], 6)
        self.assertEqual(latest([status(1, OLD, "pending", "quota-pending")])["id"], 1)
        self.assertIsNone(latest([]))

    def test_pending_lists_a_head_whose_newest_current_status_is_not_success(self):
        statuses = {
            HEAD_A: [status(1, pr.CONTEXT, "success", "APPROVE"), status(2, pr.CONTEXT, "pending", "quota-pending")],
            HEAD_B: [status(3, OLD, "success", "APPROVE")],
            "d" * 40: [status(4, OLD, "success", "APPROVE"), status(5, pr.CONTEXT, "pending", "quota-pending")],
        }
        prs = [{"number": n, "state": "open", "merged_at": None, "title": f"t{n}", "head": {"sha": sha}}
               for n, sha in ((1, HEAD_A), (2, HEAD_B), (3, "d" * 40))]
        out = io.StringIO()
        with mock.patch.object(pr, "all_prs", return_value=prs), \
             mock.patch.object(pr.subprocess, "run"), mock.patch.object(pr, "git", return_value=""), \
             contextlib.redirect_stdout(out):
            pr.list_pending(FakeAPI(statuses))
        text = out.getvalue()
        self.assertIn("#1 [open]", text)
        self.assertNotIn("#2 ", text)
        self.assertIn("#3 [open]", text)

    def test_reviewed_base_recovers_the_base_from_an_old_context_status(self):
        old_only = FakeAPI({HEAD_A: [status(1, OLD, "pending", f"quota-pending base={BASE}"),
                                     status(2, OLD, "pending", f"quota-pending base={'d' * 40}")]})
        self.assertEqual(pr.reviewed_base(old_only, HEAD_A), "d" * 40)
        both = FakeAPI({HEAD_A: [status(1, OLD, "pending", f"quota-pending base={BASE}"),
                                 status(2, pr.CONTEXT, "failure", f"REQUEST_CHANGES base={'e' * 40}")]})
        self.assertEqual(pr.reviewed_base(both, HEAD_A), "e" * 40)
        foreign = FakeAPI({HEAD_A: [status(1, OLD, "pending", f"base={BASE}", login="intruder")]})
        self.assertEqual(pr.reviewed_base(foreign, HEAD_A), "")

    def test_new_verdicts_are_recorded_under_the_new_context_only(self):
        for verdict in ("APPROVE", "REQUEST_CHANGES", "QUOTA_PENDING", "ERROR"):
            with self.subTest(verdict=verdict):
                api = FakeAPI()
                pr.record(api, {"number": 9, "html_url": "https://example.invalid/9"}, verdict,
                          BASE, HEAD_A, "sid", "msg", False)
                status_posts = [body for path, body in api.posts if path.startswith("/statuses/")]
                self.assertEqual([b["context"] for b in status_posts], [pr.CONTEXT])


class CheckoutTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pr-review-checkout-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.tool = self.base / "tool"
        self.review = self.base / "review"
        for path in (self.tool, self.review):
            path.mkdir()
        patcher = mock.patch.object(pr, "ROOT", self.tool)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(pr, "CHECKOUT", None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def init_repo(self, path, origin):
        subprocess.run(["git", "init", "-q", str(path)], check=True, capture_output=True)
        if origin:
            subprocess.run(["git", "-C", str(path), "remote", "add", "origin", origin],
                           check=True, capture_output=True)

    def test_checkout_without_pr_is_refused(self):
        err = io.StringIO()
        with mock.patch.object(pr.sys, "argv", ["pr_review.py", "--checkout", str(self.review)]), \
             mock.patch.object(pr, "API") as api, contextlib.redirect_stderr(err):
            self.assertEqual(pr.main(), 1)
        self.assertIn("--checkout is only for a backfill", err.getvalue())
        api.assert_not_called()

    def test_use_checkout_requires_the_same_repository(self):
        self.init_repo(self.tool, "https://github.com/owner/repo.git")
        subprocess.run(["git", "-C", str(self.tool), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "commit", "-q", "--allow-empty", "-m", "init"], check=True, capture_output=True)
        worktree = self.base / "worktree"
        subprocess.run(["git", "-C", str(self.tool), "worktree", "add", "-q", "--detach", str(worktree)],
                       check=True, capture_output=True)
        pr.use_checkout(str(worktree))
        self.assertEqual(pr.repo_dir(), worktree.resolve())
        with mock.patch.object(pr, "CHECKOUT", None):
            # 2026-12-19: a separate clone with the same origin is refused too; the Gemini wrapper
            # reviews only a worktree that shares this checkout's git directory.
            self.init_repo(self.review, "https://github.com/owner/repo")
            with self.assertRaises(pr.Blocked) as caught:
                pr.use_checkout(str(self.review))
            self.assertIn("git worktree add --detach", str(caught.exception))
            self.assertIsNone(pr.CHECKOUT)
            other = self.base / "other"
            other.mkdir()
            self.init_repo(other, "https://github.com/someone/else.git")
            with self.assertRaises(pr.Blocked):
                pr.use_checkout(str(other))
            self.assertIsNone(pr.CHECKOUT)
            with self.assertRaises(pr.Blocked):
                pr.use_checkout(str(self.base / "missing"))
            plain = self.base / "plain"
            plain.mkdir()
            with self.assertRaises(pr.Blocked):
                pr.use_checkout(str(plain))

    def test_run_review_uses_checkout_as_target_and_the_tooling_wrapper_and_state(self):
        """2026-12-19: tools/gemini_review.py takes the reviewed worktree as CODEX_REVIEW_TARGET
        and keeps .codex-review in the tooling checkout, so the state is read from there."""
        state = self.tool / ".codex-review"
        state.mkdir()
        (self.tool / "tools").mkdir()
        (self.tool / "tools" / "gemini_review.py").write_text("# wrapper\n", encoding="utf-8")
        (self.review / ".codex-review").mkdir()
        (self.review / ".codex-review" / "last_message.txt").write_text("APPROVE\n", encoding="utf-8")
        calls = []

        def fake_run(args, **kwargs):
            calls.append((args, kwargs))
            (state / "last_message.txt").write_text("findings\n\nREQUEST_CHANGES\n", encoding="utf-8")
            (state / "last_session_id").write_text(CID, encoding="utf-8")
            return subprocess.CompletedProcess(args, 2)
        with mock.patch.object(pr, "CHECKOUT", self.review), \
             mock.patch.dict(pr.os.environ, {"CODEX_REVIEW_REPO": "stale"}), \
             mock.patch.object(pr.subprocess, "run", fake_run):
            verdict, session, message = pr.run_review("targeted", BASE, HEAD_A, None, None)
        self.assertEqual((verdict, session), ("REQUEST_CHANGES", CID))
        self.assertIn("findings", message)
        args, kwargs = calls[0]
        self.assertEqual(Path(kwargs["cwd"]), self.review)
        self.assertEqual(kwargs["env"]["CODEX_REVIEW_TARGET"], str(self.review))
        self.assertNotIn("CODEX_REVIEW_REPO", kwargs["env"])
        self.assertEqual(args[:4], [pr.sys.executable, "-X", "utf8",
                                    (self.tool / "tools" / "gemini_review.py").as_posix()])

    def test_run_review_without_checkout_sets_no_target(self):
        state = self.tool / ".codex-review"
        state.mkdir()
        envs = []

        def fake_run(args, **kwargs):
            envs.append(kwargs["env"])
            return subprocess.CompletedProcess(args, 64)
        with mock.patch.object(pr, "wrapper", return_value="tools/gemini_review.py"), \
             mock.patch.dict(pr.os.environ, {"CODEX_REVIEW_TARGET": "stale"}), \
             mock.patch.object(pr.subprocess, "run", fake_run):
            self.assertEqual(pr.run_review("targeted", BASE, HEAD_A, None, None)[0], "ERROR")
        self.assertNotIn("CODEX_REVIEW_TARGET", envs[0])

    def test_main_backfill_runs_in_the_checkout_and_explains_a_head_mismatch(self):
        subprocess_run = mock.Mock(return_value=subprocess.CompletedProcess([], 0))
        fake_pr = {"number": 7, "head": {"sha": HEAD_B}, "base": {"sha": "f" * 40}, "html_url": "u"}

        def fake_git(*args):
            return {"rev-parse HEAD": HEAD_A, "status --porcelain --untracked-files=all": "",
                    "rev-parse FETCH_HEAD": "9" * 40, "merge-base": BASE}.get(
                        " ".join(args[:2]) if args[0] == "merge-base" else " ".join(args), BASE)
        argv = ["pr_review.py", "--pr", "7", "--checkout", str(self.review)]
        common = (mock.patch.object(pr.sys, "argv", argv), mock.patch.object(pr, "API", return_value=FakeAPI()),
                  mock.patch.object(pr, "repository", return_value="owner/repo"),
                  mock.patch.object(pr, "use_checkout", side_effect=lambda d: setattr(pr, "CHECKOUT", Path(d))),
                  mock.patch.object(pr, "git", fake_git), mock.patch.object(pr.subprocess, "run", subprocess_run),
                  mock.patch.object(pr, "find_pr", return_value=fake_pr))
        err = io.StringIO()
        with contextlib.ExitStack() as stack:
            for patcher in common:
                stack.enter_context(patcher)
            stack.enter_context(contextlib.redirect_stderr(err))
            self.assertEqual(pr.main(), 1)
        message = err.getvalue()
        self.assertIn("git worktree add --detach DIR " + HEAD_B, message)
        self.assertIn("--pr 7 --checkout DIR", message)
        self.assertIn((self.tool / "tools" / "pr_review.py").as_posix(), message)
        self.assertEqual(subprocess_run.call_args.kwargs["cwd"], self.review)

        # Same head: the review runs with the checkout as repository; the state stays in the
        # tooling checkout, where tools/gemini_review.py writes it (2026-12-19).
        fake_pr["head"]["sha"] = HEAD_A
        seen = {}

        def fake_review(*args):
            seen["repo"] = pr.repo_dir()
            seen["ctx"] = args[3]
            return "APPROVE", CID, "ok\n\nAPPROVE"
        with contextlib.ExitStack() as stack:
            for patcher in common:
                stack.enter_context(patcher)
            stack.enter_context(mock.patch.object(pr, "run_review", fake_review))
            finish = stack.enter_context(mock.patch.object(pr, "finish", return_value=0))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            self.assertEqual(pr.main(), 0)
        self.assertEqual(seen["repo"], self.review)
        self.assertIsNone(seen["ctx"])
        self.assertTrue((self.tool / ".codex-review").is_dir())
        self.assertFalse((self.review / ".codex-review").exists())
        self.assertEqual(finish.call_args.args[3], self.tool / ".codex-review" / "pr_review.json")
        self.assertIs(finish.call_args.args[2]["prompt_verified"], True)


    def test_relative_ctx_is_resolved_against_the_callers_cwd_before_the_wrapper_runs(self):
        caller = self.base / "caller"
        caller.mkdir()
        (caller / "ctx.txt").write_text("summary\n", encoding="utf-8")
        seen = {}

        def fake_review(*args):
            seen["ctx"] = args[3]
            return "APPROVE", CID, "ok\n\nAPPROVE"

        def fake_git(*args):
            return {"rev-parse HEAD": HEAD_A, "rev-parse FETCH_HEAD": "9" * 40}.get(
                " ".join(args), "" if args[0] == "status" else BASE)
        fake_pr = {"number": 7, "head": {"sha": HEAD_A}, "base": {"sha": "f" * 40}, "html_url": "u"}
        previous = Path.cwd()
        try:
            import os
            os.chdir(caller)
            for ctx, expected in (("ctx.txt", 0), ("missing.txt", 1)):
                argv = ["pr_review.py", "--pr", "7", "--checkout", str(self.review), "--ctx", ctx]
                with mock.patch.object(pr.sys, "argv", argv), mock.patch.object(pr, "API", return_value=FakeAPI()), \
                     mock.patch.object(pr, "repository", return_value="owner/repo"), \
                     mock.patch.object(pr, "use_checkout", side_effect=lambda d: setattr(pr, "CHECKOUT", Path(d))), \
                     mock.patch.object(pr, "git", fake_git), mock.patch.object(pr.subprocess, "run"), \
                     mock.patch.object(pr, "find_pr", return_value=fake_pr), \
                     mock.patch.object(pr, "run_review", fake_review), mock.patch.object(pr, "finish", return_value=0), \
                     contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(pr.main(), expected, ctx)
        finally:
            os.chdir(previous)
        self.assertEqual(Path(seen["ctx"]), (caller / "ctx.txt").resolve())


class ProvenanceTests(unittest.TestCase):
    """An unrecorded verdict is only ever posted under the rule that produced it."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pr-review-provenance-")
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.binding = self.dir / "pr_review.json"
        self.unrecorded = self.dir / "pr_review_unrecorded.json"
        self.pull = {"number": 7, "html_url": "u"}

    def entry(self, **extra):
        base = {"repo": "owner/repo", "pr": 7, "verdict": "APPROVE", "base": BASE, "head": HEAD_A,
                "session": "s", "bound_session": "s", "message": "APPROVE", "resume": False}
        base.update(extra)
        self.unrecorded.write_text(json.dumps(base), encoding="utf-8")

    def retry(self):
        return pr.retry_record(FakeAPI(), self.pull, HEAD_A, self.binding, self.unrecorded)

    def test_retry_refuses_a_record_without_provenance_or_from_the_old_rule(self):
        for extra in ({},
                      {"model": "gpt-6.1-sol", "effort": "xhigh", "context": OLD},
                      {"model": "gpt-6.1-sol", "effort": "xhigh", "context": pr.CONTEXT},
                      {"model": pr.MODEL, "effort": "medium", "context": pr.CONTEXT},
                      {"model": pr.MODEL, "effort": pr.EFFORT, "context": OLD},
                      {"model": "gpt-6.2-astra", "effort": "medium", "context": PREV},
                      {"model": "gpt-6.2-astra", "effort": "medium", "context": pr.CONTEXT},
                      {"model": pr.MODEL, "effort": pr.EFFORT, "context": PREV},
                      {"model": "gpt-6.3-astra", "effort": "medium", "context": ASTRA},
                      {"model": "gpt-6.3-astra", "effort": "medium", "context": pr.CONTEXT},
                      {"model": pr.MODEL, "effort": pr.EFFORT, "context": ASTRA}):
            with self.subTest(extra=extra):
                self.entry(**extra)
                with mock.patch.object(pr, "record") as record, self.assertRaises(pr.Blocked) as caught:
                    self.retry()
                record.assert_not_called()
                self.assertIn("fresh review", str(caught.exception))
                self.assertTrue(self.unrecorded.is_file())

    def test_retry_posts_a_record_that_matches_the_current_rule(self):
        self.entry(model=pr.MODEL, effort=pr.EFFORT, context=pr.CONTEXT, prompt_verified=True)
        with mock.patch.object(pr, "record") as record:
            self.assertEqual(self.retry(), 0)
        record.assert_called_once()
        self.assertFalse(self.unrecorded.exists())

    def test_provenance_comes_from_the_wrappers_verified_verdict(self):
        """2026-12-19: tools/gemini_review.py returns a verdict exit code only after it proved
        gemini-4-neon / high and a read-only run; a codex-era last_identity.json is not read."""
        state = self.dir / ".codex-review"
        state.mkdir()
        (state / "last_identity.json").write_text(
            json.dumps({"actualModel": "gpt-6.1-sol", "actualEffort": "xhigh", "promptVerified": True}),
            encoding="utf-8")
        with mock.patch.object(pr, "ROOT", self.dir), mock.patch.object(pr, "CHECKOUT", self.dir):
            self.assertEqual(pr.verified_provenance("REQUEST_CHANGES", CID, "x\n\nREQUEST_CHANGES"),
                             {"model": pr.MODEL, "effort": pr.EFFORT, "context": pr.CONTEXT,
                              "prompt_verified": True})
            with self.assertRaises(pr.Blocked):   # no wrapper output for a counted verdict
                pr.verified_provenance("APPROVE")
            # Quota / error rounds never had a verified session; they carry the requested identity.
            self.assertEqual(pr.verified_provenance("QUOTA_PENDING")["model"], pr.MODEL)


class WrapperTargetVariableTests(unittest.TestCase):
    """The Gemini wrapper reviews CODEX_REVIEW_TARGET only when it is a worktree of this repository."""

    def setUp(self):
        spec = importlib.util.spec_from_file_location("gemini_review_target", ROOT / "tools" / "gemini_review.py")
        self.g = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.g)

    def test_wrapper_keeps_state_in_the_tooling_checkout(self):
        self.assertEqual(self.g.STATE, ROOT / ".codex-review")
        self.assertEqual(pr.state_dir(), ROOT / ".codex-review")

    def test_wrapper_honours_codex_review_target_and_fails_closed(self):
        with mock.patch.dict(self.g.os.environ, {"CODEX_REVIEW_TARGET": str(ROOT)}):
            self.assertEqual(self.g.target_root().resolve(), ROOT.resolve())
        with tempfile.TemporaryDirectory(prefix="pr-review-stranger-") as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True, capture_output=True)
            with mock.patch.dict(self.g.os.environ, {"CODEX_REVIEW_TARGET": tmp}), \
                 self.assertRaises(self.g.Fail) as caught:
                self.g.target_root()
            self.assertEqual(caught.exception.code, 64)


if __name__ == "__main__":
    unittest.main()


class PromptProofTests(unittest.TestCase):
    """2026-11-18: npm's codex.cmd cut every review prompt to its first line. A review
    verdict counts, resumes and is re-posted only with proof the prompt arrived whole.
    Since 2026-12-19 that proof is a verdict exit code of tools/gemini_review.py (model and
    read-only run proven, the prompt passed to agy as one argument) plus its outputs."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pr-review-prompt-proof-")
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        (self.dir / ".codex-review").mkdir()
        patcher = mock.patch.object(pr, "CHECKOUT", self.dir)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_counted_verdict_needs_the_wrappers_message_and_conversation_id(self):
        self.assertTrue(pr.verified_provenance("APPROVE", CID.upper(), "ok\n\nAPPROVE")["prompt_verified"])
        for session, message in (("", "ok"), ("unavailable", "ok"), ("sid-1", "ok"),
                                 (CID, ""), (CID, "  \n")):
            with self.subTest(session=session, message=message), self.assertRaises(pr.Blocked):
                pr.verified_provenance("REQUEST_CHANGES", session, message)

    def test_quota_and_error_rounds_are_never_prompt_verified(self):
        for verdict in ("QUOTA_PENDING", "ERROR"):
            self.assertIs(pr.verified_provenance(verdict, "sid-1")["prompt_verified"], False)

    def test_retry_needs_prompt_proof_only_for_review_verdicts(self):
        rule = {"model": pr.MODEL, "effort": pr.EFFORT, "context": pr.CONTEXT}
        self.assertFalse(pr.provenance_matches({"verdict": "APPROVE", **rule}))
        self.assertFalse(pr.provenance_matches({"verdict": "REQUEST_CHANGES", **rule, "prompt_verified": False}))
        self.assertTrue(pr.provenance_matches({"verdict": "APPROVE", **rule, "prompt_verified": True}))
        # A quota-pending result made no verdict; it is re-posted without calling the model.
        self.assertTrue(pr.provenance_matches({"verdict": "QUOTA_PENDING", **rule, "prompt_verified": False}))

    def test_resume_requires_a_prompt_verified_binding(self):
        good = {"model": pr.MODEL, "effort": pr.EFFORT, "context": pr.CONTEXT, "prompt_verified": True}
        pr.require_current_binding(good)
        for bad in ({}, {**good, "prompt_verified": False}, {**good, "model": "gpt-6.1-sol"},
                    {**good, "effort": "medium"}, {**good, "context": "codex-review/gpt-6.1-sol"},
                    {**good, "model": "gpt-6.2-astra"}, {**good, "context": PREV},
                    {**good, "model": "gpt-6.3-astra"}, {**good, "context": ASTRA}):
            with self.subTest(bad=bad), self.assertRaises(pr.Blocked):
                pr.require_current_binding(bad)

    def test_finish_binds_the_verdicts_provenance(self):
        binding, unrecorded = self.dir / "b.json", self.dir / "u.json"
        entry = {"repo": "owner/repo", "pr": 7, "verdict": "REQUEST_CHANGES", "base": BASE, "head": HEAD_A,
                 "session": "s", "bound_session": "s", "message": "", "resume": False,
                 "model": pr.MODEL, "effort": pr.EFFORT, "context": pr.CONTEXT, "prompt_verified": True}
        with mock.patch.object(pr, "record"):
            pr.finish(FakeAPI(), {"number": 7, "html_url": "u"}, entry, binding, unrecorded)
        pr.require_current_binding(json.loads(binding.read_text(encoding="utf-8")))
