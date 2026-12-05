"""AI 自己補的單元測試：規格以外、程式內部的細節。人不需要看這個檔案。

性質測試（Hypothesis）：讓電腦自動產生大量輸入，找出規格沒想到的例外。
"""
from hypothesis import given
from hypothesis import strategies as st

from ledger.parser import MAX_AMOUNT, ExpenseError, categorize, parse_expense


def test_項目有空白也能分開金額():
    assert parse_expense("珍珠 奶茶 60").item == "珍珠 奶茶"


def test_沒列在表上的項目歸到其他():
    assert categorize("電影") == "其他"


@given(st.integers(min_value=1, max_value=MAX_AMOUNT))
def test_範圍內任何整數都能記錄(amount):
    assert parse_expense(f"午餐 {amount}").amount == amount


@given(st.text())
def test_任何文字都不會讓程式當掉(text):
    try:
        parse_expense(text)
    except ExpenseError:
        pass                       # 看不懂就回覆原因，這是預期的；其他例外才是錯
