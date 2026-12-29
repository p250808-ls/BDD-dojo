"""把 specs/規格變異.feature 接到 tools/spec_mutation.py 上（步驟定義）。

這個檔案由 AI 維護。測試時在暫存資料夾做一個很小的假專案（一份規格＋一個步驟檔），
再對它跑規格變異測試，看結果對不對。
"""
import importlib.util
import json
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../specs/規格變異.feature")

_spec = importlib.util.spec_from_file_location("spec_mutation",
                                               Path(__file__).parent.parent / "tools" / "spec_mutation.py")
spec_mutation = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spec_mutation)

STEPS = '''import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../specs/示範.feature")


@pytest.fixture
def ctx():
    return {{"out": "{out}", "kind": "餐飲", "amount": "120", "decision": "{decision}"}}


@when(parsers.re(r"輸入「(?P<text>.+)」"))
def _input(ctx, text):
    ctx["in"] = text


@then(parsers.re(r"回覆「(?P<text>[^「」]+)」"))
def _reply(ctx, text):
    {check}


@then(parsers.re(r"回覆「(?P<text>[^「」]+)」但沒有「(?P<other>[^「」]+)」"))
def _reply_but_not(ctx, text, other):
    {check}
    assert other not in ctx["out"]


@then(parsers.re(r"不管怎樣都回覆「(?P<text>.+)」"))
def _reply_always(ctx, text):
    {check}


@then(parsers.re(r"「(?P<text>.+)」是回覆，沒有別的"))
def _reply_only(ctx, text):
    {check}


@then(parsers.re(r"代號是「(?P<text>.+)」"))
def _code(ctx, text):
    assert text == "{code}"


@then("回覆的清單是")
def _list(ctx, datatable):
    {list_check}


@then("回覆的「固定說法」都對")
def _fixed(ctx):
    assert ctx["out"]


@given(parsers.re(r'狀態為 "(?P<text>.+)"'))
def _state(ctx, text):
    ctx["state"] = text


@then(parsers.re(r'回覆 "(?P<text>.+)"'))
def _reply_quoted(ctx, text):
    {quoted_check}


@then(parsers.re(r'回覆沒有 "(?P<text>.+)"'))
def _reply_without_quoted(ctx, text):
    assert text not in ctx["out"]


@then(parsers.re(r"回覆不會有「(?P<text>.+)」"))
def _reply_never(ctx, text):
    assert text not in ctx["out"]


@then(parsers.re(r"類別是「(?P<kind>[^「」]+)」"))
def _kind_is(ctx, kind):
    assert kind == ctx["kind"]


@then(parsers.re(r"不只回覆「(?P<text>[^「」]+)」"))
def _reply_includes(ctx, text):
    assert text in ctx["out"]


@then(parsers.re(r"回覆沒有「(?P<text>.+)」"))
def _reply_without(ctx, text):
    assert text not in ctx["out"]


@then(parsers.re(r"回覆不是「(?P<text>.+)」"))
def _reply_not(ctx, text):
    assert text != ctx["out"]


@then("回覆成功")
def _reply_ok(ctx):
    assert ctx["out"]


@then(parsers.re(r"記錄一筆「(?P<kind>.+)」支出 (?P<amount>\\d+) 元"))
def _record(ctx, kind, amount):
    {kind_check}
    {amount_check}


@then("守門員放行")
def _allow(ctx):
    assert ctx["decision"] == "放行"


@then("守門員要求確認")
def _ask(ctx):
    assert ctx["decision"] == "要求確認"


@then(parsers.re(r"結論是「(?P<text>.+)」"))
def _verdict(ctx, text):
    {verdict_check}


@then(parsers.re(r"漏抓率低於 (?P<limit>-?\\d+(\\.\\d+)?)%"))
def _miss_below(limit):
    {below_check}


@then(parsers.re(r"漏抓率不超過 (?P<limit>-?\\d+(\\.\\d+)?)%"))
def _miss_at_most(limit):
    {at_most_check}


@then(parsers.re(r"準確率至少 (?P<limit>-?\\d+(\\.\\d+)?)%"))
def _accuracy_at_least(limit):
    {accuracy_range}
    {at_least_check}


@then(parsers.re(r"準確率 (?P<limit>-?\\d+(\\.\\d+)?)% 以上"))
def _accuracy_or_more(limit):
    {at_least_check}


@then(parsers.re(r"等候人數不超過 (?P<limit>-?\\d+) 人"))
def _waiting(limit):
    if int(limit) < 0:
        raise ValueError("人數不可以是負的")
    {waiting_check}


@then(parsers.re(r"漏抓率未滿 (?P<limit>-?\\d+(\\.\\d+)?)%"))
def _miss_under(limit):
    {below_check}


@then(parsers.re(r"漏抓率最多 (?P<limit>-?\\d+(\\.\\d+)?)%"))
def _miss_at_most_2(limit):
    {at_most_check}


@then(parsers.re(r"費用 (?P<limit>-?\\d+) 元以下"))
def _fee(limit):
    {at_most_check}


@then(parsers.re(r"考試 (?P<limit>-?\\d+) 分以上"))
def _exam(limit):
    {at_least_check}
'''
# 門檻步驟：漏抓率實際是 2%，準確率實際是 98%，等候人數實際是 2 人，費用實際是 2 元，考試實際是 98 分
LIMIT_CHECKS = {"below_check": "assert 2 < float(limit)", "at_most_check": "assert 2 <= float(limit)",
                "at_least_check": "assert 98 >= float(limit)", "waiting_check": "assert 2 <= int(limit)"}
