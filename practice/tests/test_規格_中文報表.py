"""把 specs/中文報表.feature 接到 tools/report.py 上（步驟定義）。

這個檔案由 AI 維護。測試時在暫存資料夾做出假的測試結果檔，再照 CI 的用法執行報表程式；
引號「」裡的字會原封不動傳進來，所以預期結果寫在規格裡，不是寫在這裡。
"""
import importlib.util
import json
from pathlib import Path
from xml.sax.saxutils import quoteattr

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../specs/中文報表.feature")

_spec = importlib.util.spec_from_file_location("report", Path(__file__).parent.parent / "tools" / "report.py")
report = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(report)


@pytest.fixture
def run():
    return {"passed": [], "skipped": [], "unit_failed": [], "collect_errors": [], "mutation": None,
            "mutation_missing": False, "fail_under": None, "covered": None, "changed": []}


@given(parsers.re(r"跑了 (?P<n>\d+) 個場景，全部通過"))
def _passed(run, n):
    run["passed"] = [f"場景{i + 1}" for i in range(int(n))]


@given("一個場景都沒有跑到")
def _nothing(run):
    run["passed"] = []


@given(parsers.re(r"「(?P<name>.+)」這個場景被跳過"))
def _skipped(run, name):
    run["skipped"].append(name)


@given(parsers.re(r"專案設定的覆蓋率門檻是 (?P<n>[\d.]+)%"))
def _fail_under(run, n):
    run["fail_under"] = n


@given(parsers.re(r"這次實際量到的覆蓋率是 (?P<n>[\d.]+)%"))
def _covered(run, n):
    run["covered"] = float(n)


@given(parsers.re(r"這次修改動到了「(?P<path>[^」]+)」"))
def _changed(run, path):
    run["changed"].append(path)


@given(parsers.re(r"這次修改動到了「(?P<a>[^」]+)」和「(?P<b>[^」]+)」"))
def _changed_two(run, a, b):
    run["changed"] += [a, b]


@given("變異測試的統計檔是空的")
def _mutation_empty(run):
    run["mutation"] = {}


@given(parsers.re(r"單元測試「(?P<name>.+)」沒通過"))
def _unit_failed(run, name):
    run["unit_failed"].append(name)


@given(parsers.re(r"測試檔「(?P<path>.+)」載入失敗"))
def _collect_error(run, path):
    run["collect_errors"].append(path)


@given(parsers.re(r"變異測試把程式改壞 (?P<total>\d+) 次，抓到 (?P<killed>\d+) 次"))
def _mutation(run, total, killed):
    total, killed = int(total), int(killed)
    run["mutation"] = {"killed": killed, "survived": total - killed, "no_tests": 0, "total": total}


@given(parsers.re(r"變異測試要把程式改壞 (?P<total>\d+) 次，但只檢查了 (?P<done>\d+) 次就停了"))
def _mutation_stopped(run, total, done):
    """mutmut 中途出錯時，統計檔還是會產生，只是大部分的改壞都沒有結果。"""
    run["mutation"] = {"killed": int(done), "survived": 0, "no_tests": 0, "total": int(total)}


@given("變異測試中途出錯，沒有產生統計")
def _mutation_missing(run):
    run["mutation_missing"] = True


@when("產生中文報表")
def _make_report(run, tmp_path, capsys):
    """照 CI 的用法：cucumber 結果＋junit 結果＋變異統計的路徑（檔案不一定存在）。"""
    cucumber = [{
        "name": "示範功能", "uri": "specs/示範.feature",
        "elements": [{"id": f"test_{n}", "name": n,
                      "steps": [{"keyword": "當", "name": "做一件事", "result": {"status": "passed"}}]}
                     for n in run["passed"]],
    }]
    cases = [f"<testcase classname={quoteattr('tests.示範')} name={quoteattr('test_' + n)} />" for n in run["passed"]]
    cases += [f"<testcase classname={quoteattr('tests.示範')} name={quoteattr('test_' + n)}>"
              f"<skipped message={quoteattr('跳過')} /></testcase>" for n in run["skipped"]]
    cases += [f"<testcase classname={quoteattr('tests.test_單元')} name={quoteattr('test_' + n)}>"
              f"<failure message={quoteattr('assert 1 == 2')}>E   assert 1 == 2</failure></testcase>"
              for n in run["unit_failed"]]
    # pytest 載入測試檔失敗時，junit 裡是一個 classname 空白、name 是模組名稱（tests.test_x）的 error
    cases += [f"<testcase classname={quoteattr('')} name={quoteattr(p.removesuffix('.py').replace('/', '.'))}>"
              f"<error message={quoteattr('collection failure')}>SyntaxError: invalid syntax</error></testcase>"
              for p in run["collect_errors"]]
    (tmp_path / "report.json").write_text(json.dumps(cucumber, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "report.xml").write_text(f"<testsuites><testsuite>{''.join(cases)}</testsuite></testsuites>",
                                         encoding="utf-8")
    stats = tmp_path / "mutmut-cicd-stats.json"
    if run["mutation"] is not None and not run["mutation_missing"]:
        stats.write_text(json.dumps(run["mutation"]), encoding="utf-8")
    args = [str(tmp_path / "report.json"), "--junit", str(tmp_path / "report.xml"), "--mutation", str(stats)]
    if run["covered"] is None:
        args += ["--coverage", "100"]
    else:   # 照 CI 的用法：pytest 產生的 coverage.json，門檻寫在 pyproject.toml
        (tmp_path / "coverage.json").write_text(json.dumps({"totals": {"percent_covered": run["covered"]}}),
                                                encoding="utf-8")
        (tmp_path / "pyproject.toml").write_text(f"[tool.coverage.report]\nfail_under = {run['fail_under']}\n",
                                                 encoding="utf-8")
        args += ["--coverage-json", str(tmp_path / "coverage.json"), "--pyproject", str(tmp_path / "pyproject.toml")]
    if run["changed"]:     # 照 CI 的用法：這次改到的所有檔案都交給報表，由報表判斷哪些是規格、哪些是關卡
        args += ["--changed", *run["changed"]]
    run["code"] = report.main(args)
    run["text"] = capsys.readouterr().out


@then(parsers.re(r"報表寫「(?P<text>.+)」"))
def _report_says(run, text):
    assert text in run["text"], run["text"]


@then(parsers.re(r"結論是「(?P<verdict>.+)」"))
def _verdict(run, verdict):
    """看報表最上面的結論；可以合併時結束碼是 0，不能合併時不是 0（CI 才會擋下）。"""
    first = next(line for line in run["text"].splitlines() if line.startswith(("✅", "❌")))
    assert verdict in first, run["text"]
    assert (run["code"] == 0) == (verdict == "可以合併"), run["code"]


@then(parsers.re(r"報表沒有寫「(?P<text>.+)」"))
def _report_not(run, text):
    assert text not in run["text"], run["text"]


@then(parsers.re(r"報表在「(?P<title>.+)」底下列出「(?P<item>.+)」"))
def _listed_under(run, title, item):
    lines = run["text"].splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("#") and title in line), None)
    assert start is not None, run["text"]
    section = []
    for line in lines[start + 1:]:
        if line.startswith("#"):
            break
        section.append(line)
    assert any(item in line for line in section), run["text"]

