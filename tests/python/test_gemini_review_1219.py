"""使用者 2026-12-19 定案(2026-12-23 因額度由 xhigh 改 high):所有 review 與第二意見一律 Gemini 4 Neon / high(tools/gemini_review.py)。

agy 沒有唯讀沙箱,所以 wrapper 自己 fail closed:只認唯讀代理、只認 git 唯讀指令、
整輪被權限中斷或沒有回應不是裁決、模型要從本機對話紀錄證明是 gemini-4-neon / high。

Ported from the morning-report repo (tests/test_gemini_review_1219.py, PR #87) to unittest,
because this repository's CI runs `python -m unittest discover -s tests/python` without pytest.
Offline: no agy, Gemini or GitHub call; every test that reaches gemini_home() uses a temp dir.
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("gemini_review", ROOT / "tools" / "gemini_review.py")
g = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g)

CID = "4672e066-3cae-4efd-935b-719b63d1d245"


def _step(tool: str, state: str = "DONE", command: str | None = None, cid: str = CID) -> dict:
    params = {"CommandLine": command} if command is not None else {"Path": "x.py"}
    return {"event": "step_update", "step_update": {
        "conversation_id": cid, "state": state, "step_type": "tool", "tool_name": tool,
        "tool_info": {"name": tool, "parameters": params}}}


def _run(*steps: dict, response: str = "ok\n\nREQUEST_CHANGES", denied=None,
         model: str = g.MODEL_SLUG) -> list[dict]:
    return [{"event": "init", "conversation_id": CID, "init": {"model": model}},
            *steps,
            {"event": "result", "result": {"conversation_id": CID, "status": "SUCCESS",
                                           "response": response, "denied_actions": denied,
                                           "usage": {"total_tokens": 1234}}}]


def _gen(served: bytes = b"gemini-4-neon", requested: bytes = b"gemini-4-neon-high",
         enum: bytes = b"MODEL_PLACEHOLDER_M532", non_gemini: bytes = b"false") -> bytes:
    catalogue = b"".join(b"\x12" + bytes([len(s)]) + s for s in (
        b"gemini-4-carbon-high", b"gemini-4-hydrogen-high", b"gemini-4-neon-medium"))
    return (catalogue + b"\xe2\x01" + bytes([len(requested)]) + requested + b"\xf2\x01"
            + b'"\x10' + b"88f2fd2abe89feb1" + b"\x9a\x01" + bytes([len(served)]) + served + b"\xa2\x01"
            + b"\x15used_non_gemini_model\x12" + bytes([len(non_gemini)]) + non_gemini
            + b"model_enum\x12" + bytes([len(enum)]) + enum)


def _db(home: Path, *rows: bytes) -> None:
    conv = home / "antigravity-cli" / "conversations"
    conv.mkdir(parents=True)
    con = sqlite3.connect(conv / f"{CID}.db")
    try:
        con.execute("create table gen_metadata (idx integer primary key, data blob, size integer)")
        con.executemany("insert into gen_metadata (data, size) values (?, 0)", [(r,) for r in rows])
        con.commit()
    finally:
        con.close()


class TempHomeTest(unittest.TestCase):
    """GEMINI_REVIEW_HOME points at a temp dir, never at the real ~/.gemini."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="gemini-review-home-")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        patcher = mock.patch.dict(os.environ, {"GEMINI_REVIEW_HOME": str(self.home)})
        patcher.start()
        self.addCleanup(patcher.stop)


class ConstantsTests(unittest.TestCase):
    def test_constants_follow_the_user_decision(self):
        self.assertEqual((g.MODEL_SLUG, g.MODEL, g.EFFORT), ("gemini-4-neon-high", "gemini-4-neon", "high"))
        settings = json.loads((ROOT / "tools" / "gemini_review_settings.json").read_text(encoding="utf-8"))
        deny = settings["permissions"]["deny"]
        for rule in ("write_file(*)", "read_url(*)", "execute_url(*)", "mcp(*)"):
            self.assertIn(rule, deny)
        self.assertEqual(settings["permissions"]["allow"][0], "read_file(*)")
        self.assertEqual(g.SETTINGS, ROOT / "tools" / "gemini_review_settings.json")


