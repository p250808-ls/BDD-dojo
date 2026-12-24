"""把 specs/環境檢查.feature 接到 tools/check_env.py 和守門員設定上（步驟定義）。

這個檔案由 AI 維護。「這台電腦有／沒有……」用暫存資料夾裡的假程式模擬（PATH 只放這個資料夾），
假程式被呼叫時會留下紀錄，用來確認檢查沒有偷偷安裝東西。不碰這台電腦真的程式，也不會真的安裝。
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../specs/環境檢查.feature")


def _repo_root() -> Path:
    """往上找到 repo 的根目錄（變異測試會把 tests/ 複製到別的地方跑）。"""
    for folder in Path(__file__).resolve().parents:
        if (folder / "CLAUDE.md").is_file() and (folder / "starter").is_dir():
            return folder
    raise FileNotFoundError("找不到 repo 的根目錄")


ROOT = _repo_root()
CHECK = ROOT / "practice" / "tools" / "check_env.py"
PROGRAMS = ["uv", "git"]


@pytest.fixture
def run(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    return {"bin": bin_dir, "ready": False}


def _fake(bin_dir: Path, name: str):
    """假的程式：被呼叫時把參數記到 called-<名稱>.txt。"""
    if sys.platform == "win32":
        (bin_dir / f"{name}.cmd").write_text(f'@echo %*>>"%~dp0called-{name}.txt"\r\n', encoding="utf-8")
    else:
        script = bin_dir / name
        script.write_text(f'#!/bin/sh\necho "$@" >> "$(dirname "$0")/called-{name}.txt"\n', encoding="utf-8")
        script.chmod(0o755)


def _computer(run, without: str | None = None):
    """做一台假電腦：有 winget（安裝用），還有除了 without 以外的每個需要的程式。"""
    for name in ["winget", *PROGRAMS]:
        if name != without:
            _fake(run["bin"], name)
    run["ready"] = True


@given("這台電腦有 uv 和 git")
def _has_all(run):
    _computer(run)


@given(parsers.re(r"這台電腦沒有 (?P<name>.+)"))
def _lacks(run, name):
    _computer(run, without=name)


@when("檢查需要的程式")
def _check(run, tmp_path):
    if not run["ready"]:          # 場景沒說這台電腦有什麼：當成都裝好了
        _computer(run)
    env = {**os.environ, "PATH": str(run["bin"])}
    done = subprocess.run([sys.executable, str(CHECK)], cwd=tmp_path, env=env, capture_output=True)
    run["code"], run["out"] = done.returncode, done.stdout.decode("utf-8")


@then("檢查通過")
def _passes(run):
    assert run["code"] == 0, run["out"]


@then(parsers.re(r"檢查沒通過，說明寫「(?P<text>.+)」"))
def _fails(run, text):
    assert run["code"] == 1, run["out"]
    assert text in run["out"], run["out"]


@then(parsers.re(r"建議的安裝指令是「(?P<command>.+)」"))
def _suggests(run, command):
    assert f"：{command}" in run["out"], run["out"]


@then("沒有執行任何安裝")
def _installed_nothing(run):
    called = sorted(p.name for p in run["bin"].glob("called-*.txt"))
    assert not called, f"檢查時呼叫了這些程式：{called}"


@then(parsers.re(r"安裝 Python 套件的指令是「(?P<command>.+)」"))
def _python_packages(run, command):
    assert f"Python 套件：{command}（" in run["out"], run["out"]


# ---- 守門員因為沒裝 uv 擋下時的說明 ----

def _claude_bash() -> str:
    """Claude Code 執行守門員指令用的 bash。Windows 上是 Git Bash（可用 CLAUDE_CODE_GIT_BASH_PATH 指定），不是 WSL。"""
    if sys.platform != "win32":
        return shutil.which("bash")
    if os.environ.get("CLAUDE_CODE_GIT_BASH_PATH"):
        return os.environ["CLAUDE_CODE_GIT_BASH_PATH"]
    git = Path(shutil.which("git")).resolve()           # …\Git\cmd\git.exe 或 …\Git\bin\git.exe
    return str(next(p for p in (git.parent.parent / "bin" / "bash.exe", git.parent / "bash.exe") if p.is_file()))


@given("這台電腦沒有裝 uv")
def _no_uv(run):
    """PATH 只留一個空資料夾：找不到 uv，也找不到其他任何程式。"""
    run["env"] = {"PATH": str(run["bin"]), "CLAUDE_PROJECT_DIR": str(ROOT)}


@when(parsers.re(r"照「(?P<settings>.+)」的設定，AI 要寫入「(?P<path>.+)」"))
def _hook_command(run, settings, path):
    """照設定檔裡的守門員指令，用 Claude Code 的方式（bash）執行一次。"""
    config = json.loads((ROOT / settings).read_text(encoding="utf-8"))
    command = config["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    event = json.dumps({"tool_name": "Write", "tool_input": {"file_path": path, "content": "x"}})
    done = subprocess.run([_claude_bash(), "-c", command], input=event.encode("utf-8"), capture_output=True,
                          env=run["env"])
    run["code"], run["err"] = done.returncode, done.stderr.decode("utf-8")


@then("動作被擋下")
def _blocked(run):
    assert run["code"] == 2, run


@then(parsers.re(r"說明寫「(?P<text>.+)」"))
def _explains(run, text):
    assert text in run["err"], run["err"]
