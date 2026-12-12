#!/usr/bin/env bash
# tools/codex_review.sh — 本 repo 唯一的外部 code-review 入口(Codex CLI, read-only)。
#
# 用法:
#   tools/codex_review.sh <mode> <base-ref> [task-context-file]
#   tools/codex_review.sh resume [session-id] [task-context-file]
#
# mode:
#   diff      低風險/局部(文案、註解、CSS、tests-only)     medium / 額外檔 3 / findings 3
#   targeted  一般非 trivial 實作(預設)                     medium / 額外檔 12 / findings 5
#   deep      auth、金流、DB migration、併發、資安、大重構    medium / 額外檔 30 / findings 8
#
# 模型與 effort(使用者 2026-12-12 定案,取代 2026-11-18 的 gpt-6.2-astra / medium 與 2026-10-14 的
# gpt-6.1-sol / xhigh):所有 PR 審查一律 gpt-6.3-astra / medium(需要 Codex CLI 0.177.3 以上,
# 2026-12-12 實測 0.169.1 被拒),
# 不 fallback 到其他模型或較低 effort。模式只差範圍。實際模型/effort/唯讀沙箱由
# scripts/codex_review_identity.py 對 session 紀錄驗證,證明不了就不算一輪(exit 4)。
#   resume    第二輪(僅限 confirmed P0/P1/material P2 修正後);沿用第一輪 session
#
# 設計原則(勿改):
#   * 絕不把完整 diff 放進 prompt 或 argv;Codex 在 repo 內自行跑 git。
#   * --ignore-user-config 隔離 ~/.codex/config.toml(不載 plugins/apps/browser/notify/node_repl)。
#   * --sandbox read-only:Codex 不得寫檔、commit、跑 tests/build/lint/probe。
#   * 迭代到 APPROVE 為止,無輪數上限(使用者定案 2026-07-13,取代舊「最多兩輪」);
#     每一輪都必須 resume 同一 session,不得重建。
#   * 結果只讀「最後一則訊息」(-o),不掃整份輸出 —— 否則 prompt 回顯裡的
#     "APPROVE or REQUEST_CHANGES" 會被誤判(舊 gate script 的真實 bug)。
#
# 環境變數(選用):
#   CODEX_REVIEW_VERIFICATION  本機驗證結果摘要(單/多行字串),會填入 prompt。
#   CODEX_REVIEW_HARDEN=0      關閉 web_search/apps 的額外 -c 硬化(若該 CLI 版本不認這些鍵)。
#   CODEX_REVIEW_STRICT=0      關閉 --strict-config。
#   CODEX_REVIEW_WINDOWS_SANDBOX  Windows 原生沙箱實作:unelevated(預設)或 elevated。
#   CODEX_REVIEW_REPO          被審查的 checkout(預設為本 wrapper 所在的 checkout)。補審舊 PR 時指向歷史
#                              head 的獨立 worktree,wrapper/驗證器仍用目前這份;不是 git work tree 即拒跑。
#   CODEX_REVIEW_CLI           明示要用的 Codex CLI;未設時由 codex_review_identity.py which
#                              挑本機版本最高者。不可是 .cmd/.bat 批次檔:npm 的 codex.cmd 會把多行
#                              prompt 截在第一個換行(2026-11-18 實測),選擇時改用它背後的原生 codex.exe。
#   CODEX_REVIEW_BASE / CODEX_REVIEW_TIP
#                              每個 PR review 一次(2026-10-15):tools/pr_review.py 傳入
#                              merge-base(main, head) 與 PR head 的完整 SHA。本 wrapper 審的是
#                              目前 checkout,所以 TIP 必須等於 HEAD,否則拒跑。
set -uo pipefail

MODEL="gpt-6.3-astra"
HARDEN="${CODEX_REVIEW_HARDEN:-1}"
STRICT="${CODEX_REVIEW_STRICT:-1}"

die() { echo "[codex-review] ERROR: $*" >&2; exit 64; }

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
TOOL_ROOT="$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel 2>/dev/null)" \
  || die "必須在 git repository 內執行。"
