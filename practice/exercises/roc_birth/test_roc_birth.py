"""把 規格.md 的情境一條一條轉成測試。第一條先幫你寫好當樣板。"""
from datetime import date

from .roc_birth import parse_birth

TODAY = date(2026, 12, 4)


def test_民國年月日用斜線():
    assert parse_birth("57/3/11", TODAY) == date(1968, 3, 11)
