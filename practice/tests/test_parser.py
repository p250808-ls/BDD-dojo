"""第 2 階段：把 specs/01_新增一筆支出.md 的情境一條一條變成測試。

讀法：測試名稱就是情境；註解裡的「情境 N」對回規格。
「Given 使用者已登入」在這裡用不到——parse_expense 是純函式，不知道有沒有登入，那是第 3 階段 service 的事。
"""
import pytest

from ledger.parser import MAX_AMOUNT, USAGE, Expense, ExpenseError, parse_expense


# ---------- 正常 ----------
def test_正常輸入_記錄餐飲支出():                       # 情境 1
    # When
    result = parse_expense("午餐 120")
    # Then
    assert result == Expense(item="午餐", category="餐飲", amount=120)


def test_全形數字與全形空白也看得懂():                   # 情境 2
    assert parse_expense("午餐　１２０") == Expense("午餐", "餐飲", 120)


@pytest.mark.parametrize(("text", "category"), [
    ("早餐 60", "餐飲"),
    ("飲料 55", "餐飲"),
    ("捷運 30", "交通"),
    ("計程車 250", "交通"),
    ("衛生紙 89", "其他"),                              # 情境 3
])
def test_依項目分類(text, category):
    assert parse_expense(text).category == category


# ---------- 錯誤 ----------
@pytest.mark.parametrize(("text", "message"), [
    ("午餐 一百", "金額請輸入數字"),                     # 情境 4
    ("午餐 12元", "金額請輸入數字"),
    ("", USAGE),                                        # 情境 5
    ("   ", USAGE),
    ("午餐", "請輸入金額"),                              # 情境 6
    ("午餐 120.5", "金額請輸入整數"),                    # 情境 7
], ids=["國字金額", "金額帶單位", "空字串", "只有空白", "沒有金額", "小數"])
def test_輸入錯誤要回覆原因(text, message):
    with pytest.raises(ExpenseError) as exc:
        parse_expense(text)
    assert str(exc.value) == message


# ---------- 邊界值 ----------
@pytest.mark.parametrize("text", ["午餐 0", "午餐 -50"])       # 情境 8、9
def test_金額要大於0(text):
    with pytest.raises(ExpenseError, match="金額要大於 0"):
        parse_expense(text)


@pytest.mark.parametrize("amount", [1, MAX_AMOUNT])              # 情境 10
def test_剛好在範圍內的邊界值可以記錄(amount):
    assert parse_expense(f"午餐 {amount}").amount == amount


def test_超過上限():                                              # 情境 11
    with pytest.raises(ExpenseError, match="上限 1,000,000 元"):
        parse_expense(f"午餐 {MAX_AMOUNT + 1}")
