"""把 specs/守門員.feature 接到 .claude/hooks/guard.py 上（步驟定義）。

這個檔案由 AI 維護。照 Claude Code 的方式，把「AI 要做的動作」用 JSON 從標準輸入交給守門員，
再看它的回答：要求確認（ask）、放行（沒有輸出），或擋下（結束碼 2）。
引號「」裡的字會原封不動傳進來，所以預期結果寫在規格裡，不是寫在這裡。
"""
import json
import os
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
def run(tmp_path):
    """每個場景各用一個暫存資料夾放守門員的紀錄，不會被上一個場景或平常開發留下的紀錄影響。"""
    (tmp_path / "紀錄").mkdir()
    return {"env": None, "guard_env": {**os.environ, "TMPDIR": str(tmp_path / "紀錄"),
                                       "TEMP": str(tmp_path / "紀錄"), "TMP": str(tmp_path / "紀錄"),
                                       "CLAUDE_PROJECT_DIR": str(ROOT)}}


def _ask_guard(run, stdin: str):
    done = subprocess.run([sys.executable, str(GUARD)], input=stdin.encode("utf-8"), capture_output=True,
                          env=run["guard_env"])
    run["code"], run["out"] = done.returncode, done.stdout.decode("utf-8")


@when(parsers.re(r"AI 要寫入「(?P<path>.+)」"))
def _write(run, path):
    _ask_guard(run, json.dumps({"tool_name": "Write", "tool_input": {"file_path": path, "content": "x"}}))


@when(parsers.re(r"AI 要執行指令「(?P<cmd>.+)」"))
def _bash(run, cmd):
    """指令從專案根目錄執行（跟 Claude Code 一樣），所以 practice/specs 這類路徑對得到真的資料夾。
    場景前面做了假專案（「專案裡有…」）時，改在假專案裡執行，守門員才看得到兩個動作之間被改的檔案。"""
    if "project" not in run:
        _ask_guard(run, json.dumps({"tool_name": "Bash", "cwd": str(ROOT), "tool_input": {"command": cmd}}))
        return
    event = {"hook_event_name": "PreToolUse", "cwd": str(run["project"]), "tool_name": "Bash",
             "tool_input": {"command": cmd}}
    done = subprocess.run([sys.executable, str(GUARD)], input=json.dumps(event).encode("utf-8"),
                          capture_output=True, env={**run["guard_env"], "CLAUDE_PROJECT_DIR": str(run["project"])})
    run["code"], run["out"] = done.returncode, done.stdout.decode("utf-8")


@when(parsers.re(r"守門員收到「(?P<data>.+)」"))
def _raw(run, data):
    _ask_guard(run, data)


@given("這台電腦沒有裝 uv")
def _no_uv(run, tmp_path):
    """PATH 只留一個空資料夾：找不到 uv，也找不到其他任何程式。"""
    run["env"] = {"PATH": str(tmp_path), "CLAUDE_PROJECT_DIR": str(ROOT)}


def _claude_bash() -> str:
    """Claude Code 執行守門員指令用的 bash。Windows 上是 Git Bash（可用 CLAUDE_CODE_GIT_BASH_PATH 指定），
    不是 C:\\Windows\\System32\\bash.exe（那是 WSL，Claude Code 不會用它）。"""
    if sys.platform != "win32":
        return shutil.which("bash")
    if os.environ.get("CLAUDE_CODE_GIT_BASH_PATH"):
        return os.environ["CLAUDE_CODE_GIT_BASH_PATH"]
    # 不看先找到哪個 git.exe（可能是 Git\cmd、Git\ucrt64\bin 或 scoop 的捷徑），直接問 git 裝在哪裡：
    # 回答是 …\Git\mingw64（或 ucrt64）\libexec\git-core，往上三層就是 Git 的資料夾
    exec_path = subprocess.run(["git", "--exec-path"], capture_output=True, text=True, encoding="utf-8",
                               check=True).stdout.strip()
    root = Path(exec_path).parents[2]
    return str(next(p for p in (root / "bin" / "bash.exe", root / "usr" / "bin" / "bash.exe") if p.is_file()))


