"""把 規格.feature 接到 parse_birth（步驟定義）。

這個檔案先幫你接好了：你只要寫 規格.feature，不用改這裡。
如果你的規格用了這裡沒有的句型，請 AI 補上對應的步驟（但不可以改你的規格）。
"""
from datetime import date

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from .roc_birth import BirthError, parse_birth

scenarios("規格.feature")


@pytest.fixture
def world():
    return {}


@given(parsers.parse("今天是 {today}"))
def _today(world, today):
    world["today"] = date.fromisoformat(today)       # 日期由規格決定，不靠電腦時鐘


@when(parsers.re(r"輸入出生日期「(?P<text>.*)」"))
def _parse(world, text):
    try:
        world["result"] = parse_birth(text, world["today"])
    except BirthError as e:
        world["error"] = str(e)


@then(parsers.parse("得到 {expected}"))
def _got(world, expected):
    assert world.get("error") is None, f"不該失敗，卻回覆「{world.get('error')}」"
    assert world["result"].isoformat() == expected   # 用文字比對：預期值寫錯時是比對沒過，不是轉換報錯


@then(parsers.re(r"回覆「(?P<message>.*)」"))
def _error(world, message):
    assert world.get("error") == message
