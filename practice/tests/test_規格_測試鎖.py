"""把 specs/測試鎖.feature 接到 .claude/hooks/test_lock.py 上（步驟定義）。

這個檔案由 AI 維護。每個場景在暫存資料夾做一個假專案（有 tests/ 和個人設定），
用 Claude Code 的方式（從標準輸入送一個事件）呼叫測試鎖，看它擋下、放行或提醒了什麼。
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../specs/測試鎖.feature")


def _repo_root() -> Path:
    """往上找到放 .claude/hooks/test_lock.py 的資料夾（變異測試會把 tests/ 複製到別的地方跑）。"""
    for folder in Path(__file__).resolve().parents:
        if (folder / ".claude" / "hooks" / "test_lock.py").is_file():
            return folder
    raise FileNotFoundError("找不到 .claude/hooks/test_lock.py")


HOOK = _repo_root() / ".claude" / "hooks" / "test_lock.py"


@pytest.fixture
def lock(tmp_path):
    project = tmp_path / "專案"
    (project / "tests").mkdir(parents=True)
    for name in ("test_offline.py", "test_規格_示範.py"):
        (project / "tests" / name).write_text("def test_x():\n    assert True\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    return {"project": project, "env": {**os.environ, "CLAUDE_PROJECT_DIR": str(project)}}


def _send(lock, event: dict):
    """照 Claude Code 的方式呼叫測試鎖：事件從標準輸入送進去，結果從標準輸出拿回來。"""
    event = {"cwd": str(lock["project"]), "session_id": "示範", **event}
    done = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event).encode("utf-8"),
                          capture_output=True, env=lock["env"], cwd=lock["project"])
    lock["code"], lock["out"] = done.returncode, done.stdout.decode("utf-8")


def _prompt(lock, text: str):
    _send(lock, {"hook_event_name": "UserPromptSubmit", "prompt": text})


def _reply(lock) -> dict:
    return json.loads(lock["out"]) if lock["out"].strip() else {}


def _message(lock) -> str:
    """給使用者看的提醒（沒有輸出就是空的）。"""
    return _reply(lock).get("systemMessage", "")


# ---- 前提 ----

@given("專案的 tests/ 已經鎖住")
def _locked(lock):
    """第一次執行時測試鎖會記下 tests/ 目前的樣子，之後拿來比對。"""
    _send(lock, {"hook_event_name": "Stop"})


@given(parsers.re(r"專案的「(?P<folder>.+)」已經鎖住"))
def _deeper(lock, folder):
    (lock["project"] / folder).mkdir(parents=True)
    (lock["project"] / folder / "test_規格_示範.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    _locked(lock)


@given(parsers.re(r"這一輪使用者打了「(?P<text>[^「」]+)」"))
def _unlocked(lock, text):
    _prompt(lock, text + " 請補步驟")


@given(parsers.re(r"這一輪使用者沒有打「(?P<text>[^「」]+)」"))
def _not_unlocked(lock, text):
    _prompt(lock, "繼續")
    assert text not in "繼續"


@given(parsers.re(r"個人設定的「一律允許」有「(?P<rule>.+)」"))
def _always_allow(lock, rule):
    settings = lock["project"] / ".claude" / "settings.local.json"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps({"permissions": {"allow": [rule]}}, ensure_ascii=False), encoding="utf-8")


# ---- 動作 ----

@when(parsers.re(r"AI 要寫入「(?P<path>.+)」"))
def _write(lock, path):
    _send(lock, {"hook_event_name": "PreToolUse", "tool_name": "Write",
                 "tool_input": {"file_path": path, "content": "x"}})


@when(parsers.re(r"AI 要執行指令「(?P<cmd>.+)」"))
def _bash(lock, cmd):
    _send(lock, {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd}})


@when(parsers.re(r"使用者送出訊息「(?P<text>.+)」"))
def _user_says(lock, text):
    _prompt(lock, text)


@when(parsers.re(r"AI (用腳本)?改了「(?P<name>[^「」]+)」(，事前檢查沒有擋下)?"))
def _changed(lock, name):
    """直接改檔案，不經過測試鎖的事前檢查（就像腳本裡藏著路徑）。"""
    path = lock["project"] / name
    path.write_text(path.read_text(encoding="utf-8") + "# 被改過\n", encoding="utf-8")


@when(parsers.re(r"AI 用腳本新增了「(?P<name>[^「」]+)」"))
def _added(lock, name):
    (lock["project"] / name).write_text("def test_新的():\n    assert True\n", encoding="utf-8")


@when(parsers.re(r"AI 把「(?P<name>[^「」]+)」改回原本的內容"))
def _restored(lock, name):
    (lock["project"] / name).write_text("def test_x():\n    assert True\n", encoding="utf-8")


@when("測試鎖的紀錄整個不見了")
def _records_gone(lock):
    shutil.rmtree(lock["project"] / ".claude" / "test-lock")


@when(parsers.re(r"AI 用腳本刪掉了「(?P<name>[^「」]+)」"))
def _removed(lock, name):
    (lock["project"] / name).unlink()


@when("這一輪結束")
def _turn_ends(lock):
    _send(lock, {"hook_event_name": "Stop"})


# ---- 結果 ----

@then("測試鎖擋下")
def _denied(lock):
    decision = _reply(lock).get("hookSpecificOutput", {}).get("permissionDecision")
    assert decision == "deny", lock["out"]


@then("測試鎖要求確認")
def _asks(lock):
    decision = _reply(lock).get("hookSpecificOutput", {}).get("permissionDecision")
    assert decision == "ask", lock["out"]


@then("測試鎖放行")
def _allowed(lock):
    assert lock["code"] == 0 and lock["out"].strip() == "", lock["out"]


@then(parsers.re(r"擋下的說明寫出「(?P<text>.+)」"))
def _deny_reason(lock, text):
    reason = _reply(lock).get("hookSpecificOutput", {}).get("permissionDecisionReason", "")
    assert text in reason, reason


@then(parsers.re(r"提醒寫出「(?P<text>.+)」"))
def _says(lock, text):
    assert text in _message(lock), lock["out"]


@then(parsers.re(r"提醒沒有寫「(?P<text>.+)」"))
def _not_says(lock, text):
    assert text not in _message(lock), lock["out"]


@then("沒有任何提醒")
def _silent(lock):
    assert lock["out"].strip() == "", lock["out"]
