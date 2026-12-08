"""把 specs/守門員.feature 接到 .claude/hooks/guard.py 上（步驟定義）。

這個檔案由 AI 維護。照 Claude Code 的方式，把「AI 要做的動作」用 JSON 從標準輸入交給守門員，
再看它的回答：要求確認（ask）、放行（沒有輸出），或擋下（結束碼 2）。
引號「」裡的字會原封不動傳進來，所以預期結果寫在規格裡，不是寫在這裡。
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../specs/守門員.feature")


def _repo_root() -> Path:
    """往上找到放 .claude/hooks/guard.py 的資料夾（變異測試會把 tests/ 複製到別的地方跑）。"""
    for folder in Path(__file__).resolve().parents:
        if (folder / ".claude" / "hooks" / "guard.py").is_file():
            return folder
    raise FileNotFoundError("找不到 .claude/hooks/guard.py")


ROOT = _repo_root()
GUARD = ROOT / ".claude" / "hooks" / "guard.py"


@pytest.fixture
def run():
    return {"env": None}


def _ask_guard(run, stdin: str):
    done = subprocess.run([sys.executable, str(GUARD)], input=stdin.encode("utf-8"), capture_output=True)
    run["code"], run["out"] = done.returncode, done.stdout.decode("utf-8")


@when(parsers.re(r"AI 要寫入「(?P<path>.+)」"))
def _write(run, path):
    _ask_guard(run, json.dumps({"tool_name": "Write", "tool_input": {"file_path": path, "content": "x"}}))


@when(parsers.re(r"AI 要執行指令「(?P<cmd>.+)」"))
def _bash(run, cmd):
    _ask_guard(run, json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}}))


@when(parsers.re(r"守門員收到「(?P<data>.+)」"))
def _raw(run, data):
    _ask_guard(run, data)


@given("這台電腦沒有裝 uv")
def _no_uv(run, tmp_path):
    """PATH 只留一個空資料夾：找不到 uv，也找不到其他任何程式。"""
    run["env"] = {"PATH": str(tmp_path), "CLAUDE_PROJECT_DIR": str(ROOT)}


@when(parsers.re(r"照「(?P<settings>.+)」的設定，AI 要寫入「(?P<path>.+)」"))
def _hook_command(run, settings, path):
    """照設定檔裡的守門員指令，用 Claude Code 的方式（bash）執行一次。"""
    config = json.loads((ROOT / settings).read_text(encoding="utf-8"))
    command = config["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    event = json.dumps({"tool_name": "Write", "tool_input": {"file_path": path, "content": "x"}})
    done = subprocess.run([shutil.which("bash"), "-c", command], input=event.encode("utf-8"),
                          capture_output=True, env=run["env"])
    run["code"], run["out"] = done.returncode, done.stdout.decode("utf-8")


@then("守門員要求確認")
def _asks(run):
    assert run["code"] == 0, run
    assert json.loads(run["out"])["hookSpecificOutput"]["permissionDecision"] == "ask", run


@then("守門員放行")
def _allows(run):
    assert run["code"] == 0 and run["out"].strip() == "", run


@then("動作被擋下")
def _blocked(run):
    """Claude Code 規定：守門員的結束碼是 2，動作就不會執行。"""
    assert run["code"] == 2, run