class AuditTests(unittest.TestCase):
    def test_a_clean_read_only_run_passes_the_audit(self):
        events = _run(_step("run_command", command="git diff --stat abc..def"),
                      _step("read_file"), _step("manage_task"))
        cid, response, usage = g.audit(events)
        self.assertTrue(cid == CID and response.endswith("REQUEST_CHANGES") and usage["total_tokens"] == 1234)
        self.assertEqual(g.verdict(response), "REQUEST_CHANGES")

    def test_anything_beyond_a_read_only_run_fails_closed(self):
        cases = [
            (_run(_step("write_file")), 6),                                   # 不在唯讀代理的工具裡
            (_run(_step("search_web")), 6),                                   # 不得上網
            (_run(_step("invoke_subagent")), 6),                              # 不得開子代理
            (_run(_step("run_command", command="python -c print(1)")), 6),   # 非 git 指令真的跑了
            (_run(_step("run_command", command="git status; rm x")), 6),     # 串接
            (_run(_step("run_command", command="git diff HEAD --outp=x")), 6),  # git 寫檔(縮寫選項)
            (_run(_step("run_command", command="git -c core.pager=x log")), 6),
            (_run(_step("read_file", cid="00000000-0000-0000-0000-000000000000")), 6),  # 別的對話
            (_run(model="gemini-4-neon-xhigh"), 6),                            # 不是 high
            (_run(denied=[{"action": "command"}]), 5),                        # 整輪被權限中斷
            (_run(response=""), 5),                                           # 沒有回應
            ([{"event": "init", "conversation_id": CID, "init": {"model": g.MODEL_SLUG}}], 5),
        ]
        for index, (events, code) in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(g.Fail) as err:
                g.audit(events)
            self.assertEqual(err.exception.code, code, index)

    def test_a_resumed_turn_may_carry_the_clis_own_system_message(self):
        """外審 PR #87 第 2 輪實測:續審時 CLI 插入不帶工具的 system_message 步驟,那不是違規;
        帶工具的 system_message 仍要擋。"""
        note = {"event": "step_update", "step_update": {"conversation_id": CID, "state": "DONE",
                                                       "step_type": "system_message"}}
        self.assertEqual(g.audit(_run(note))[0], CID)
        sneaky = {"event": "step_update", "step_update": {**note["step_update"], "tool_name": "write_file"}}
        with self.assertRaises(g.Fail):
            g.audit(_run(sneaky))

    def test_a_blocked_command_attempt_is_not_an_execution(self):
        """被權限擋下(ERROR)的嘗試沒有執行;只要最後有完整回應就不是違規。"""
        events = _run(_step("run_command", state="ERROR", command="python -c print(1)"))
        self.assertEqual(g.audit(events)[0], CID)

    def test_only_the_last_line_is_the_verdict(self):
        for response, expected in (
                ("findings\n\nAPPROVE", "APPROVE"), ("x\n**REQUEST_CHANGES**\n", "REQUEST_CHANGES"),
                ("End with APPROVE or REQUEST_CHANGES", "NONE"), ("I cannot APPROVE this", "NONE"), ("", "NONE")):
            with self.subTest(response=response):
                self.assertEqual(g.verdict(response), expected)


class ModelProofTests(TempHomeTest):
    def test_model_proof_accepts_only_neon_high(self):
        _db(self.home, _gen(), _gen())
        g.prove_model(CID, 0)

    def test_model_proof_rejects_any_other_generation(self):
        for row in (_gen(served=b"gemini-4-hydrogen"),                       # 伺服器實際用了別的模型
                    _gen(requested=b"gemini-4-neon-xhigh"),                   # 請求的不是 high
                    _gen(enum=b"MODEL_PLACEHOLDER_M535"),                    # effort 代碼不是 high
                    _gen(non_gemini=b"true")):
            with self.subTest(row=row[-60:]):
                home = Path(tempfile.mkdtemp(dir=self.home))
                _db(home, _gen(), row)
                with mock.patch.dict(os.environ, {"GEMINI_REVIEW_HOME": str(home)}), \
                     self.assertRaises(g.Fail) as err:
                    g.prove_model(CID, 0)
                self.assertEqual(err.exception.code, 6)

    def test_model_proof_reads_the_requested_slug_once_per_turn(self):
        """實測:只有每輪第一筆紀錄帶請求的 slug;回應 hash 開頭的 0 會被省略(15 碼)。"""
        later = _gen().replace(b"\xe2\x01\x12gemini-4-neon-high", b"").replace(
            b'"\x1088f2fd2abe89feb1', b'"\x0f8f2fd2abe89feb1')
        _db(self.home, _gen(), later, later)
        g.prove_model(CID, 0)

    def test_model_proof_fails_when_no_record_names_the_request(self):
        later = _gen().replace(b"\xe2\x01\x12gemini-4-neon-high", b"")
        _db(self.home, later)
        with self.assertRaises(g.Fail):
            g.prove_model(CID, 0)

    def test_model_proof_needs_a_record_from_this_run(self):
        with self.assertRaises(g.Fail):
            g.prove_model(CID, 0)
        _db(self.home)
        with self.assertRaises(g.Fail):
            g.prove_model(CID, 0)                     # 沒有任何生成
        with self.assertRaises(g.Fail):
            g.prove_model(CID, 4_000_000_000)         # 紀錄早於本次呼叫