@when(parsers.re(r"照「(?P<settings>.+)」的設定，AI 要寫入「(?P<path>.+)」"))
def _hook_command(run, settings, path):
    """照設定檔裡的守門員指令，用 Claude Code 的方式（bash）執行一次。"""
    config = json.loads((ROOT / settings).read_text(encoding="utf-8"))
    command = config["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    event = json.dumps({"tool_name": "Write", "tool_input": {"file_path": path, "content": "x"}})
    done = subprocess.run([_claude_bash(), "-c", command], input=event.encode("utf-8"),
                          capture_output=True, env=run["env"])
    run["code"], run["out"] = done.returncode, done.stdout.decode("utf-8")


@then("守門員要求確認")
def _asks(run):
    assert run["code"] == 0 and run["out"].strip(), run     # 先比對有回答，沒回答（放行）就是比對沒過，不是報錯
    assert json.loads(run["out"])["hookSpecificOutput"]["permissionDecision"] == "ask", run


@then("守門員放行")
def _allows(run):
    assert run["code"] == 0 and run["out"].strip() == "", run


@then("動作被擋下")
def _blocked(run):
    """Claude Code 規定：守門員的結束碼是 2，動作就不會執行。"""
    assert run["code"] == 2, run


@when(parsers.re(r"AI 要用 PowerShell 執行指令「(?P<cmd>.+)」"))
def _powershell(run, cmd):
    _ask_guard(run, json.dumps({"tool_name": "PowerShell", "tool_input": {"command": cmd}}))


# ---- 事後檢查：在暫存資料夾做一個小專案，照 Claude Code 的順序呼叫守門員：動作前、動作、動作後 ----

@given(parsers.re(r"專案裡有「(?P<a>.+)」和「(?P<b>.+)」"))
def _project(run, tmp_path, a, b):
    project = tmp_path / "專案"
    for name in (a, b):
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text("原本的內容\n", encoding="utf-8")
    run["project"] = project


def _guard_event(run, event_name: str):
    event = {"hook_event_name": event_name, "cwd": str(run["project"]),
             "tool_name": "Bash", "tool_input": {"command": "python 做事.py"}}
    env = {**run["guard_env"], "CLAUDE_PROJECT_DIR": str(run["project"])}
    done = subprocess.run([sys.executable, str(GUARD)], input=json.dumps(event).encode("utf-8"),
                          capture_output=True, env=env)
    run["code"], run["out"] = done.returncode, done.stdout.decode("utf-8")


@when(parsers.re(r"AI 執行一個指令，執行時(?P<what>改了|刪掉了|新增了)「(?P<name>.+)」"))
def _act(run, what, name):
    _guard_event(run, "PreToolUse")
    target = run["project"] / name
    if what == "刪掉了":
        target.unlink()
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("被改過的內容\n", encoding="utf-8")
    _guard_event(run, "PostToolUse")


@then(parsers.re(r"守門員提醒「(?P<text>.+)」"))
def _warns(run, text):
    assert run["code"] == 0, run
    out = json.loads(run["out"])
    assert text in out["systemMessage"], out
    assert text in out["hookSpecificOutput"]["additionalContext"], out


@then("守門員沒有提醒")
def _quiet(run):
    assert run["code"] == 0 and run["out"].strip() == "", run


@when(parsers.re(r"AI 要執行一個很長的指令，最後才寫入「(?P<path>.+)」"))
def _long_bash(run, path):
    cmd = "echo " + "x" * 400 + " && printf ok > " + path
    _bash(run, cmd)


@then(parsers.re(r"確認說明寫出「(?P<text>.+)」"))
def _reason_says(run, text):
    reason = json.loads(run["out"])["hookSpecificOutput"]["permissionDecisionReason"]
    assert text in reason, reason



@then(parsers.re(r"「(?P<folder>.+)」裡的「(?P<name>.+)」會被 git 忽略"))
def _git_ignores(folder, name):
    # --no-index：就算這個檔案已經被提交過，也只看 .gitignore 有沒有寫
    # core.excludesFile 設成空的：不看這台電腦個人的忽略清單，只看專案自己的 .gitignore
    result = subprocess.run(
        ["git", "-c", "core.excludesFile=", "check-ignore", "--no-index", "-q", f"{folder}/{name}"],
        cwd=ROOT,
        capture_output=True,
    )
    assert result.returncode == 0, f"{folder}/.gitignore 沒有排除 {name}"


# ---- 兩個動作之間被改了 ----

@given("AI 執行完一個指令，沒有動到規格")
def _one_clean_action(run):
    _guard_event(run, "PreToolUse")
    _guard_event(run, "PostToolUse")


@when(parsers.re(r"「(?P<name>.+)」在兩個動作之間被改了"))
def _changed_between(run, name):
    (run["project"] / name).write_text("兩個動作之間被改過\n", encoding="utf-8")


@when(parsers.re(r"AI 執行一個指令，途中刪掉了「(?P<name>.+)」，但指令失敗、沒有做事後檢查"))
def _failed_action(run, name):
    _guard_event(run, "PreToolUse")
    (run["project"] / name).unlink()


@when("AI 要開始下一個動作")
def _next_action(run):
    _guard_event(run, "PreToolUse")


@then(parsers.re(r"確認說明沒有寫「(?P<text>.+)」"))
def _reason_not(run, text):
    reason = json.loads(run["out"])["hookSpecificOutput"]["permissionDecisionReason"]
    assert text not in reason, reason

