"""把 specs/遮金鑰.feature 接到 tools/clean_error.py 上（步驟定義）。

這個檔案由 AI 維護。金鑰全部是假的；預期結果寫在規格裡，不是寫在這裡。
"""
import importlib.util
import time
from pathlib import Path

import pytest
from pytest_bdd import parsers, scenarios, then, when

scenarios("../specs/遮金鑰.feature")

TOOL = Path(__file__).parent.parent / "tools" / "clean_error.py"


@pytest.fixture
def ctx():
    return {}


def _clean(text: str) -> str:
    """只看訊息本身，不受這台電腦的環境變數影響。"""
    spec = importlib.util.spec_from_file_location("clean_error", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.clean(text, {})


@when(parsers.re(r"整理錯誤訊息「(?P<text>.+)」"))
def _clean_text(ctx, text):
    ctx["result"] = _clean(text)


@when(parsers.re(r"整理一段 (?P<n>\d+) 個字的錯誤訊息，最後面是「(?P<end>.+)」"))
def _clean_long(ctx, n, end):
    piece = "錯誤 line 12 "
    text = (piece * (int(n) // len(piece) + 1))[:int(n)] + " " + end
    began = time.perf_counter()
    ctx["result"] = _clean(text)
    ctx["took"] = time.perf_counter() - began


@then(parsers.re(r"整理後是「(?P<text>.+)」"))
def _result_is(ctx, text):
    assert ctx["result"] == text


@then(parsers.re(r"整理時間不超過 (?P<limit>-?\d+) 秒"))
def _fast_enough(ctx, limit):
    assert ctx["took"] <= int(limit)


@then(parsers.re(r"整理後的最後面是「(?P<text>.+)」"))
def _result_ends(ctx, text):
    assert ctx["result"].endswith(text), ctx["result"][-100:]