class AgentDefinitionTests(TempHomeTest):
    def test_agent_definition_is_installed_and_tamper_checked(self):
        g.ensure_agent()
        agent = self.home / "config" / "plugins" / "ro-reviewer" / "agents" / "ro-reviewer.md"
        self.assertIn("tools: [read_file, run_command]", agent.read_text(encoding="utf-8"))
        g.ensure_agent()                              # 第二次不變
        agent.write_text(g.AGENT_MD.replace("[read_file, run_command]", "[read_file, run_command, search_web]"),
                         encoding="utf-8")
        with self.assertRaises(g.Fail):
            g.ensure_agent()
        agent.write_text(g.AGENT_MD, encoding="utf-8")
        (agent.parent / "extra.md").write_text("x", encoding="utf-8")
        with self.assertRaises(g.Fail):
            g.ensure_agent()


class CommandRuleTests(unittest.TestCase):
    def test_command_rules_allow_only_plain_read_only_git(self):
        allow, deny = g.allow_patterns()
        for line, allowed in (
                ("git status --short", True), ("git diff abc..def -- legacy_evidence.py", True),
                ("git log --oneline -3", True), ("git grep -n legacy_evidence", True),
                ("git diff HEAD --output=x", False), ("git diff HEAD --outp=x", False),
                ("git log -1 --output x", False), ("git grep -O x", False),
                ("git status\npython -c x", False), ("python --version git status", False),
                ("git status > x", False), ("git status | more", False), ("git commit -m x", False),
                ("git checkout main", False), ("git -c alias.x=!sh x", False),
                # 外審 PR #87:短選項群組裡的 -O(git grep 會用 shell 執行 pager)與 PowerShell 的彎引號
                ("git grep -lOpython def", False), ("git grep -iOpowershell x", False), ("git log -O x", False),
                ("git diff ‘--output=pwn.txt’", False), ("git grep “-Opython” def", False),
                ("git grep -n 未核實 -- legacy_evidence.py", True), ("git log --oneline -O", False),
                # alaska 移植外審:PowerShell 的逗號會組成陣列,「,--output=x」照樣以 --output=x 傳給 git;「--%」停止解析
                ("git diff ,--output=pwn.txt", False), ("git grep ,-Opython def", False), ("git status ,-s,-b", False),
                ("git diff --output,pwn.txt", False), ("git blame -L 1,20 README.md", False),
                ("git log --% --format=%h", False), ("git log --format=%h -1", True)):
            with self.subTest(line=line):
                ok = any(p.fullmatch(line) for p in allow) and not any(p.fullmatch(line) for p in deny)
                self.assertIs(ok, allowed)


class PromptTests(unittest.TestCase):
    def test_prompt_keeps_the_review_contract_and_never_takes_a_diff(self):
        with mock.patch.dict(os.environ, {"CODEX_REVIEW_BASE": "a" * 40}), \
             tempfile.TemporaryDirectory(prefix="gemini-review-ctx-") as tmp:
            text = g.prompt_for("targeted", "a" * 40, None, "b" * 40)
            for needle in ("Operate strictly in read-only mode.", "inspect no more than 12 additional files",
                           "report no more than 5 findings", "NO_ACTIONABLE_FINDINGS", "TOOL CONSTRAINTS",
                           f"Committed range {'a' * 40}..{'b' * 40}"):
                self.assertIn(needle, text)
            self.assertTrue(text.rstrip().endswith("REQUEST_CHANGES"))
            ctx = Path(tmp) / "ctx.txt"
            ctx.write_text("diff --git a/x b/x\n@@ -1 +1 @@\n", encoding="utf-8")
            with self.assertRaises(g.Fail):
                g.prompt_for("targeted", "a" * 40, str(ctx), "b" * 40)

    def test_rebuttal_must_be_evidence_never_a_diff(self):
        """Same indented-diff samples as the pr_review rebuttal check (test_pr_review_2026_10_15)."""
        for line, is_diff in (("    diff --git a/x.py b/x.py", True), ("\t@@ -1,2 +1,2 @@", True),
                              ("    +++ b/x.py", True), ("---", False),
                              ("Finding 1 is REJECTED: _delivery.py:40 already checks the owner.", False)):
            with self.subTest(line=line):
                self.assertIs(bool(g.DIFF_MARKER.search(f"evidence\n{line}\nmore")), is_diff)