# 步驟只接受 0～100（超出就報錯）
ACCURACY_RANGE = 'if not 0 <= float(limit) <= 100:\n        raise ValueError("準確率要在 0～100 之間")'
CELLS = {"金額": ["120", "60"], "分類": ["餐飲"], "類別": ["餐飲"]}   # 例子表格每一列輪流填（沒列到的欄位填「已記錄」）
AMOUNT_CHECK = 'assert amount == ctx.get("in", "午餐 120").split()[-1]'   # 金額要跟輸入的一樣
DECISIONS = ("要求確認", "放行", "不能合併", "可以合併")


@pytest.fixture
def project(tmp_path):
    return {"dir": tmp_path / "示範專案"}


def _make(project, lines: list[str], checks: bool, rows: int = 0, amount: bool = True, polarity: bool = False,
          limits: bool = True, kind_check: str = 'assert kind == ctx["kind"]', accuracy_range: str = "pass",
          columns: list[str] | None = None):
    """做出假專案：規格只有一個場景（有例子表格時是場景大綱），步驟檔照「有沒有檢查」產生。
    amount：記錄支出的步驟有沒有比對金額；polarity：結論的步驟只看有沒有「不能」（不比對整句）。
    columns：例子表格有哪幾欄；沒給就把句子裡每個 <…> 都當成一欄。"""
    root = project["dir"]
    (root / "specs").mkdir(parents=True)
    (root / "tests").mkdir()
    head = "場景大綱" if rows else "場景"
    body = [f"    {line}" for line in lines]
    if rows:
        columns = columns or sorted(set(re.findall(r"<([^<>]+)>", "".join(lines))))
        body += ["", "    例子:", "      | " + " | ".join(columns) + " |"]
        body += ["      | " + " | ".join((CELLS.get(col) or ["已記錄"])[r % len(CELLS.get(col) or ["已記錄"])]
                                       for col in columns) + " |" for r in range(rows)]
    feature = ["# language: zh-TW", "功能: 示範", "", f"  {head}: 示範", *body, ""]
    (root / "specs" / "示範.feature").write_text("\n".join(feature), encoding="utf-8")
    check = 'assert text == ctx["out"]' if checks else "del text  # 沒有檢查"
    # 「那麼 回覆的清單是」底下的表格：第一列是欄名，之後每一列要跟輸入（用「、」隔開）一樣
    list_check = ('assert [r[0] for r in datatable[1:]] == ctx["in"].split("、")' if checks
                  else "del datatable  # 沒有檢查")
    quoted_check = ('assert text == ctx.get("state", ctx["out"])' if rows else check) if checks else check
    # 回覆的內容就是規格「那麼 回覆「…」」寫的值（一般場景裡的 <回覆> 也照字面當成值）
    out = "已記錄" if rows else next((v for v in re.findall(r'回覆「(.+?)」|回覆 "(.+)"', "".join(lines))
                                      for v in v if v), "已記錄")
    decision = next((d for d in DECISIONS if d in "".join(lines)), "")
    verdict = ('assert ("不能" in text) == ("不能" in ctx["decision"])' if polarity
               else 'assert text == ctx["decision"]')
    (root / "tests" / "test_示範.py").write_text(
        STEPS.format(code=next(iter(re.findall(r"代號是「(.+?)」", "".join(lines))), ""), list_check=list_check,
                     check=check, quoted_check=quoted_check, accuracy_range=accuracy_range, out=out,
                     decision=decision, verdict_check=verdict, kind_check=kind_check,
                     amount_check=AMOUNT_CHECK if amount else "del amount  # 沒有比對金額",
                     **(LIMIT_CHECKS if limits else dict.fromkeys(LIMIT_CHECKS, "del limit  # 沒有比對門檻"))),
        encoding="utf-8")


