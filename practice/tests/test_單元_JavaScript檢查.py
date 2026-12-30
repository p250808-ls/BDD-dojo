"""選配的 JavaScript 檢查：規格沒寫到的細節（單元測試，由 AI 維護）。不執行真的工具。"""
import importlib.util
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

TOOLS = Path(__file__).parent.parent / "tools"


def _load(name: str):
    if str(TOOLS) not in sys.path:     # 報表會載入同資料夾的 clean_error.py、security.py
        sys.path.insert(0, str(TOOLS))
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


report, security = _load("report"), _load("security")


@pytest.mark.parametrize("page", [
    '<script src="/app.js"></script>',
    '<script type="module" src="/app.js"></script>',
    '<script type="application/json">{"a": 1}</script>',
    '<script type="text/template"><b>範本</b></script>',
    '<a href="/orders?name=onclick">訂單</a>',
    "<!-- <script>alert(1)</script> -->",
    "<p>javascript: 是一種語言</p>",
])
def test_不會執行程式的寫法_不擋(page):
    assert security.Page(page).found == []


@pytest.mark.parametrize("page", [
    "<script>alert(1)</script>",
    '<script type="module">alert(1)</script>',
    '<SCRIPT TYPE="Text/JavaScript">alert(1)</SCRIPT>',
    '<body onload="go()">',
    '<img src="x" onerror=go() />',
    '<a href="javascript:go()">付款</a>',
    '<a href=" Java\tScript:go()">付款</a>',
    '<form action="javascript:go()">',
])
def test_直接寫在網頁檔裡的程式_都找得到(page):
    assert [line for line, _ in security.Page("<h1>示範</h1>\n" + page).found] == [2]


@pytest.mark.parametrize("content", ["", "不是 JSON", "null", "{}", "3", '[{"messages": []}]', '[{"filePath": "a.js"}]',
                                     '[{"filePath": "a.js", "messages": [3]}]'])
def test_ESLint_的結果看不懂_不可以當成沒問題(tmp_path, content):
    (tmp_path / "e.json").write_text(content, encoding="utf-8")
    assert security.eslint_results(str(tmp_path / "e.json")) is None


def test_ESLint_一個檔案都沒檢查到_算沒跑完(tmp_path):
    (tmp_path / "e.json").write_text("[]", encoding="utf-8")
    rows, _, status = report.javascript_checks(str(tmp_path / "e.json"), None, None)
    assert status == "failed" and "沒有跑完" in rows[0]


@pytest.mark.parametrize("status", ["NoCoverage", "Ignored", "CompileError", "RuntimeError", "Pending"])
def test_不是抓到也不是跑太久_一律算沒抓到(tmp_path, status):
    mutants = [{"status": s, "location": {"start": {"line": 2}}} for s in ("Killed", status)]
    (tmp_path / "m.json").write_text(json.dumps({"files": {"a.js": {"mutants": mutants}}}), encoding="utf-8")
    rows, lines, result = report.javascript_checks(None, None, str(tmp_path / "m.json"))
    assert result == "failed" and "有 1 次沒抓到" in rows[0] and "- `a.js` 第 2 行" in lines


def test_沒有_TypeScript_檔案_就不列型別(tmp_path):
    (tmp_path / "t.json").write_text('{"files": 0, "errors": []}', encoding="utf-8")
    assert report.javascript_checks(None, str(tmp_path / "t.json"), None) == ([], [], "passed")


def _audit(tmp_path, accept="", **entry):
    data = {"vulnerabilities": {"demo": entry}, "metadata": {"dependencies": {"total": 9}}}
    (tmp_path / "n.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "a.toml").write_text(accept, encoding="utf-8")
    return security.npm_audit(str(tmp_path / "n.json"), str(tmp_path / "a.toml"), date(2026, 12, 1))


def _via(affected):
    return [{"url": "https://github.com/advisories/GHSA-1", "title": "示範", "range": affected}]


def test_npm_說不能自動修_但已經有修正版_照樣擋下(tmp_path):
    found = _audit(tmp_path, fixAvailable=False, via=_via(">=1.0 <1.5 || >=2.0 <2.5"))
    assert found["status"] == "failed" and "升級到 2.5 以上" in found["findings"][0]["fix"]


def test_看不出修正版_但_npm_說能修_也擋下(tmp_path):
    assert _audit(tmp_path, fixAvailable=True, via=_via("<=2.0"))["status"] == "failed"


def test_說有漏洞卻找不到是哪一個_算沒跑完(tmp_path):
    assert _audit(tmp_path, fixAvailable=True, via=["別的套件"])["status"] == "incomplete"


@pytest.mark.parametrize("scope, until, status", [
    ("JavaScript 套件", "2026-12-01", "passed"),
    ("專案套件", "2026-12-01", "failed"),
    ("JavaScript 套件", "以後", "failed"),
])
def test_暫時接受只認_JavaScript_套件的範圍_日期寫錯不算(tmp_path, scope, until, status):
    accept = f'[[accept]]\nscope = "{scope}"\npackage = "demo"\nids = ["GHSA-1"]\nuntil = "{until}"\n'
    assert _audit(tmp_path, accept, fixAvailable=True, via=_via("<2.0"))["status"] == status


def _repo(tmp_path, monkeypatch, **files):
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q"], check=True)
    for name, text in files.items():
        (tmp_path / name.replace("_", ".")).write_text(text, encoding="utf-8")
    (tmp_path / "e.json").write_text("[]", encoding="utf-8")


def test_還沒加入_git_的網頁檔也會檢查(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch, a_html="<script>alert(1)</script>")
    assert security.web_code(str(tmp_path / "e.json"))["status"] == "failed"


def test_網頁檔也可以同意不檢查_刪掉的檔案不用管(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch, a_html="<script>alert(1)</script>")
    known = subprocess.run(["git", "hash-object", "a.html"], capture_output=True, text=True, check=True).stdout.strip()
    (tmp_path / "a.toml").write_text(f'[[third_party]]\nfile = "a.html"\nhash = "{known}"\n'
                                     '[[third_party]]\nfile = "gone.js"\nhash = "0"\n', encoding="utf-8")
    found = security.web_code(str(tmp_path / "e.json"), str(tmp_path / "a.toml"))
    assert found["status"] == "passed" and [n["where"] for n in found["notes"]] == ["`a.html`"]


def test_同意的清單讀不到_算沒檢查到(tmp_path, monkeypatch):
    _repo(tmp_path, monkeypatch)
    assert security.web_code(str(tmp_path / "e.json"), str(tmp_path / "沒有.toml"))["status"] == "incomplete"


def test_網頁檔讀不出來_算沒檢查到(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q"], check=True)
    (tmp_path / "a.html").write_bytes("<h1>中文</h1>".encode("big5"))
    subprocess.run(["git", "add", "a.html"], check=True)
    (tmp_path / "e.json").write_text("[]", encoding="utf-8")
    found = security.web_code(str(tmp_path / "e.json"))
    assert found["status"] == "incomplete" and "a.html" in found["summary"]
