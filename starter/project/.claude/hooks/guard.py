"""Claude Code 的守門員：AI 要動「規格」或「關卡」時，一定先停下來問人。

規格（*.feature）是人寫的合約；關卡（CI 設定、覆蓋率門檻、CLAUDE.md、這個守門員本身）是防止改 A 壞 B 的機制。
.claude/settings.json 的 permissions.ask 也會對同樣的檔案跳視窗；這個守門員另外攔「用指令改檔案」的情況。
AI 如果可以自己改這兩種檔案，就能「改測試讓測試通過」，所以這些修改一律跳出確認視窗，由人決定。
其他檔案照常放行。

Claude Code 會把要執行的動作用 JSON 從標準輸入傳進來；我們回傳 permissionDecision = "ask"。
"""
import json
import re
import sys

SPEC = re.compile(r"(\.feature$|(^|/)ux/[^/]+\.json$)")
GATES = re.compile(r"(^|/)(\.github/workflows/|\.claude/|pyproject\.toml$|tools/report\.py$|CLAUDE\.md$)")
BASH_TOUCH = re.compile(
    r"\.feature\b|ux/[^ ]*\.json|\.github/workflows|\.claude/|pyproject\.toml|tools/report\.py|CLAUDE\.md"
)
BASH_WRITE = re.compile(
    r"(\bsed\b.*-i|>|\btee\b|\brm\b|\bmv\b|\bcp\b|\bperl\b.*-i|git\s+(checkout|restore|rm|mv)|truncate)"
)


def reason_for(path: str) -> str | None:
    if SPEC.search(path):
        return (f"AI 想修改規格或設計檔 {path}。規格和設計只能由你決定：請先看 AI 說明要改什麼、為什麼。"
                "如果只是為了讓測試通過而改規格，請拒絕。")
    if GATES.search(path):
        return (f"AI 想修改給 AI 的規則或自動檢查的設定 {path}（例如 CLAUDE.md、測試關卡、覆蓋率門檻）。"
                "這會影響「改 A 壞 B」的防線，請確認 AI 的理由再同意。")
    return None


def main() -> None:
    event = json.loads(sys.stdin.buffer.read().decode("utf-8"))   # Windows 也用 UTF-8 讀
    tool, data = event.get("tool_name", ""), event.get("tool_input", {}) or {}
    reason = None
    if tool == "Bash":
        cmd = data.get("command", "")
        if BASH_TOUCH.search(cmd) and BASH_WRITE.search(cmd):
            reason = "AI 想用指令改動規格或自動檢查的設定：\n" + cmd[:300] + "\n請確認 AI 的理由再同意。"
    else:
        path = (data.get("file_path") or data.get("notebook_path") or "").replace("\\", "/")
        reason = reason_for(path)
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": reason,
        }}))                                   # 中文轉成跳脫字元，Windows 終端機也不會亂碼


if __name__ == "__main__":
    main()