# 被審查的 checkout。預設就是本 wrapper 所在的 checkout;補審舊 PR 時,
# tools/pr_review.py --pr N --checkout DIR 以「目前的」wrapper/驗證器審另一個 checkout
# (歷史 head 的 worktree),並用 CODEX_REVIEW_REPO 指過去。該 checkout 不可信:
#   * 必須是 git work tree 的根目錄,且與本工具 checkout 是同一個 repository
#     (共用 git common dir,例如 `git worktree add` 出來的 linked worktree;或兩邊都有 origin 且相同),
#     任一條件不成立 → fail closed(exit 64),且在建立任何審查狀態之前。
#   * 絕不從它選 Python 或 CLI:Python 只取自本工具 checkout 或系統安裝。
if [ -n "${CODEX_REVIEW_REPO:-}" ]; then
  [ -d "$CODEX_REVIEW_REPO" ] \
    && [ "$(git -C "$CODEX_REVIEW_REPO" rev-parse --is-inside-work-tree 2>/dev/null)" = "true" ] \
    && [ -z "$(git -C "$CODEX_REVIEW_REPO" rev-parse --show-prefix 2>/dev/null)" ] \
    || die "CODEX_REVIEW_REPO 不是既有的 git work tree 根目錄: $CODEX_REVIEW_REPO"
  REPO_ROOT="$(git -C "$CODEX_REVIEW_REPO" rev-parse --show-toplevel)" \
    || die "無法解析 CODEX_REVIEW_REPO: $CODEX_REVIEW_REPO"
  tool_common="$(cd "$TOOL_ROOT" && cd "$(git rev-parse --git-common-dir)" && pwd -P)" || tool_common=""
  repo_common="$(cd "$REPO_ROOT" && cd "$(git rev-parse --git-common-dir)" && pwd -P)" || repo_common=""
  # 與 tools/pr_review.py 的 origin_url() 同樣正規化:去掉結尾的 .git 與斜線、不分大小寫。
  norm_origin() { printf '%s' "$1" | sed -E 's#(\.git)?/*$##' | tr '[:upper:]' '[:lower:]'; }
  tool_origin="$(norm_origin "$(git -C "$TOOL_ROOT" remote get-url origin 2>/dev/null || true)")"
  repo_origin="$(norm_origin "$(git -C "$REPO_ROOT" remote get-url origin 2>/dev/null || true)")"
  if [ -n "$tool_common" ] && [ "$tool_common" = "$repo_common" ]; then :
  elif [ -n "$tool_origin" ] && [ "$tool_origin" = "$repo_origin" ]; then :
  else die "CODEX_REVIEW_REPO 與本工具 checkout 不是同一個 repository: $CODEX_REVIEW_REPO"; fi
else
  REPO_ROOT="$TOOL_ROOT"
fi
REPO_NAME="$(basename "$REPO_ROOT")"
# Python(CLI 探索與身分驗證用)只來自本工具 checkout 或系統安裝,不來自被審查的 checkout。
if [ -x "$TOOL_ROOT/.venv/Scripts/python.exe" ]; then PYTHON="$TOOL_ROOT/.venv/Scripts/python.exe"
elif [ -x "$TOOL_ROOT/.venv/bin/python" ]; then PYTHON="$TOOL_ROOT/.venv/bin/python"
elif command -v python >/dev/null 2>&1; then PYTHON="python"
elif command -v python3 >/dev/null 2>&1; then PYTHON="python3"
else die "找不到 Python,無法驗證審查身分。"; fi
STATE_DIR="$REPO_ROOT/.codex-review"
mkdir -p "$STATE_DIR"
USAGE_TSV="$STATE_DIR/usage.tsv"
SESSION_FILE="$STATE_DIR/last_session_id"
PASS_FILE="$STATE_DIR/last_pass"
LAST_MSG="$STATE_DIR/last_message.txt"
RAW_LOG="$STATE_DIR/last_raw.log"

[ -s "$USAGE_TSV" ] || printf 'timestamp\trepository\tmode\tmodel\teffort\tbase_ref\tsession_id\ttokens_used\tresult\tfindings\tpass\n' > "$USAGE_TSV"

MODE="${1:-}"
[ -n "$MODE" ] || die "缺少 mode。用法: $0 <diff|targeted|deep> <base-ref> [task-context-file] | $0 resume [session-id]"

case "$MODE" in
  diff)     EFFORT="medium"; EXTRA_FILE_LIMIT=3;  FINDING_LIMIT=3 ;;
  targeted) EFFORT="medium"; EXTRA_FILE_LIMIT=12; FINDING_LIMIT=5 ;;
  deep)     EFFORT="medium"; EXTRA_FILE_LIMIT=30; FINDING_LIMIT=8 ;;
  resume)   EFFORT="";       EXTRA_FILE_LIMIT="";  FINDING_LIMIT="" ;;
  *) die "未知 mode '$MODE'(可用:diff | targeted | deep | resume)" ;;
esac

# 每個 PR review 一次(使用者 2026-10-15 定案):tools/pr_review.py 在乾淨的 PR head
# checkout 上呼叫,並以環境變數標明整個 PR 範圍。Codex 只看得到這個 checkout,
# 所以 TIP 必須正是 HEAD、BASE 必須是 TIP 的祖先;不符就拒跑,絕不在 prompt 裡
# 描述一個審查者看不到的範圍。兩者都只接受完整 40 位小寫十六進位 SHA。
PR_RANGE=""
if [ -n "${CODEX_REVIEW_BASE:-}${CODEX_REVIEW_TIP:-}" ]; then
  for _sha in "${CODEX_REVIEW_BASE:-}" "${CODEX_REVIEW_TIP:-}"; do
    printf '%s' "$_sha" | grep -Eqx '[0-9a-f]{40}' \
      || die "CODEX_REVIEW_BASE 與 CODEX_REVIEW_TIP 必須同時提供完整 40 位 SHA。"
  done
  [ "$(git -C "$REPO_ROOT" rev-parse --verify --quiet HEAD)" = "$CODEX_REVIEW_TIP" ] \
    || die "CODEX_REVIEW_TIP 不是目前 checkout 的 HEAD;請先切到 PR head 再審。"
  git -C "$REPO_ROOT" merge-base --is-ancestor "$CODEX_REVIEW_BASE" "$CODEX_REVIEW_TIP" 2>/dev/null \
    || die "CODEX_REVIEW_BASE 不是 CODEX_REVIEW_TIP 的祖先。"
  PR_RANGE="${CODEX_REVIEW_BASE}..${CODEX_REVIEW_TIP}"
