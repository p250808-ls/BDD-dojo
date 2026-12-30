"""把 specs/JavaScript檢查.feature 接到 tools/report.py、tools/security.py 和起手包上（步驟定義）。

這個檔案由 AI 維護。不執行真的 ESLint、TypeScript、StrykerJS、npm，也不連網路：在暫存的 git 資料夾做出
各工具的假結果檔，再照 CI 的用法執行報表和整理程式。真的工具由 starter/optional/javascript/try_kit.py 試跑。
"""
import importlib.util
import json
import re
import subprocess
import sys
import tomllib
from datetime import date
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../specs/JavaScript檢查.feature")


def _repo_root() -> Path:
    for folder in Path(__file__).resolve().parents:
        if (folder / "CLAUDE.md").is_file() and (folder / "starter").is_dir():
            return folder
    raise FileNotFoundError("找不到 repo 的根目錄")


def _load(name: str, path: Path):
    if str(path.parent) not in sys.path:     # 守門員會載入同資料夾的 shared.py，報表會載入 security.py
        sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ROOT = _repo_root()
TOOLS = Path(__file__).parent.parent / "tools"
report = _load("report", TOOLS / "report.py")
security = _load("security", TOOLS / "security.py")
STARTER = ROOT / "starter/project"
BROKEN = "這不是結果"


def _git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=", *args], cwd=repo,
                   check=True, capture_output=True)


def _add(run, path, text="x\n"):
    target = run["repo"] / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    _git(run["repo"], "add", "-f", path)


def _linted(run, path, *messages):
    """ESLint 對一個檔案的結果：檔名是完整路徑，跟真的一樣。"""
    return {"filePath": str(run["repo"] / path),
            "messages": [{"ruleId": rule, "line": line, "message": "示範", "severity": 2} for rule, line in messages]}


def _mutants(**counts):
    """StrykerJS 的結果，例如 Killed=9、Timeout=1。沒抓到的那一次在第 4 行。"""
    return {"files": {"web/rules/discount.ts": {"mutants": [
        {"status": status, "mutatorName": "示範", "location": {"start": {"line": 4, "column": 1}}}
        for status, count in counts.items() for _ in range(count)]}}}


@pytest.fixture
def run(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    monkeypatch.chdir(repo)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)     # 在 GitHub 上跑測試時，不要寫進真的摘要頁
    return {"repo": repo, "scenarios": 0, "js": None, "tools": None, "accept": "", "today": date(2026, 12, 1)}


# ---- 中文報表 ----
@given(parsers.re(r"跑了 (?P<n>\d+) 個場景，全部通過"))
def _passed(run, n):
    run["scenarios"] = int(n)


@given("專案裝了 JavaScript 檢查，每一項都通過")
def _installed(run):
    _add(run, "web/rules/discount.ts")
    run["js"] = {"寫法": [_linted(run, "web/rules/discount.ts")], "型別": {"files": 1, "errors": []},
                 "變異測試": _mutants(Killed=10)}


@given("專案裡沒有 JavaScript 或 TypeScript 檔案")
def _no_scripts(run):
    _add(run, "app/main.py")


@given(parsers.re(r"專案裡有「(?P<path>.+)」，但沒有裝 JavaScript 檢查"))
def _not_installed(run, path):
    _add(run, path)


@given(parsers.re(r"JavaScript 的「(?P<item>寫法|型別)」沒通過"))
def _failed(run, item):
    run["js"][item] = {
        "寫法": [_linted(run, "web/rules/discount.ts", ("no-debugger", 3))],
        "型別": {"files": 1, "errors": [{"file": "web/rules/discount.ts", "line": 3, "text": "TS2345: 示範"}]}}[item]


@given(parsers.re(r"JavaScript 的「(?P<item>.+)」中途出錯，(?P<how>沒有產生結果|結果看不懂)"))
def _crashed(run, item, how):
    run["js"][item] = None if how == "沒有產生結果" else BROKEN


@given(parsers.re(r"JavaScript 變異測試改壞 (?P<total>\d+) 次，「(?P<path>.+)」第 (?P<line>\d+) 行那一次沒抓到"))
def _survived(run, total, path, line):
    result = _mutants(Killed=int(total) - 1, Survived=1)
    result["files"] = {path: result["files"]["web/rules/discount.ts"]}
    result["files"][path]["mutants"][-1]["location"]["start"]["line"] = int(line)
    run["js"]["變異測試"] = result


@given(parsers.re(r"JavaScript 變異測試改壞 \d+ 次，抓到 (?P<killed>\d+) 次，跑太久 (?P<slow>\d+) 次"))
def _slow(run, killed, slow):
    run["js"]["變異測試"] = _mutants(Killed=int(killed), Timeout=int(slow))


