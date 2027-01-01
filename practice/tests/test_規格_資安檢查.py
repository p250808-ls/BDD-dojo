"""把 specs/資安檢查.feature 接到 tools/security.py 上（步驟定義）。

這個檔案由 AI 維護。不執行真的資安工具、不連網路：在暫存的 git 資料夾做出各工具的假結果檔，
再照 CI 的用法執行整理程式。日期由規格的「假設 今天是……」決定，不看電腦時鐘。
"""
import importlib.util
import json
import subprocess
from datetime import date
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../specs/資安檢查.feature")

_spec = importlib.util.spec_from_file_location("security", Path(__file__).parent.parent / "tools" / "security.py")
security = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(security)


def _git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=", *args], cwd=repo,
                   check=True, capture_output=True)


def _commit(repo, path):
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text("x\n", encoding="utf-8")
    _git(repo, "add", "-f", path)
    _git(repo, "commit", "-q", "-m", f"加上 {path}")


@pytest.fixture
def run(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _commit(repo, "README.md")
    return {"repo": repo, "results": {}, "accept": "", "today": date(2026, 12, 1)}


@given(parsers.re(r"今天是 (?P<day>\d{4}-\d\d-\d\d)"))
def _today(run, day):
    run["today"] = date.fromisoformat(day)


@given("每個資安工具都跑完，沒有發現問題")
def _all_clean(run):
    run["results"] = {
        "gitleaks": [],
        "bandit": {"errors": [], "results": [], "metrics": {"app/a.py": {}, "_totals": {}}},
        "pip-audit": {"dependencies": [{"name": "demo", "version": "1.0", "vulns": []}]},
        "zizmor": [],
    }


@given(parsers.re(r"gitleaks 在「(?P<path>.+)」第 (?P<line>\d+) 行發現金鑰，內容是「(?P<secret>.+)」"))
def _leak(run, path, line, secret):
    run["results"]["gitleaks"] = [{"RuleID": "generic-api-key", "File": path, "StartLine": int(line),
                                   "Commit": "0123456789", "Secret": secret, "Match": f"key = {secret}",
                                   "Line": f"key = {secret}"}]


@given(parsers.re(r"專案提交過「(?P<path>.+)」，(?P<later>現在還在|後來刪掉了)"))
def _committed(run, path, later):
    _commit(run["repo"], path)
    if later == "後來刪掉了":
        _git(run["repo"], "rm", "-q", path)
        _git(run["repo"], "commit", "-q", "-m", f"刪掉 {path}")


@given(parsers.re(r"「(?P<tool>.+)」中途出錯，(?P<how>沒有產生結果|結果檔是空的)"))
def _broken(run, tool, how):
    run["results"][tool] = None if how == "沒有產生結果" else ""


@given(parsers.re(r"bandit 發現一個嚴重度「(?P<severity>.+)」的問題"))
def _bandit(run, severity):
    run["results"]["bandit"]["results"] = [{"filename": "app/a.py", "line_number": 3, "test_id": "B000",
                                            "issue_text": "示範", "issue_severity": severity}]


@given(parsers.re(r"zizmor 發現一個問題「(?P<ident>.+)」"))
def _zizmor(run, ident):
    run["results"]["zizmor"] = [{"ident": ident, "desc": "示範", "determinations": {"severity": "High"},
                                 "locations": []}]


@given(parsers.re(r"套件「(?P<name>.+)」有漏洞「(?P<vuln>[^」]+)」，(修正版是「(?P<fixed>.+)」|還沒有修正版)"))
def _vulnerable(run, name, vuln, fixed):
    run["results"]["pip-audit"]["dependencies"] = [{"name": name, "version": "1.0", "vulns": [
        {"id": vuln, "aliases": [], "fix_versions": [fixed] if fixed else [], "description": "示範"}]}]


@given(parsers.re(r"使用者暫時接受套件「(?P<name>.+)」的漏洞「(?P<vuln>.+)」，到 (?P<until>\d{4}-\d\d-\d\d)"))
def _accepted(run, name, vuln, until):
    run["accept"] = f'[[accept]]\nscope = "專案套件"\npackage = "{name}"\nids = ["{vuln}"]\nuntil = "{until}"\n'


@given(parsers.re(r"專案裡有網頁檔「(?P<path>.+)」"))
def _web_file(run, path):
    _commit(run["repo"], path)


@given("這次只交了「.env 檢查」的結果")
def _only_env(run):
    run["only_env"] = True


@when("整理資安檢查的結果")
def _summarise(run, tmp_path, capsys, monkeypatch):
    paths = {}
    for tool, data in run["results"].items():
        paths[tool] = tmp_path / f"{tool}.json"
        if data is not None:
            paths[tool].write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False),
                                   encoding="utf-8")
    accept = tmp_path / "security-accept.toml"
    accept.write_text(run["accept"], encoding="utf-8")
    monkeypatch.chdir(run["repo"])
    args = [
        "--out", str(tmp_path / "security.json"), "--gitleaks", str(paths["gitleaks"]), "--env",
        "--bandit", str(paths["bandit"]), "--pip-audit", f"專案套件={paths['pip-audit']}", "--accept", str(accept),
        "--zizmor", str(paths["zizmor"]), "--web"]
    if run.get("only_env"):
        args = [*args[:2], "--env"]
    run["code"] = security.main(args, today=run["today"])
    # 印出來的和交給中文報表的檔案都算「結果」：兩邊都不可以有金鑰內容
    run["text"] = capsys.readouterr().out
    run["file"] = (tmp_path / "security.json").read_text(encoding="utf-8")


@then(parsers.re(r"資安檢查的結論是「(?P<verdict>.+)」"))
def _verdict(run, verdict):
    assert ("通過" if run["code"] == 0 else "沒通過") == verdict, run["text"]


@then(parsers.re(r"資安檢查的結果寫「(?P<text>.+)」"))
def _says(run, text):
    assert text in run["text"].replace("**", ""), run["text"]


@then(parsers.re(r"資安檢查的結果沒有寫「(?P<text>.+)」"))
def _not_says(run, text):
    assert text not in run["text"] and text not in run["file"], run["text"]


@then(parsers.re(r"資安檢查「(?P<name>.+)」這一項標示「(?P<mark>.+)」"))
def _marked(run, name, mark):
    assert f"| {mark} {name} |" in run["text"], run["text"]