class ResumeInputTests(unittest.TestCase):
    """外審 user-hsiao PR #114 / user PR #235:續審不可默默丟掉呼叫端給的更新任務說明與本機驗證摘要。"""

    def _clean(self):
        for key in ("CODEX_REVIEW_BASE", "CODEX_REVIEW_PREV_TIP", "CODEX_REVIEW_REBUTTAL_FILE",
                    "CODEX_REVIEW_VERIFICATION"):
            os.environ.pop(key, None)

    def test_resume_carries_the_updated_task_context_and_rejects_diffs_or_missing_files(self):
        with mock.patch.dict(os.environ, {}), tempfile.TemporaryDirectory(prefix="gemini-review-ctx-") as tmp:
            self._clean()
            ctx = Path(tmp) / "ctx.txt"
            ctx.write_text("Fixed finding 1; scope unchanged.", encoding="utf-8")
            text = g.resume_prompt(2, "b" * 40, str(ctx))
            self.assertIn("UPDATED TASK CONTEXT:\nFixed finding 1; scope unchanged.", text)
            self.assertNotIn("UPDATED TASK CONTEXT", g.resume_prompt(2, "b" * 40))
            ctx.write_text("diff --git a/x b/x\n@@ -1 +1 @@\n", encoding="utf-8")
            with self.assertRaises(g.Fail):
                g.resume_prompt(2, "b" * 40, str(ctx))
            with self.assertRaises(g.Fail):
                g.resume_prompt(2, "b" * 40, str(Path(tmp) / "missing.txt"))

    def test_resume_carries_the_local_verification_and_rejects_diffs(self):
        with mock.patch.dict(os.environ, {}):
            self._clean()
            os.environ["CODEX_REVIEW_VERIFICATION"] = "unittest: 433 OK"
            self.assertIn("LOCAL VERIFICATION (this pass):\nunittest: 433 OK", g.resume_prompt(2, "b" * 40))
            os.environ["CODEX_REVIEW_VERIFICATION"] = "diff --git a/x b/x\n@@ -1 +1 @@\n"
            with self.assertRaises(g.Fail):
                g.resume_prompt(2, "b" * 40)


class PrReviewWiringTests(unittest.TestCase):
    """tools/pr_review.py and the main push gate (_delivery.py) use the Gemini wrapper and context."""

    def test_pr_review_uses_the_gemini_wrapper_and_context(self):
        spec = importlib.util.spec_from_file_location("pr_review_1219", ROOT / "tools" / "pr_review.py")
        pr = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pr)
        self.assertEqual(pr.wrapper(), "tools/gemini_review.py")
        self.assertEqual((pr.MODEL, pr.EFFORT), (g.MODEL, g.EFFORT))
        self.assertEqual(pr.CONTEXT, "gemini-review/gemini-4-neon-high")
        self.assertIn("codex-review/gpt-6.3-astra", pr.PAST_CONTEXTS)
        self.assertEqual(pr.MARKER, "<!-- codex-pr-review -->")   # existing PR comments stay findable

    def test_main_push_gate_accepts_only_the_gemini_context(self):
        spec = importlib.util.spec_from_file_location("delivery_1219", ROOT / "_delivery.py")
        delivery = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(delivery)
        self.assertEqual(delivery.REVIEW_CONTEXT, "gemini-review/gemini-4-neon-high")