@when("產生中文報表")
def _report(run, tmp_path, capsys):
    results = [{"name": "示範功能", "uri": "specs/示範.feature", "elements": [
        {"id": f"test_{i}", "name": f"場景{i}", "steps": [{"keyword": "當", "name": "做一件事",
                                                         "result": {"status": "passed"}}]}
        for i in range(run["scenarios"])]}]
    (tmp_path / "report.json").write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
    args = [str(tmp_path / "report.json")]
    options = {"寫法": "--js-eslint", "型別": "--js-types", "變異測試": "--js-mutation"}
    for item, data in (run["js"] or {}).items():
        path = tmp_path / f"{options[item]}.json"
        if data is not None:
            path.write_text(data if data == BROKEN else json.dumps(data, ensure_ascii=False), encoding="utf-8")
        args += [options[item], str(path)]
    run["code"] = report.main(args)
    run["text"] = capsys.readouterr().out


@then(parsers.re(r"結論是「(?P<verdict>.+)」"))
def _verdict(run, verdict):
    first = next(line for line in run["text"].splitlines() if line.startswith(("✅", "❌")))
    assert verdict in first, run["text"]
    assert (run["code"] == 0) == (verdict == "可以合併"), run["code"]


@then(parsers.re(r"報表寫「(?P<text>.+)」"))
def _says(run, text):
    assert text in run["text"].replace("**", ""), run["text"]


@then(parsers.re(r"報表沒有寫「(?P<text>.+)」"))
def _not_says(run, text):
    assert text not in run["text"], run["text"]


@then(parsers.re(r"報表「(?P<name>.+)」這一項標示「(?P<mark>.+)」"))
def _marked(run, name, mark):
    assert f"| {mark} {name} |" in run["text"], run["text"]


# ---- 資安檢查 ----
@given(parsers.re(r"今天是 (?P<day>\d{4}-\d\d-\d\d)"))
def _today(run, day):
    run["today"] = date.fromisoformat(day)


@given("每個資安工具都跑完，沒有發現問題")
def _all_clean(run):
    _add(run, "web/app.js")
    run["tools"] = {"ESLint": [_linted(run, "web/app.js")],
                    "npm audit": {"vulnerabilities": {}, "metadata": {"dependencies": {"total": 200}}}}


@given(parsers.re(r"JavaScript 套件「(?P<name>.+)」有漏洞「(?P<vuln>.+)」，(修正版是 (?P<fixed>.+)|還沒有修正版)"))
def _vulnerable(run, name, vuln, fixed):
    run["tools"]["npm audit"]["vulnerabilities"] = {name: {
        "fixAvailable": bool(fixed),
        "via": [{"url": f"https://github.com/advisories/{vuln}", "title": "示範",
                 "range": f">=1.0 <{fixed}" if fixed else "*"}]}}


@given(parsers.re(r"使用者暫時接受套件「(?P<name>.+)」的漏洞「(?P<vuln>.+)」，到 (?P<until>\d{4}-\d\d-\d\d)"))
def _accepted(run, name, vuln, until):
    run["accept"] = f'[[accept]]\nscope = "JavaScript 套件"\npackage = "{name}"\nids = ["{vuln}"]\nuntil = "{until}"\n'


@given(parsers.re(r"查 JavaScript 套件漏洞時，(?P<how>連不上網路|沒有產生結果|一個套件都沒有檢查到)"))
def _audit_broken(run, how):
    run["tools"]["npm audit"] = {
        "連不上網路": {"error": {"code": "ENOTFOUND", "summary": "示範"}},
        "沒有產生結果": None,
        "一個套件都沒有檢查到": {"vulnerabilities": {}, "metadata": {"dependencies": {"total": 0}}}}[how]


@given(parsers.re(r"「(?P<path>.+)」第 (?P<line>\d+) 行(?P<what>把使用者輸入的字直接當成網頁內容|把文字當成程式執行)"))
def _unsafe_script(run, path, line, what):
    rule = {"把使用者輸入的字直接當成網頁內容": "no-unsanitized/property", "把文字當成程式執行": "no-eval"}[what]
    _add(run, path)
    run["tools"]["ESLint"].append(_linted(run, path, (rule, int(line))))


@given(parsers.re(r"「(?P<path>.+)」第 (?P<line>\d+) 行(?P<what>直接寫了一段程式|在按鈕上直接寫了程式)"))
def _unsafe_page(run, path, line, what):
    code = {"直接寫了一段程式": "<script>alert(1)</script>",
            "在按鈕上直接寫了程式": '<button onclick="pay()">付款</button>'}[what]
    _add(run, path, "<!-- 示範 -->\n" * (int(line) - 1) + code + "\n")


@given(parsers.re(r"危險寫法檢查漏掉了「(?P<path>.+)」"))
def _missed(run, path):
    _add(run, path)


