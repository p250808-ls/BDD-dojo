"""把 specs/規格變異.feature 接到 tools/spec_mutation.py 上（步驟定義）。

這個檔案由 AI 維護。測試時在暫存資料夾做一個很小的假專案（一份規格＋一個步驟檔），
再對它跑規格變異測試，看結果對不對。
"""
import importlib.util
import json
import re
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../specs/規格變異.feature")

_spec = importlib.util.spec_from_file_location("spec_mutation",
                                               Path(__file__).parent.parent / "tools" / "spec_mutation.py")
spec_mutation = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spec_mutation)

STEPS = '''import pytest
from pytest_bdd import parsers, scenarios, then, when

scenarios("../specs/示範.feature")


@pytest.fixture
def ctx():
    return {{"out": "{out}"}}


@when(parsers.re(r"輸入「(?P<text>.+)」"))
def _input(ctx, text):
    ctx["in"] = text


@then(parsers.re(r"回覆「(?P<text>.+)」"))
def _reply(ctx, text):
    {check}


@then(parsers.re(r"不管怎樣都回覆「(?P<text>.+)」"))
def _reply_always(ctx, text):
    {check}


@then(parsers.re(r"「(?P<text>.+)」是回覆，沒有別的"))
def _reply_only(ctx, text):
    {check}


@then("回覆的「固定說法」都對")
def _fixed(ctx):
    assert ctx["out"]


@then(parsers.re(r"回覆沒有「(?P<text>.+)」"))
def _reply_without(ctx, text):
    assert text not in ctx["out"]


@then(parsers.re(r"回覆不是「(?P<text>.+)」"))
def _reply_not(ctx, text):
    assert text != ctx["out"]
'''


@pytest.fixture
def project(tmp_path):
    return {"dir": tmp_path / "示範專案"}


def _make(project, lines: list[str], checks: bool, rows: int = 0):
    """做出假專案：規格只有一個場景（有例子表格時是場景大綱），步驟檔照「有沒有檢查」產生。"""
    root = project["dir"]
    (root / "specs").mkdir(parents=True)
    (root / "tests").mkdir()
    head = "場景大綱" if rows else "場景"
    body = [f"    {line}" for line in lines]
    if rows:
        columns = sorted(set(re.findall(r"<([^<>]+)>", "".join(lines))))
        body += ["", "    例子:", "      | " + " | ".join(columns) + " |"]
        body += ["      | " + " | ".join("已記錄" for _ in columns) + " |" for _ in range(rows)]
    feature = ["# language: zh-TW", "功能: 示範", "", f"  {head}: 示範", *body, ""]
    (root / "specs" / "示範.feature").write_text("\n".join(feature), encoding="utf-8")
    check = 'assert text == ctx["out"]' if checks else "del text  # 沒有檢查"
    # 回覆的內容就是規格「那麼 回覆「…」」寫的值（一般場景裡的 <回覆> 也照字面當成值）
    out = "已記錄" if rows else next((v for v in re.findall(r"回覆「(.+?)」", "".join(lines))), "已記錄")
    (root / "tests" / "test_示範.py").write_text(STEPS.format(check=check, out=out), encoding="utf-8")


@given(parsers.re(r"規格寫「(?P<lines>.+)」，步驟(?P<c>有|沒有)檢查回覆的內容"))
def _scenario(project, lines, c):
    _make(project, lines.split("」和「"), c == "有")


@given(parsers.re(r"場景大綱寫「(?P<lines>.+)」，例子表格有 (?P<n>\d+) 列，步驟(?P<c>有|沒有)檢查回覆的內容"))
def _outline(project, lines, n, c):
    _make(project, lines.split("」和「"), c == "有", rows=int(n))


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
    assert any(s["text"] == line for s in project["result"]["cannot"]), project["result"]