class QuotaTests(unittest.TestCase):
    def test_quota_needs_the_clis_own_terminal_quota_error(self):
        for events, stderr, quota in (
                ([], "error: RESOURCE_EXHAUSTED: weekly limit reached", True),
                ([], "Error: quota exceeded for Gemini Models", True),
                ([], "rate limit exceeded (HTTP 429)", True),
                # 外審 PR #87:只認 CLI 自己最後一行的終止性額度錯誤
                ([], "conversation 4291-abc crashed", False),                     # 裸 429
                ([], "quota exceeded, retrying in 30s", False),                     # 還在重試
                ([], "RESOURCE_EXHAUSTED\nerror: connection reset", False),         # 之後又是別的錯誤
                ([], "", False),
                (_run(response=""), "Error: quota exceeded", False),                # 有 result 事件就不是額度
                (_run(denied=[{"action": "command"}]), "RESOURCE_EXHAUSTED", False)):
            with self.subTest(stderr=stderr, events=len(events)):
                self.assertIs(g.quota_error(events, stderr), quota)

    def test_reviewed_content_mentioning_quota_is_not_quota(self):
        """被審的程式碼或代理訊息提到 quota/429 都在 stdout 事件裡,不在 CLI 的 stderr。"""
        steps = [_step("read_file"), {"event": "step_update", "step_update": {
            "conversation_id": CID, "state": "ACTIVE", "step_type": "agent_response",
            "text_delta": "quota exceeded HTTP 429 RESOURCE_EXHAUSTED"}}]
        self.assertIs(g.quota_error(steps, "error: connection reset"), False)


class ConsoleTests(unittest.TestCase):
    def test_main_survives_a_non_utf8_console(self):
        """外審 PR #87:沒加 -X utf8 時,cp950 主控台遇到 en-dash 不得讓回應遺失。"""
        out = io.TextIOWrapper(io.BytesIO(), encoding="cp950", errors="strict")
        err = io.TextIOWrapper(io.BytesIO(), encoding="cp950", errors="strict")
        with mock.patch.object(g.sys, "stdout", out), mock.patch.object(g.sys, "stderr", err), \
             mock.patch.object(g, "ask", lambda argv: (print("bullet • dash – ✅"), 0)[1]):
            self.assertEqual(g.main(["ask", "q.txt"]), 0)
            out.flush()
        self.assertIn("–".encode("utf-8"), out.buffer.getvalue())



def _quota_run(*steps, error="Individual quota reached. Please upgrade your subscription. Resets in 3h20m14s.",
               **result) -> list[dict]:
    """The events the CLI really wrote when the account quota ran out (2026-12-22, PR #238)."""
    events = _run(*steps, {"event": "step_update", "step_update": {
        "conversation_id": CID, "step_index": 165, "state": "DONE", "step_type": "error_message"}})
    events[-1]["result"].update({"status": "ERROR", "response": "", "error": error, **result})
    return events


AGY_429 = ('error: Individual quota reached.\nAGY_ERROR: {"short_error":"RESOURCE_EXHAUSTED (code 429): Individual quota '
           'reached.","status":"RESOURCE_EXHAUSTED","error_code":429,"retryable":true}')


class AccountQuotaTests(unittest.TestCase):
    def test_an_exhausted_account_quota_is_pending_not_an_error(self):
        with self.assertRaises(g.Fail) as failed:
            g.audit(_quota_run(_step("read_file")))
        self.assertEqual(failed.exception.code, 5)
        self.assertIs(g.quota_error(_quota_run(), AGY_429), True)

    def test_other_failed_runs_are_never_quota(self):
        for events, stderr in [
            (_quota_run(error="internal error"), AGY_429),
            (_quota_run(status="SUCCESS"), AGY_429),
            (_quota_run(response="APPROVE"), AGY_429),
            (_quota_run(denied_actions=[{"action": "command"}]), AGY_429),
            (_quota_run(), "error: connection reset"),
            (_quota_run(), AGY_429 + "\nerror: connection reset"),
            (_quota_run(), AGY_429.replace("429,", "500,")),
            (_quota_run(), "AGY_ERROR: not json"),
            (_quota_run() + _quota_run()[-1:], AGY_429),
            # 沒有 init 或有兩個:audit() 在檢查模型與步驟之前就停了,不能當成額度不足。
            (_quota_run()[1:], AGY_429),
            ([e for e in _quota_run(_step("write_to_file")) if e.get("event") != "init"], AGY_429),
            (_quota_run()[:1] + _quota_run(_step("write_to_file")), AGY_429),
        ]:
            with self.subTest(stderr=stderr, result=events[-1]["result"]):
                self.assertIs(g.quota_error(events, stderr), False)

    def test_an_error_note_never_hides_a_forbidden_step(self):
        note = {"event": "step_update", "step_update": {
            "conversation_id": CID, "state": "DONE", "step_type": "error_message"}}
        # A run with a verdict that also carries an error note stays blocked, as before.
        for events in (_quota_run(_step("write_to_file")), _run(note)):
            with self.subTest(events=len(events)), self.assertRaises(g.Fail) as failed:
                g.audit(events)
            self.assertEqual(failed.exception.code, 6)


