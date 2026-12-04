"""第 2 階段：純邏輯函式。只處理「文字 → 支出」，不碰資料庫、不碰 LINE。

規格見 specs/01_新增一筆支出.md。這個檔案是照「紅 → 綠 → 重構」寫完的結果；
想自己練一次，可以把 parse_expense 的內容刪掉、改成 raise NotImplementedError，再讓測試一條一條變綠。
"""
import re
import unicodedata
from dataclasses import dataclass

MAX_AMOUNT = 1_000_000
USAGE = "請輸入「項目 金額」，例如：午餐 120"

CATEGORIES = {
    "餐飲": ("早餐", "午餐", "晚餐", "宵夜", "飲料"),
    "交通": ("公車", "捷運", "計程車", "油錢"),
}


@dataclass(frozen=True)
class Expense:
    item: str
    category: str
    amount: int


class ExpenseError(ValueError):
    """輸入有問題；str(錯誤) 就是要回覆給使用者的文字。"""


def categorize(item: str) -> str:
    for category, words in CATEGORIES.items():
        if item in words:
            return category
    return "其他"


def parse_amount(raw: str) -> int:
    if re.fullmatch(r"-?\d+\.\d+", raw):
        raise ExpenseError("金額請輸入整數")
    if not re.fullmatch(r"-?\d+", raw):
        raise ExpenseError("金額請輸入數字")
    amount = int(raw)
    if amount <= 0:
        raise ExpenseError("金額要大於 0")
    if amount > MAX_AMOUNT:
        raise ExpenseError(f"金額太大，請確認（上限 {MAX_AMOUNT:,} 元）")
    return amount


def parse_expense(text: str) -> Expense:
    """「午餐 120」→ Expense("午餐", "餐飲", 120)；看不懂就丟 ExpenseError。"""
    parts = unicodedata.normalize("NFKC", text or "").split()   # NFKC：全形數字、全形空白轉半形
    if not parts:
        raise ExpenseError(USAGE)
    if len(parts) == 1:
        raise ExpenseError("請輸入金額")
    *item_words, raw_amount = parts
    item = " ".join(item_words)
    return Expense(item=item, category=categorize(item), amount=parse_amount(raw_amount))