@given(parsers.re(r"規格寫「(?P<lines>.+)」，步驟(?P<c>有|沒有)檢查回覆的內容"))
def _scenario(project, lines, c):
    _make(project, lines.split("」和「"), c == "有")


@given(parsers.re(r"規格寫「(?P<lines>.+)」，步驟有檢查回覆的內容，(?P<how>(測試檔用 scenarios 接上整個「specs」資料夾|"
                  r"步驟寫在專案根目錄的 conftest\.py|，)+)$"))
def _bound_differently(project, lines, how):
    """跟 pii-guard 一樣的放法：scenarios("../specs") 接上整個資料夾，或步驟寫在根目錄的 conftest.py。"""
    _make(project, lines.split("」和「"), True)
    root, test = project["dir"], project["dir"] / "tests" / "test_示範.py"
    text = test.read_text(encoding="utf-8")
    line = 'scenarios("../specs")' if "資料夾" in how else 'scenarios("../specs/示範.feature")'
    text = text.replace('scenarios("../specs/示範.feature")', line)
    if "conftest" in how:
        (root / "conftest.py").write_text(text.replace(line, ""), encoding="utf-8")
        text = f"from pytest_bdd import scenarios\n\n{line}\n"
    test.write_text(text, encoding="utf-8")


@given(parsers.re(r"場景大綱寫「(?P<lines>.+)」，例子表格有 (?P<n>\d+) 列，步驟(?P<c>有|沒有)檢查回覆的內容"))
def _outline(project, lines, n, c):
    _make(project, lines.split("」和「"), c == "有", rows=int(n))


@given(parsers.re(r"場景大綱寫「(?P<lines>.+)」，例子表格只有「(?P<col>[^「」]+)」這一欄、(?P<n>\d+) 列，"
                  r"步驟有檢查回覆和代號"))
def _outline_one_column(project, lines, col, n):
    """例子表格只有指定的那一欄：句子裡其他的 <…>（例如代號 <身分證_1>）不是欄名，只是一般文字。"""
    _make(project, lines.split("」和「"), True, rows=int(n), columns=[col])


@given(parsers.re(r"規格寫「(?P<lines>.+)」，步驟有檢查類別、(?P<a>有|沒有)檢查金額"))
def _record_scenario(project, lines, a):
    _make(project, lines.split("」和「"), True, amount=a == "有")


@given(parsers.re(r"場景大綱寫「(?P<lines>.+)」，例子表格有 (?P<n>\d+) 列，步驟有檢查類別、(?P<a>有|沒有)檢查金額"))
def _record_outline(project, lines, n, a):
    _make(project, lines.split("」和「"), True, rows=int(n), amount=a == "有")


@given(parsers.re(r"規格寫「(?P<lines>.+)」，步驟(?P<c>有|沒有)比對門檻"))
def _limit_scenario(project, lines, c):
    _make(project, lines.split("」和「"), True, limits=c == "有")