fi

# ---------- codex 旗標(read-only + 隔離) ----------
build_flags() {   # $1 = effort ; $2 = kind("exec" | "resume",預設 exec)
  # 刻意用不含內層引號的 -c key=value:codex 對 value 先試 TOML,失敗即當字面字串
  # (bare `medium`/`disabled` → 字串;`false` → 布林)。跨 bash/PowerShell quoting 最穩。
  # --json:session id 與 token 用量改由機器可讀事件 + session 紀錄驗證,不再掃文字。
  FLAGS=(--ignore-user-config --json --model "$MODEL" -c "model_reasoning_effort=$1" -c "approval_policy=never" -o "$LAST_MSG")
  if [ "${2:-exec}" = "resume" ]; then
    # `codex exec resume` 旗標集較小:不接受 --sandbox 也不接受 --cd。
    # sandbox 改用 config 鍵 sandbox_mode 覆寫(policy 軸,值 read-only);
    # 工作目錄改由呼叫端 cd 進 $REPO_ROOT 解決。
    FLAGS+=(-c "sandbox_mode=read-only")
  else
    FLAGS+=(--sandbox read-only --cd "$REPO_ROOT")
  fi
  # --ignore-user-config 也隔離 [windows] 設定。原生 Windows 必須明確選擇
  # 沙箱實作,保留 read-only 與 never,不以允許命令或 full-access 繞過限制。
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*)
      REVIEW_WINDOWS_SANDBOX="${CODEX_REVIEW_WINDOWS_SANDBOX:-unelevated}"
      case "$REVIEW_WINDOWS_SANDBOX" in
        unelevated|elevated) ;;
        *) die "CODEX_REVIEW_WINDOWS_SANDBOX 只能是 unelevated 或 elevated。" ;;
      esac
      FLAGS+=(-c "windows.sandbox=$REVIEW_WINDOWS_SANDBOX")
      ;;
  esac
  [ "$STRICT" = "1" ] && FLAGS+=(--strict-config)
  if [ "$HARDEN" = "1" ]; then
    FLAGS+=(-c "web_search=disabled" -c "features.apps=false")
  fi
  # 明確不使用:--ask-for-approval(此 CLI 的 exec 無此旗標,上面以 config 固定 never)、
  #             --skip-git-repo-check、--ephemeral(第二輪要 resume)、--dangerously-*。
}

# 沙箱用受限權杖執行,repo 目錄擁有者是 BUILTIN\Administrators 時 git 會回
# 「dubious ownership」而讀不到 diff。只對審查子行程、只把本 repo 標成 safe:
# GIT_CONFIG_PARAMETERS 屬命令列層級,git 承認它的 safe.directory;不動全域設定。
resolve_cli() {
  if [ -n "${CODEX_REVIEW_CLI:-}" ]; then
    CODEX_CLI="$CODEX_REVIEW_CLI"
  else
    # -X utf8: Python writes the (possibly non-ASCII) path as UTF-8 even when piped.
    CODEX_CLI="$("$PYTHON" -X utf8 "$SCRIPT_DIR/codex_review_identity.py" which | head -1 | tr -d '\r')" ||
      CODEX_CLI=""
  fi
  [ -n "$CODEX_CLI" ] || die "找不到可用的 Codex CLI;不降級到其他模型。"
  case "$(printf '%s' "$CODEX_CLI" | tr 'A-Z' 'a-z')" in
    *.cmd|*.bat) die "Codex CLI 不可是批次檔($CODEX_CLI):多行 prompt 會被截斷。請改指定原生 codex.exe。" ;;
  esac
  echo "[codex-review] cli=$CODEX_CLI"
  local quoted
  quoted="$(printf '%s' "$REPO_ROOT" | sed "s/'/'\\\\''/g")"
  export GIT_CONFIG_PARAMETERS="${GIT_CONFIG_PARAMETERS:+$GIT_CONFIG_PARAMETERS }'safe.directory'='$quoted'"
}

VERIFIED_SID=""
VERIFIED_TOKENS=""
# 實際 session 必須是本輪、本 repo、gpt-6.3-astra/medium/read-only,且審查者收到的 prompt
# 與送出的($PROMPT_SENT)完全相同;$1 = 續審時預期的 session。
verify_actual_session() {
  local identity
  local a=("$SCRIPT_DIR/codex_review_identity.py" --raw-log "$RAW_LOG"
           --repo "$REPO_ROOT" --started-at "$REVIEW_STARTED_AT"
           --proof "$STATE_DIR/last_identity.json" --prompt-file "$PROMPT_SENT")
  rm -f "$STATE_DIR/last_identity.json"
  [ -z "${1:-}" ] || a+=(--expected-session "$1")
  identity="$("$PYTHON" "${a[@]}")" || return 1
  IFS=$'\t' read -r VERIFIED_SID VERIFIED_TOKENS <<< "$identity"
  [ -n "$VERIFIED_SID" ] && [ -n "$VERIFIED_TOKENS" ]
}