@given(parsers.re(r"專案放了別人寫好的「(?P<path>.+)」，(?P<how>你還沒有決定|你同意不檢查|你同意後內容被改過)"))
def _third_party(run, path, how):
    _add(run, path)
    if how == "你還沒有決定":
        run["tools"]["ESLint"].append(_linted(run, path, ("no-eval", 1)))
        return
    known = subprocess.run(["git", "hash-object", path], capture_output=True, text=True, check=True).stdout.strip()
    run["accept"] = f'[[third_party]]\nfile = "{path}"\nhash = "{known}"\nreason = "示範"\n'
    if how == "你同意後內容被改過":
        _add(run, path, "changed\n")


@given(parsers.re(r"「(?P<tool>.+)」中途出錯，沒有產生結果"))
def _tool_broken(run, tool):
    run["tools"][tool] = None


@when("整理資安檢查的結果")
def _summarise(run, tmp_path, capsys):
    paths = {}
    for tool, data in run["tools"].items():
        paths[tool] = tmp_path / f"{tool}.json"
        if data is not None:
            paths[tool].write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    accept = tmp_path / "security-accept.toml"
    accept.write_text(run["accept"], encoding="utf-8")
    run["code"] = security.main(["--out", str(tmp_path / "security.json"), "--accept", str(accept), "--web",
                                 "--eslint", str(paths["ESLint"]), "--npm-audit", str(paths["npm audit"])],
                                today=run["today"])
    run["text"] = capsys.readouterr().out


@then(parsers.re(r"資安檢查的結論是「(?P<verdict>.+)」"))
def _security_verdict(run, verdict):
    assert ("通過" if run["code"] == 0 else "沒通過") == verdict, run["text"]


@then(parsers.re(r"資安檢查的結果寫「(?P<text>.+)」"))
def _security_says(run, text):
    assert text in run["text"].replace("**", ""), run["text"]


# ---- 起手包 ----
@then(parsers.re(r"選配的 CI 有跑「(?P<items>.+)」，並把結果都交給報表"))
def _ci(items):
    """每一項：CI 有執行、結果交給報表或資安整理程式。有 tools/js_checks.py 時才跑；出錯也要往下產生報表。"""
    text = (STARTER / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    steps = re.split(r"\n(?=\s+- (?:name|uses):)", text)[1:]
    installed = "hashFiles('tools/js_checks.py') != ''"
    wired = {"寫法": ("eslint", "--js-eslint js-results/eslint.json"),
             "型別": ("types", "--js-types js-results/types.json"),
             "變異測試": ("mutation", "--js-mutation js-results/mutation.json"),
             "套件漏洞": ("audit", "--npm-audit js-results/npm-audit.json"),
             "危險寫法": ("eslint", "--eslint js-results/eslint.json")}
    found = []
    for item, (name, option) in wired.items():
        users = [i for i, s in enumerate(steps) if re.search(rf"{re.escape(installed)}[^}}]*{re.escape(option)}", s)]
        for i in users:
            job = text[:text.index(steps[i])].rfind("\n    runs-on:")       # 同一個工作裡、在它之前就要跑過
            runs = [s for s in steps[:i] if text.index(s) > job
                    and re.search(rf"python tools/js_checks\.py [a-z ]*\b{name}\b", s)]
            if runs and all(installed in s and re.search(r"continue-on-error:\s*true", s) for s in runs):
                found.append(item)
    assert "、".join(i for i in wired if i in found) == items


@then(parsers.re(r"JavaScript 檢查只用「(?P<path>.+)」的設定"))
def _only_config(path, tmp_path, monkeypatch):
    """看它實際交給 ESLint 的指令：有指定設定檔，而且不理會寫在程式裡的「關掉檢查」註解。"""
    js_checks = _load("js_checks", ROOT / "starter/optional/javascript/files/tools/js_checks.py")
    monkeypatch.chdir(tmp_path)
    _git(tmp_path, "init", "-q")
    sent = []

    def node(*args):
        sent.extend(args)
        return subprocess.CompletedProcess(args, 0, "[]", "")

    monkeypatch.setattr(js_checks, "node", node)
    js_checks.eslint()
    assert sent[sent.index("--config") + 1] == path and "--no-inline-config" in sent


@then(parsers.re(r"選配的暫時接受清單裡，JavaScript 套件有 (?P<n>\d+) 個"))
def _accept_empty(n):
    listed = tomllib.loads((STARTER / "security-accept.toml").read_text(encoding="utf-8")).get("accept", [])
    assert str(sum(len(e["ids"]) for e in listed if e["scope"] == "JavaScript 套件")) == n


@then(parsers.re(r"守門員和中文報表把「(?P<path>.+)」當成「(?P<what>.+)」"))
def _gate(path, what):
    guard = _load("guard", ROOT / ".claude/hooks/guard.py")
    kinds = {"自動關卡" if guard.is_protected(path) and not guard.SPEC.search(path) else "一般檔案",
             {"關卡": "自動關卡"}.get(report.kind(path), "一般檔案")}
    assert kinds == {what}