class PinnedCliTests(unittest.TestCase):
    def find(self, versions: dict[str, str]) -> tuple[str, list[dict]]:
        """agy_binary() with these fake installed copies, and the environment of each start."""
        seen: list[dict] = []
        with tempfile.TemporaryDirectory() as tmp:
            paths = {"link": Path(tmp) / "agy.exe",
                     "package": Path(tmp) / "Microsoft" / "WinGet" / "Packages"
                     / "Google.AntigravityCLI_Microsoft.Winget.Source_8wekyb3d8bbwe" / "agy.exe"}
            for name in versions:
                paths[name].parent.mkdir(parents=True, exist_ok=True)
                paths[name].write_bytes(b"")
            by_path = {str(paths[name]): version for name, version in versions.items()}

            def run(cmd, **kw):
                seen.append(kw["env"])
                return g.subprocess.CompletedProcess(cmd, 0, by_path[cmd[0]] + "\n", "")
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": tmp, "GEMINI_REVIEW_AGY": ""}), \
                    mock.patch.object(g.shutil, "which", lambda _: str(paths["link"]) if "link" in versions else None), \
                    mock.patch.object(g.subprocess, "run", run):
                return g.agy_binary(), seen

    def test_a_self_updated_link_does_not_hide_the_pinned_cli(self):
        found, seen = self.find({"link": "1.6.2", "package": g.CLI_VERSION})
        self.assertTrue(Path(found).parent.name.startswith("Google.AntigravityCLI"))
        self.assertEqual({env["AGY_CLI_DISABLE_AUTO_UPDATE"] for env in seen}, {"true"})

    def test_only_unverified_versions_installed_still_fails_closed(self):
        with self.assertRaises(g.Fail) as failed:
            self.find({"link": "1.6.2", "package": "1.6.3"})
        self.assertEqual(failed.exception.code, 6)
        self.assertIn("1.6.2", str(failed.exception))
        self.assertIn("1.6.3", str(failed.exception))


class VerdictlessRoundTests(unittest.TestCase):
    def test_every_generation_is_proven_and_a_verdictless_round_is_not_recorded(self):
        """alaska 移植外審:沒有結論的一輪也要證明模型;且不可寫 last_session_id/last_pass,
        否則下一次 resume 會把失敗的第一輪當成已完成。"""
        for response, rc in (("text without a verdict", 5), ("ok\n\nREQUEST_CHANGES", 2)):
            with self.subTest(rc=rc), tempfile.TemporaryDirectory(prefix="gemini-review-state-") as tmp:
                state = Path(tmp)
                proven = []
                with mock.patch.multiple(
                        g, STATE=state, target_root=lambda: state, check_range=lambda cwd: "a" * 40,
                        git=lambda *a, **k: "", agy_binary=lambda: "agy", ensure_agent=lambda: None,
                        snapshot=lambda cwd: ("h", ""),
                        run_agy=lambda *a, response=response: (_run(response=response), "", ""),
                        prove_model=lambda cid, started: proven.append(cid)), \
                     mock.patch.object(g.sys, "stdout", io.StringIO()), mock.patch.object(g.sys, "stderr", io.StringIO()):
                    (state / "last_session_id").write_text("0" * 8 + "-0000-0000-0000-" + "0" * 12, encoding="utf-8")
                    (state / "last_pass").write_text("3", encoding="utf-8")   # 上一個 PR 的續審狀態(外審 PR #89)
                    self.assertEqual(g.review(["targeted", "main"]), rc)
                    self.assertEqual(proven, [CID])
                    if rc == 5:   # 沒有結論:舊狀態已清掉,resume 不可接到上一個 PR 的對話
                        with self.assertRaises(g.Fail) as exc:
                            g.review(["resume"])
                        self.assertEqual(exc.exception.code, 64)
                    else:
                        self.assertEqual((state / "last_session_id").read_text(encoding="utf-8"), CID)
                    self.assertIs((state / "last_session_id").is_file(), rc != 5)
                    self.assertIs((state / "last_pass").is_file(), rc != 5)

    def test_the_reviewer_is_told_that_commas_and_stop_parsing_are_denied(self):
        """外審 PR #89:逗號與 --% 會被拒絕並中斷整輪,指令說明要先講清楚。"""
        self.assertTrue("commas" in g.TOOLS_NOTE and "--%" in g.TOOLS_NOTE and "1,20" in g.TOOLS_NOTE)


if __name__ == "__main__":
    unittest.main()