# ---------- 解析輸出 ----------
# session id 與 token 只採用 verify_actual_session 驗證過的值;不再掃 transcript 文字
# (曾被審查內容裡的 "tokens used" 字樣污染,2026-07-12)。
extract_session_id() { printf '%s' "$VERIFIED_SID"; }
extract_tokens() { printf '%s' "$VERIFIED_TOKENS"; }
extract_result() {
  # 只認「最後一個非空白行」的精確裁決(prompt 契約:End with exactly APPROVE / REQUEST_CHANGES;
  # 容忍 **APPROVE** 這類 markdown 包裹)。舊版 grep 全文找字:一句「I cannot APPROVE …」的散文
  # 就會被誤判成核准 → gate 誤 push 上產線(Codex review P1)。非精確裁決一律 UNKNOWN(exit 5,人工看)。
  [ -s "$LAST_MSG" ] || { echo "UNKNOWN"; return; }
  local line
  # 取最後一個非空白行,只去除前後「空白」,再對三種明確形式做精確匹配:
  # 裸字 / 平衡 **粗體** / 平衡 `反引號`。不泛剝 * `——那會把 "* APPROVE"(項目符號)、
  # "APP**ROVE"(內部) 誤判為核准(Codex re-review 兩輪 P1)。非以上形式一律 UNKNOWN。
  line="$(grep -vE '^[[:space:]]*$' "$LAST_MSG" | tail -1 | sed -E 's/^[[:space:]]+//; s/[[:space:]]+$//')"
  case "$line" in
    APPROVE|'**APPROVE**'|'`APPROVE`')                         echo "APPROVE" ;;
    REQUEST_CHANGES|'**REQUEST_CHANGES**'|'`REQUEST_CHANGES`') echo "REQUEST_CHANGES" ;;
    *)                                                          echo "UNKNOWN" ;;
  esac
}
extract_findings() {
  [ -s "$LAST_MSG" ] || { echo "unavailable"; return; }
  local n; n="$(grep -ciE '^[[:space:]]*[-*]?[[:space:]]*severity:' "$LAST_MSG" || true)"
  if grep -q 'NO_ACTIONABLE_FINDINGS' "$LAST_MSG"; then echo 0
  elif [ -n "$n" ] && [ "$n" -gt 0 ] 2>/dev/null; then echo "$n"
  else echo "unavailable"; fi
}
is_rate_limited() { grep -qiE 'usage limit|rate limit|try again at' "$RAW_LOG" 2>/dev/null; }

log_usage() {  # $1 mode $2 effort $3 base $4 pass
  local sid tok res fnd
  sid="$(extract_session_id)"; [ -n "$sid" ] || sid="unavailable"
  tok="$(extract_tokens)";     [ -n "$tok" ] || tok="unavailable"
  res="$(extract_result)"
  fnd="$(extract_findings)"
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$REPO_NAME" "$1" "$MODEL" "$2" "$3" "$sid" "$tok" "$res" "$fnd" "$4" >> "$USAGE_TSV"
  [ "$sid" = "unavailable" ] || printf '%s' "$sid" > "$SESSION_FILE"
  echo "$res"
}

# ================= resume(第二輪) =================
if [ "$MODE" = "resume" ]; then
  [ "$#" -le 3 ] || die "用法:$0 resume [session-id] [task-context-file]"
  # UUID 不分大小寫,但 shell 字串比較會分。下方格式檢查接受 A-F,所以把同一個
  # session 用大寫貼上時,會被判成「不同 session」而拒絕 —— 那會把人推去開新
  # session,正是這道守衛要防的事。指定值與紀錄都先正規化成小寫再比較
  # (codex 輸出的 session id 本身就是小寫)。
  SID="$(printf '%s' "${2:-}" | tr 'A-Z' 'a-z')"
  if [ -z "$SID" ]; then
    [ -s "$SESSION_FILE" ] || die "找不到第一輪 session 紀錄($SESSION_FILE 不存在)。請重跑第一輪:$0 <diff|targeted|deep> <base-ref>。續審只能沿用本 repo 記錄的 session,沒有紀錄時明確指定 session id 也會被拒絕;不要用 --last(可能 resume 到別的專案)。"
    SID="$(tr 'A-Z' 'a-z' < "$SESSION_FILE")"
  fi
  # session id 必須是完整 UUID。少了這道守衛時,把別的東西(例如 task-context
  # 檔路徑)誤傳進來會**靜默開一個全新 session**,而輸出看起來與正常 resume
  # 完全相同 —— 等於在不知情的情況下違反「每輪必須 resume 同一 session」。
  #
  # **實測驗證**:`codex exec resume dead-beef-cafe-babe-not-a-uuid` 不會報錯,
  # 它開了一個全新 session(019faec7…,與被指定的 019faeb3… 無關)並照常產出
  # 一份 review。所以這裡必須是錨定的 8-4-4-4-12 十六進位比對,
  # 不能用寬鬆 glob(第一版寫 `[0-9a-fA-F]*-*-*-*-*`,上面那個字串照樣通過)。
  if ! printf '%s' "$SID" | grep -Eq \
      '^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'; then
    die "session id 格式不正確:'$SID'(需為 UUID)。用法:$0 resume [session-id];省略時會讀 $SESSION_FILE。不要把 task-context 檔傳到這個位置。"
  fi
  # 格式正確還不夠。上面那道守衛擋的是「非 UUID 靜默開新 session」,但一個
  # **格式正確卻不同**的 UUID 會 resume 到另一場 review —— 它的 APPROVE 會被
  # 當成本次的裁決,直接放行 push。這正是本檔案開頭第 18-19 行「每一輪都必須
  # resume 同一 session」要防的事,只是換了一個入口。有存檔就必須相符。
  STORED="$({ tr 'A-Z' 'a-z' < "$SESSION_FILE"; } 2>/dev/null || true)"
  if [ -n "$STORED" ] && [ "$SID" != "$STORED" ]; then
    die "指定的 session id 與本 repo 記錄的第一輪 session 不符。
  指定:$SID
  記錄:$STORED