@given(parsers.re(r"規格寫「(?P<lines>.+)」，步驟有比對門檻，場景名稱有 (?P<n>\d+) 個字"))
def _limit_long_name(project, lines, n):
    _make(project, lines.split("」和「"), True)
    feature = project["dir"] / "specs" / "示範.feature"
    feature.write_text(feature.read_text(encoding="utf-8").replace("場景: 示範", "場景: " + "長" * int(n)),
                       encoding="utf-8")


@given(parsers.re(r"規格寫「(?P<lines>.+)」，步驟只把類別轉成固定的選項、沒有比對"))
def _kind_converted(project, lines):
    _make(project, lines.split("」和「"), True, kind_check='{"餐飲": "food"}[kind]   # 只轉成固定的選項，沒有比對')


@given(parsers.re(r"規格寫「(?P<lines>.+)」，步驟有檢查回覆的內容，測試檔用 scenarios 一次接上兩份一樣的規格"))
def _two_features(project, lines):
    _make(project, lines.split("」和「"), True)
    specs, test = project["dir"] / "specs", project["dir"] / "tests" / "test_示範.py"
    (specs / "示範二.feature").write_text((specs / "示範.feature").read_text(encoding="utf-8"), encoding="utf-8")
    test.write_text(test.read_text(encoding="utf-8").replace(
        'scenarios("../specs/示範.feature")', 'scenarios("../specs/示範.feature", "../specs/示範二.feature")'),
        encoding="utf-8")


@given(parsers.re(r"規格寫「(?P<lines>.+)」，步驟有檢查回覆的內容，同一份規格還有一個沒接上測試的場景，"
                  r"測試檔用 @scenario 只接上第一個"))
def _one_scenario(project, lines):
    _make(project, lines.split("」和「"), True)
    feature, test = project["dir"] / "specs" / "示範.feature", project["dir"] / "tests" / "test_示範.py"
    feature.write_text(feature.read_text(encoding="utf-8") + "\n  場景: 沒接上\n    那麼 回覆「已刪除」\n",
                       encoding="utf-8")
    test.write_text(test.read_text(encoding="utf-8").replace(
        'scenarios("../specs/示範.feature")',
        'from pytest_bdd import scenario  # noqa: E402\n\n\n@scenario("../specs/示範.feature", "示範")\n'
        'def test_示範():\n    pass'), encoding="utf-8")


@given(parsers.re(r"規格寫「(?P<lines>.+)」，步驟看到負數就報錯，(?P<c>有|沒有)比對門檻"))
def _limit_rejects(project, lines, c):
    _make(project, lines.split("」和「"), True, limits=c == "有")


@given(parsers.re(r"規格寫「(?P<lines>.+)」，步驟只接受 0～100，(?P<c>有|沒有)比對門檻"))
def _limit_range(project, lines, c):
    _make(project, lines.split("」和「"), True, limits=c == "有", accuracy_range=ACCURACY_RANGE)


@given(parsers.re(r"規格寫「(?P<lines>.+)」，步驟有檢查結論"))
def _verdict_scenario(project, lines):
    _make(project, lines.split("」和「"), True)


@given(parsers.re(r"規格寫「(?P<lines>.+)」，步驟只看結論有沒有「不能」"))
def _polarity_scenario(project, lines):
    _make(project, lines.split("」和「"), True, polarity=True)


@given(parsers.re(r"規格寫「(?P<lines>.+)」，表格欄名「(?P<head>[^「」]+)」，底下 \d+ 列(?P<cells>(「[^「」]+」)+)，"
                  r"步驟(?P<c>有|沒有)檢查清單的內容"))
def _then_table(project, lines, head, cells, c):
    """「那麼」句底下接一張表格：第一列是欄名，之後每一格一列。"""
    _make(project, lines.split("」和「"), c == "有")
    feature = project["dir"] / "specs" / "示範.feature"
    table = [f"      | {head} |", *(f"      | {v} |" for v in re.findall(r"「([^「」]+)」", cells))]
    feature.write_text(feature.read_text(encoding="utf-8").rstrip("\n") + "\n" + "\n".join(table) + "\n",
                       encoding="utf-8")


