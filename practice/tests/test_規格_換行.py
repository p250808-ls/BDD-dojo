"""把 specs/換行.feature 接到 tools/eol_check.py 上（步驟定義）。

這個檔案由 AI 維護。「專案裡……」的場景在暫存資料夾做一個假的 git 專案，再照本機和 CI 的用法執行換行檢查；
不改 repo 裡的任何東西。git 一律不看這台電腦個人的設定，別台電腦跑結果才會一樣。
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../specs/換行.feature")


def _repo_root() -> Path:
    """往上找到 repo 的根目錄（變異測試會把 tests/ 複製到別的地方跑）。"""
    for folder in Path(__file__).resolve().parents:
        if (folder / "CLAUDE.md").is_file() and (folder / "starter").is_dir():
            return folder
    raise FileNotFoundError("找不到 repo 的根目錄")


ROOT = _repo_root()
CHECK = ROOT / "practice" / "tools" / "eol_check.py"


@pytest.fixture
def run(tmp_path):
    """git 不讀這台電腦的全域、系統設定（例如個人的換行設定、autocrlf），只看專案自己的。"""
    empty = tmp_path / "empty-config"
    empty.write_text("", encoding="utf-8")
    env = {**os.environ, "GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_SYSTEM": str(empty),
           "XDG_CONFIG_HOME": str(tmp_path / "xdg"), "HOME": str(tmp_path / "home")}
    return {"env": env, "project": tmp_path / "project"}


def _new_project(run, with_attributes: bool):
    project = run["project"]
    if (project / ".git").is_dir():
        return project
    project.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=project, env=run["env"], check=True)
    if with_attributes:      # 跟這個 repo 用的一樣
        (project / ".gitattributes").write_bytes((ROOT / ".gitattributes").read_bytes())
    return project


@then(parsers.re(r"「(?P<folder>.+)」有 \.gitattributes，而且預設換行是 LF"))
def _has_lf_default(run, folder, tmp_path):
    """只拿那個資料夾自己的 .gitattributes，放進空的 git 專案問 git：新的文字檔會用什麼換行。"""
    own = ROOT / folder / ".gitattributes"
    assert own.is_file(), f"{folder} 沒有 .gitattributes"
    probe = tmp_path / "probe"
    probe.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=probe, env=run["env"], check=True)
    (probe / ".gitattributes").write_bytes(own.read_bytes())
    done = subprocess.run(["git", "check-attr", "eol", "--", "新檔案.txt"], cwd=probe, env=run["env"],
                          capture_output=True, encoding="utf-8")
    assert done.stdout.strip().endswith(": eol: lf"), f"{folder}/.gitattributes 的預設換行不是 LF：{done.stdout}"


@given("專案裡沒有 .gitattributes")
def _no_attributes(run):
    _new_project(run, with_attributes=False)


@given(parsers.re(r"專案裡的「(?P<path>.+)」用 CRLF 換行"))
def _crlf_file(run, path):
    target = _new_project(run, with_attributes=True) / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes("第一行\r\n第二行\r\n".encode())


@when("執行換行檢查")
def _check(run):
    done = subprocess.run([sys.executable, str(CHECK)], cwd=run["project"], env=run["env"], capture_output=True)
    run["code"], run["out"] = done.returncode, done.stdout.decode("utf-8")


@then(parsers.re(r"檢查沒通過，原因寫「(?P<reason>.+)」"))
def _fails(run, reason):
    assert run["code"] == 1, run
    assert reason in run["out"], run["out"]


@then("檢查通過")
def _passes(run):
    assert run["code"] == 0, run["out"]