續審必須沿用同一 session。若真要重開一輪全新審查,請跑第一輪
(\`$0 <diff|targeted|deep> <base-ref>\`),不要用 resume 指向別的 session。"
  elif [ -z "$STORED" ]; then
    # 沒有紀錄就沒有東西可比對,等於未經驗證就續審 —— 與「指定到別場」是同一
    # 個洞的另一半。只有明確傳入 SID 才走得到這裡(沒傳時上方已 die)。
    die "本 repo 沒有第一輪 session 紀錄可比對;拒絕以未經驗證的 session id resume。請先跑第一輪。"
  fi
  PREV_PASS="$(cat "$PASS_FILE" 2>/dev/null || echo 0)"
  case "$PREV_PASS" in (''|*[!0-9]*) PREV_PASS=0 ;; esac
  # 2026-07-28:舊版硬性 `[ "$PREV_PASS" = "1" ]`,即「每個 task 最多兩輪」——
  # 那與 CLAUDE.md 現行「迭代到 APPROVE 為止、無輪數上限」(使用者 2026-07-13 定案)
  # 衝突。實務上只能靠**開新 session 繞過**,而那會丟掉前一輪的上下文、
  # 讓審查者重新探索整個 repo(更貴,而且會重複回報已修的東西)。
  # 改為只要求「至少完成過第一輪」。
  [ "$PREV_PASS" -ge 1 ] || die "續審只能在完成第一輪之後執行(目前 pass=$PREV_PASS)。"
  THIS_PASS=$((PREV_PASS + 1))
  # 軟性提醒:每一輪都要花 token,而且「把審查者跑到綠燈」不是目的。
  # 若某條 finding 經證據判定為 REJECTED,應該據理說明而不是再跑一輪。
  if [ "$THIS_PASS" -ge 6 ]; then
    echo "[codex-review] 提醒:這是第 $THIS_PASS 輪。每輪約 0.1-0.2M tokens;" >&2
    echo "               若剩下的 finding 已是邊角推測,請用判斷收尾,不要迴圈到綠燈。" >&2
  fi

  RESUME_EFFORT="medium"  # 2026-11-18:一律 medium,不沿用舊紀錄裡的 effort(含舊的 xhigh)
  RESUME_BASE="$(tail -1 "$USAGE_TSV" | cut -f6)";   [ -n "$RESUME_BASE" ] || RESUME_BASE="unavailable"
  build_flags "$RESUME_EFFORT" resume

  # 舊版寫死 "Second and final review pass" —— 那會誘導審查者收尾,
  # 而現在的規則是跑到 APPROVE 為止。改成標明實際輪次、不宣稱是最後一輪。
  read -r -d '' RESUME_PROMPT <<RP || true
Follow-up review pass #$THIS_PASS. Inspect only the corrections made for CONFIRMED
findings from the previous review. Verify that those defects are resolved and
that the corrections introduced no concrete regression. Do not repeat the
original full repository exploration. Remain strictly read-only: do not modify
files, run tests, builds, linters, package managers, application code, or ad hoc
probes, and do not use web search, browser, apps, connectors, or external MCP
tools. End with exactly APPROVE or REQUEST_CHANGES.
RP
  # 基礎設施中斷可能完全沒讀到來源;新增範圍也不能沿用舊摘要。
  # 續用同一 session 時可補充摘要,與第一輪一樣拒絕完整 diff 輸入。
  RESUME_CTX_FILE="${3:-}"
  if [ -n "$RESUME_CTX_FILE" ]; then
    [ -f "$RESUME_CTX_FILE" ] || die "task-context 檔不存在:$RESUME_CTX_FILE"
    if grep -qE '^(diff --git |@@ |index [0-9a-f]+\.\.)' "$RESUME_CTX_FILE"; then
      die "task-context 檔看起來含有 diff。task-context 只能放任務摘要/驗收標準/預期行為/non-goals/本機測試結果/已知限制。"
    fi
    RESUME_PROMPT+=$'\n\nUPDATED TASK CONTEXT (complete scope and coverage requirements):\n'
    RESUME_PROMPT+="$(cat "$RESUME_CTX_FILE")"
  fi
  # PR flow: the head moved after the fixes; name the exact range under review.
  if [ -n "$PR_RANGE" ]; then
    RESUME_PROMPT+=$'\n\n'"The pull request range is now ${PR_RANGE}; inspect the corrections with git diff/log inside that range."
  fi
  # 續審時上一次裁決所審的 head(pr_review.py 設定):續審必須涵蓋 PREV..TIP 的**所有**變更,
  # 不只修正 —— 否則 APPROVE 後再推的其他 commit 會在「只看修正」的指示下被略過。
  PREV_TIP="${CODEX_REVIEW_PREV_TIP:-}"
  if [ -n "$PREV_TIP" ]; then
    printf '%s' "$PREV_TIP" | grep -Eqx '[0-9a-f]{40}' || die "CODEX_REVIEW_PREV_TIP 必須是完整 40 碼 SHA。"
    # PR_RANGE 只在 CODEX_REVIEW_BASE/TIP 皆有效且 TIP 正是 HEAD 時才會設定(見上方檢查)。
    [ -n "$PR_RANGE" ] || die "CODEX_REVIEW_PREV_TIP 只用於 PR 續審(需同時有 CODEX_REVIEW_BASE 與 CODEX_REVIEW_TIP)。"
    git -C "$REPO_ROOT" merge-base --is-ancestor "$PREV_TIP" "$CODEX_REVIEW_TIP" 2>/dev/null \
      || die "CODEX_REVIEW_PREV_TIP 不是 CODEX_REVIEW_TIP 的祖先;請重跑第一輪。"
    # An APPROVE here covers the whole new head, so every new commit is in scope.
    RESUME_PROMPT+=$'\n\n'"Scope override: your previous verdict covered ${PREV_TIP}. Review EVERY change in ${PREV_TIP}..${CODEX_REVIEW_TIP} (git log/diff ${PREV_TIP}..${CODEX_REVIEW_TIP}), not only corrections: any other commit pushed since then gets the same full review contract, severities and limits as the first pass. Also confirm the previous CONFIRMED findings are resolved."
  fi
  # 反駁續審(使用者定案 2026-10-15):實作者以證據 REJECTED 的 finding,可在同一 session
  # 請審查者重新查證一次;審查者必須自己在 repo 裡核實,不能只憑說法撤回。
  REBUTTAL_FILE="${CODEX_REVIEW_REBUTTAL_FILE:-}"
  if [ -n "$REBUTTAL_FILE" ]; then
    [ -f "$REBUTTAL_FILE" ] || die "rebuttal 檔不存在:$REBUTTAL_FILE"
    # 縮排的 diff 也算(與 tools/pr_review.py 的 DIFF_MARKER 同一套標記)。
    if grep -qE '^[[:blank:]]*(diff --git[[:blank:]]|@@|index [0-9a-f]+\.\.|(---|\+\+\+)[[:blank:]]+[^[:space:]])' "$REBUTTAL_FILE"; then
      die "rebuttal 檔看起來含 diff。只能放對 REJECTED finding 的證據說明。"
    fi
    RESUME_PROMPT+=$'\n\n'"Implementer rebuttal: the implementer validated your previous findings against the code and REJECTED the ones below with evidence; no code was changed for them. Re-examine each rejected finding in the repository yourself (read-only). Withdraw it only if the evidence holds; otherwise keep it and state the concrete reason. Never withdraw a finding on assertion alone. Rebuttal text:"$'\n'"$(cat "$REBUTTAL_FILE")"
  fi

  PROMPT_SENT="$STATE_DIR/last_prompt.txt"
  printf '%s' "$RESUME_PROMPT" > "$PROMPT_SENT"
  echo "[codex-review] resume session=$SID effort=$RESUME_EFFORT (pass $THIS_PASS)"
  : > "$LAST_MSG"
  # resume 無 --cd:改在 subshell 內 cd 進 repo,讓 Codex 在正確目錄跑 git。
  resolve_cli
  REVIEW_STARTED_AT="$("$PYTHON" -c 'import time; print(time.time())')" || die "Python unavailable"
  ( cd "$REPO_ROOT" && "$CODEX_CLI" exec resume "$SID" "${FLAGS[@]}" "$RESUME_PROMPT" < /dev/null ) 2>&1 | tee "$RAW_LOG"
  CODEX_RC=${PIPESTATUS[0]}
  # codex 啟動失敗(參數錯誤等)且完全沒產生 review → 不消耗額度、不計為第二輪。
  if [ "$CODEX_RC" -ne 0 ] && [ ! -s "$LAST_MSG" ]; then
    die "codex exec resume 啟動失敗(exit=$CODEX_RC),未產生任何 review;不計為一輪(pass 仍為 $PREV_PASS,修正後可再試)。"
  fi
  if ! verify_actual_session "$SID"; then
    echo "[codex-review] 實際 session 驗證失敗(模型/effort/沙箱/session 不符)—— 本輪不計,勿據此 push。" >&2
    exit 4
  fi
  echo "$THIS_PASS" > "$PASS_FILE"
  RESULT="$(log_usage "resume" "$RESUME_EFFORT" "$RESUME_BASE" "$THIS_PASS")"
  echo; echo "[codex-review] result=$RESULT (pass $THIS_PASS)"
  # 限流只在「沒有取得明確裁決」時才有意義:transcript 內文提到 rate limit 字樣
  # (例如 review 對象本身在討論限流)不可推翻已完成的裁決(2026-07-12 實際誤判過)。
  case "$RESULT" in
    APPROVE) exit 0 ;;
    REQUEST_CHANGES) exit 2 ;;
    *)
      if is_rate_limited; then echo "[codex-review] Codex 限流,結果不可信。" >&2; exit 4; fi
      exit 5 ;;
  esac
fi

# ================= 第一輪 =================
BASE="${2:-}"
[ -n "$BASE" ] || die "缺少 base-ref。例:$0 $MODE origin/main [task-context-file]"
git -C "$REPO_ROOT" rev-parse --verify --quiet "${BASE}^{commit}" >/dev/null \
  || die "base-ref '$BASE' 不存在或無法解析為 commit。請提供有效的 base(如 origin/main)。"
if [ -n "$PR_RANGE" ] && [ "$(git -C "$REPO_ROOT" rev-parse --verify --quiet "${BASE}^{commit}")" != "$CODEX_REVIEW_BASE" ]; then
  die "base-ref 與 CODEX_REVIEW_BASE 不一致;PR review 的 base 必須正是 merge-base(main, head)。"
fi

CTX_FILE="${3:-}"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
if [ -n "$CTX_FILE" ]; then
  [ -f "$CTX_FILE" ] || die "task-context 檔不存在:$CTX_FILE"
  if grep -qE '^(diff --git |@@ |index [0-9a-f]+\.\.)' "$CTX_FILE"; then
    die "task-context 檔看起來含有 diff。task-context 只能放任務摘要/驗收標準/預期行為/non-goals/本機測試結果/已知限制。"
  fi
  cp "$CTX_FILE" "$TMP/ctx.txt"
else
  printf '(no task context supplied)\n' > "$TMP/ctx.txt"
fi
if [ -n "${CODEX_REVIEW_VERIFICATION:-}" ]; then
  # verification 同樣會進 prompt:套用與 task-context 相同的 diff 攔截(prompt 絕不含 diff 的
  # 不變式必須涵蓋「每一條」入 prompt 的路徑,不能只守 ctx 檔;Codex re-review P1)。
  if printf '%s\n' "$CODEX_REVIEW_VERIFICATION" | grep -qE '^(diff --git |@@ |index [0-9a-f]+\.\.)'; then
    die "CODEX_REVIEW_VERIFICATION 看起來含有 diff。驗證摘要只放本機 lint/type/test/build 結果,不得貼 diff。"
  fi
  printf '%s\n' "$CODEX_REVIEW_VERIFICATION" > "$TMP/ver.txt"
else printf '(not supplied by caller)\n' > "$TMP/ver.txt"; fi

# 靜態 prompt(quoted heredoc:反引號/大括號皆為字面值,絕不含 diff)
cat > "$TMP/prompt.txt" <<'PROMPT'
You are an independent senior software engineer performing a read-only code
review of an implementation written by another coding model.

REVIEW MODE:
{{MODE}}

REVIEW BASE:
{{BASE}}

TASK CONTEXT:
{{TASK_CONTEXT}}

LOCAL VERIFICATION:
{{VERIFICATION_RESULTS}}

Operate strictly in read-only mode.

Do not modify, create, delete, rename, format, stage, commit, revert, or patch
any file.

Do not install dependencies.

Do not run tests, builds, linters, formatters, package managers, migrations,
application code, or ad hoc Python/Node probes.

Do not use web search, browser, computer use, apps, connectors, plugins, or
external MCP tools.

Start from the repository's actual Git state:

1. Inspect `git status --short`.
2. Inspect staged and unstaged changes.
3. When a valid base ref is supplied, calculate the merge base and inspect the
   branch diff against it.
4. Include relevant untracked source files explicitly.
5. Identify the exact runtime behavior changed by the implementation.

Start from the diff, but do not limit the review to changed lines when directly
related repository context is required.

Repository exploration must be driven by a concrete concern raised by the
diff.

Prioritize:

1. Direct callers and downstream consumers.
2. Referenced interfaces, schemas, shared types, and contracts.
3. Tests directly related to the changed behavior.
4. One analogous implementation when required.

Do not perform a whole-repository audit.

Unless a concrete P0 or P1 risk requires expansion:

- inspect no more than {{EXTRA_FILE_LIMIT}} additional files outside the diff
- report no more than {{FINDING_LIMIT}} findings
- do not inspect unrelated directories
- do not inspect generated files, vendored code, build output, caches, or
  dependency directories
- stop when no high-confidence actionable failure path remains

Report only concrete defects involving:

- incorrect behavior
- regression
- security or authorization
- data integrity
- compatibility
- concurrency or idempotency
- resource leaks
- material error-handling failures
- realistic performance pathologies

Do not report:

- style preferences
- naming preferences
- formatting
- optional refactors
- generic best practices
- speculative concerns
- pre-existing unrelated problems
- missing comments
- duplicated findings
- issues already prevented by existing validation or contracts

Every finding must include:

- severity: P0, P1, P2, or P3
- confidence: high, medium, or low
- exact file and smallest useful line range
- concrete trigger
- observable failure
- repository evidence
- why existing tests do not detect it
- minimal correction direction

If no qualifying defect is found, output:

NO_ACTIONABLE_FINDINGS

End with exactly one of:

APPROVE
REQUEST_CHANGES
PROMPT

# 以 sed 注入。s||| 置換只用於 MODE(白名單 case)與上限(數字字面值)。
# BASE 是使用者可控值:git 允許 ref 名含 | & +,rev 語法還有 @{...} 帶空白——
# 一律走與 TASK_CONTEXT 相同的 r/d 檔案注入(內容逐位元組照放,無 sed replacement 語意;
# Codex review P2 兩輪:跳脫在 GNU sed 上實測不可靠、字元白名單又誤拒合法 ref,r/d 才是正解;
# 亦與 .ps1 的字面 .Replace() 行為對齊)。置換失敗即中止,不帶壞 prompt 呼叫 codex。
printf '%s\n' "$BASE" > "$TMP/base.txt"
if [ -n "$PR_RANGE" ]; then
  printf 'Committed range %s (one whole pull request: merge-base of main .. exact PR head).\n' \
    "$PR_RANGE" >> "$TMP/base.txt"
fi
sed -i -e "s|{{MODE}}|$MODE|" \
       -e "s|{{EXTRA_FILE_LIMIT}}|$EXTRA_FILE_LIMIT|" -e "s|{{FINDING_LIMIT}}|$FINDING_LIMIT|" "$TMP/prompt.txt" \
  || die "prompt 構建失敗(sed 置換錯誤)"
sed -i -e "/{{BASE}}/r $TMP/base.txt" -e "/{{BASE}}/d" "$TMP/prompt.txt"
sed -i -e "/{{TASK_CONTEXT}}/r $TMP/ctx.txt" -e "/{{TASK_CONTEXT}}/d" "$TMP/prompt.txt"
sed -i -e "/{{VERIFICATION_RESULTS}}/r $TMP/ver.txt" -e "/{{VERIFICATION_RESULTS}}/d" "$TMP/prompt.txt"

build_flags "$EFFORT"
echo "[codex-review] mode=$MODE effort=$EFFORT base=$BASE model=$MODEL (pass 1, read-only, user-config ignored)"
# 新的第一輪開始,上一個任務的 session 紀錄就不再代表「本次的第一輪」。
# log_usage 只在抓得到 session id 時才覆寫紀錄;若這一輪抓不到,舊紀錄會原封
# 留下,之後不帶參數的 resume 就會續到上一個任務、拿它的 APPROVE 放行 push。
# 先刪掉,讓 resume 的「無紀錄就拒絕」守衛接手。
rm -f "$SESSION_FILE"
echo 0 > "$PASS_FILE"
: > "$LAST_MSG"
# stdin 必須明確關閉:codex exec 在 stdin 不是終端機時會印出
# "Reading additional input from stdin..." 並一直等下去。2026-10-14 在背景
# 執行時實際卡了 4.5 小時,直到手動結束才以「啟動失敗」收場。
resolve_cli
PROMPT_SENT="$STATE_DIR/last_prompt.txt"
cp "$TMP/prompt.txt" "$PROMPT_SENT"
REVIEW_STARTED_AT="$("$PYTHON" -c 'import time; print(time.time())')" || die "Python unavailable"
"$CODEX_CLI" exec "${FLAGS[@]}" "$(cat "$TMP/prompt.txt")" < /dev/null 2>&1 | tee "$RAW_LOG"
CODEX_RC=${PIPESTATUS[0]}
# codex 啟動失敗(參數錯誤等)且完全沒產生 review → 不消耗額度、不記為一輪、不寫 pass。
if [ "$CODEX_RC" -ne 0 ] && [ ! -s "$LAST_MSG" ]; then
  die "codex exec 啟動失敗(exit=$CODEX_RC),未產生任何 review。請檢查 CLI 版本與旗標。"
fi
if ! verify_actual_session; then
  echo "[codex-review] 實際 session 驗證失敗(模型/effort/沙箱/session 不符)—— 本輪不計,勿據此 push。" >&2
  exit 4
fi

echo 1 > "$PASS_FILE"
RESULT="$(log_usage "$MODE" "$EFFORT" "$BASE" 1)"
echo; echo "[codex-review] result=$RESULT (pass 1)  usage → $USAGE_TSV"
# 限流只在「沒有取得明確裁決」時才有意義(理由同 resume 區塊;曾實際誤判)。
case "$RESULT" in
  APPROVE) exit 0 ;;
  REQUEST_CHANGES) exit 2 ;;
  *)
    if is_rate_limited; then echo "[codex-review] Codex 限流,結果不可信,勿據此 push。" >&2; exit 4; fi
    echo "[codex-review] 未取得明確 APPROVE/REQUEST_CHANGES;請人工檢視 $LAST_MSG" >&2; exit 5 ;;
esac
