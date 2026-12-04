"""民國生日解析（參考解答的測試）。情境編號對回 規格.md。"""
from datetime import date

import pytest

from .roc_birth import BirthError, parse_birth

TODAY = date(2026, 12, 4)              # Given 今天是 2026-12-04：日期由測試決定，不靠電腦時鐘


def test_民國年用斜線():                                           # 情境 1
    assert parse_birth("57/3/11", TODAY) == date(1968, 3, 11)


@pytest.mark.parametrize("text", [                                 # 情境 2、3、4
    "057/03/11", "57.03.11", "57-3-11", "民國57年3月11日", "0570311", "570311",
    "1968/03/11", "19680311", " ５７/３/１１ ",
])
def test_各種寫法都得到同一天(text):
    assert parse_birth(text, TODAY) == date(1968, 3, 11)


def test_民國百年以後():                                           # 情境 5
    assert parse_birth("110/1/1", TODAY) == date(2021, 1, 1)


@pytest.mark.parametrize(("text", "message"), [
    ("", "沒有出生日期"), ("   ", "沒有出生日期"),                 # 情境 6
    ("五十七年", "出生日期看不懂"), ("57/3", "出生日期看不懂"),     # 情境 7
    ("abc", "出生日期看不懂"),
    ("57/2/30", "出生日期不存在"), ("57/13/1", "出生日期不存在"),   # 情境 8
    ("115/12/5", "出生日期不合理"),                                # 情境 9
    ("1899/12/31", "出生日期不合理"),                              # 情境 10
    ("112/2/29", "出生日期不存在"),                                # 情境 11
])
def test_有問題要說原因(text, message):
    with pytest.raises(BirthError) as exc:
        parse_birth(text, TODAY)
    assert str(exc.value) == message


@pytest.mark.parametrize(("text", "expected"), [
    ("115/12/4", date(2026, 12, 4)),                               # 情境 9：今天出生可以
    ("113/2/29", date(2024, 2, 29)),                               # 情境 11：閏年
])
def test_邊界值可以通過(text, expected):
    assert parse_birth(text, TODAY) == expected