@given(parsers.re(r"規格有兩個場景，都寫「(?P<line>.+)」，第二個場景上面有「(?P<tag>@[^「」]+)」標籤，步驟有檢查回覆的內容"))
def _tagged_second(project, line, tag):
    """第二個場景上面有標籤（例如 @攻擊）：標籤是第二個場景的，不是第一個場景的結尾。"""
    _make(project, [line], True)
    feature = project["dir"] / "specs" / "示範.feature"
    feature.write_text(feature.read_text(encoding="utf-8") + f"\n  {tag}\n  場景: 示範二\n    {line}\n",
                       encoding="utf-8")


@given("專案裡還沒有任何規格檔")
def _no_specs(project):
    """剛建好的新專案：有規格和測試的資料夾，但還沒寫任何規格。"""
    root = project["dir"]
    (root / "specs").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "tests" / "test_其他.py").write_text("def test_其他():\n    pass\n", encoding="utf-8")


def _too_slow(monkeypatch, slow):
    """假裝跑到時間上限還沒跑完，不會真的等：slow(這次要跑的規格內容) 成立時就算跑太久，其他照常執行。"""
    def run(command, **options):
        feature = Path(options["cwd"]) / "specs" / "示範.feature"
        if "--collect-only" not in command and slow(feature.read_text(encoding="utf-8")):
            raise subprocess.TimeoutExpired(command, options["timeout"])
        return subprocess.run(command, **options)
    monkeypatch.setattr(spec_mutation, "subprocess",
                        SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired))


@given(parsers.re(r"「(?P<value>[^「」]+)」改掉以後，跑到時間上限還沒跑完"))
def _value_too_slow(monkeypatch, value):
    _too_slow(monkeypatch, lambda text: value not in text)


@given("還沒改任何值，就跑到時間上限還沒跑完")
def _baseline_too_slow(monkeypatch):
    _too_slow(monkeypatch, lambda text: True)


@when("跑規格變異測試")
def _run(project, tmp_path):
    out = tmp_path / "spec-mutation.json"
    spec_mutation.main(["--project", str(project["dir"]), "--out", str(out)])
    project["result"] = json.loads(out.read_text(encoding="utf-8"))


@then(parsers.re(r"改掉 (?P<n>\d+) 個預期值，抓到 (?P<m>\d+) 個"))
def _counts(project, n, m):
    result = project["result"]
    assert (result["total"], result["killed"]) == (int(n), int(m)), result


@then(parsers.re(r"沒抓到的句子有「(?P<line>.+)」"))
def _survived(project, line):
    assert any(s["text"] == line for s in project["result"]["survived"]), project["result"]


@then(parsers.re(r"沒辦法用這招檢查的句子有「(?P<line>.+)」"))
def _cannot(project, line):
    """沒被檢查的「那麼」句裡有這一句。"""
    assert any(s["text"] == line for s in project["result"].get("unchecked", [])), project["result"]


@then(parsers.re(r"跑太久的句子有「(?P<line>.+)」"))
def _timed_out(project, line):
    assert any(s["text"] == line for s in project["result"].get("timeouts", [])), project["result"]


@then(parsers.re(r"沒抓到的值是「(?P<values>.+)」"))
def _survived_value(project, values):
    """「120」或「120」和「60」：每一個值都要在沒抓到的清單裡。"""
    missed = {s["value"] for s in project["result"]["survived"]}
    for value in values.split("」和「"):
        assert value in missed, project["result"]


@then(parsers.re(r"「那麼」句共 (?P<n>\d+) 句，其中 (?P<m>\d+) 句有被檢查"))
def _then_counts(project, n, m):
    result = project["result"]
    assert (result.get("then_total"), result.get("then_checked")) == (int(n), int(m)), result


@then(parsers.re(r"結果(?P<c>寫明|沒有寫)專案裡還沒有任何規格檔"))
def _no_specs_said(project, c):
    assert project["result"].get("no_specs", False) is (c == "寫明"), project["result"]
