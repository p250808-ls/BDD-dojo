"""Claude Code 的守門員：AI 要動「規格」或「關卡」時，一定先停下來問人。

規格（*.feature）是人寫的合約；關卡（CI 設定、覆蓋率門檻、CLAUDE.md、這個守門員本身）是防止改 A 壞 B 的機制。
.claude/settings.json 的 permissions.ask 也會對同樣的檔案跳視窗；這個守門員另外攔「用指令改檔案」的情況。
AI 如果可以自己改這兩種檔案，就能「改測試讓測試通過」，所以這些修改一律跳出確認視窗，由人決定。
其他檔案照常放行。

Claude Code 會把要執行的動作用 JSON 從標準輸入傳進來；我們回傳 permissionDecision = "ask"。
守門員自己出狀況（看不懂收到的資料、程式出錯）時，一律當成「要問人」，不可以當作沒事放行；
連 Python 都跑不起來（例如沒裝 uv）時，由 settings.json 的指令以結束碼 2 擋下。
"""
import json
import re
import sys

SPEC = re.compile(r"(\.feature$|(^|/)ux/[^/]+\.json$)")
# 測試和覆蓋率的設定檔：新增一個就能把程式排除在覆蓋率外、或讓測試被跳過，所以也算關卡
TEST_CONFIG = r"\.coveragerc|\.?pytest\.ini|setup\.cfg|tox\.ini|conftest\.py"
GATES = re.compile(
    r"(^|/)(\.github/workflows/|\.claude/|pyproject\.toml$|tools/report\.py$|CLAUDE\.md$|(" + TEST_CONFIG + r")$)"
)
BASH_TOUCH = re.compile(
    r"\.feature\b|ux/[^ ]*\.json|\.github/workflows|\.claude/|pyproject\.toml|tools/report\.py|CLAUDE\.md|"
    + TEST_CONFIG
)
BASH_WRITE = re.compile(
    r"(\bsed\b.*-i|>|\btee\b|\brm\b|\bmv\b|\bcp\b|\bperl\b.*-i|git\s+(checkout|restore|rm|mv)|truncate)"
)


def reason_for(path: str) -> str | None:
    if SPEC.search(path):
        return (f"AI 想修改規格或設計檔 {path}。規格和設計只能由你決定：請先看 AI 說明要改什麼、為什麼。"
                "如果只是為了讓測試通過而改規格，請拒絕。")
    if GATES.search(path):
        return (f"AI 想修改給 AI 的規則或自動檢查的設定 {path}（例如 CLAUDE.md、測試關卡、覆蓋率門檻、測試設定）。"
                "這會影響「改 A 壞 B」的防線，請確認 AI 的理由再同意。")
    return None


def decide(raw: bytes) -> str | None:
    """回傳要問人的理由；None 代表放行。"""
    event = json.loads(raw.decode("utf-8"))   # Windows 也用 UTF-8 讀
    tool, data = event.get("tool_name", ""), event.get("tool_input", {}) or {}
    if tool == "Bash":
        cmd = data.get("command", "")
        if BASH_TOUCH.search(cmd) and BASH_WRITE.search(cmd):
            return "AI 想用指令改動規格或自動檢查的設定：\n" + cmd[:300] + "\n請確認 AI 的理由再同意。"
        return None
    path = (data.get("file_path") or data.get("notebook_path") or "").replace("\\", "/")
    return reason_for(path)


def main() -> None:
    try:
        reason = decide(sys.stdin.buffer.read())
    except Exception as error:  # noqa: BLE001 — 守門員出任何錯都不可以放行
        reason = (f"守門員看不懂這個動作（{type(error).__name__}），為了安全先停下來問你。"
                  "請看 AI 要做什麼；不確定就拒絕。")
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": reason,
        }}))                                   # 中文轉成跳脫字元，Windows 終端機也不會亂碼


if __name__ == "__main__":
    main()
