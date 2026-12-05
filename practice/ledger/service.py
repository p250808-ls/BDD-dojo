"""記帳範例：有外部依賴的程式。（由 AI 維護）

handle_message 需要「資料庫」和「LINE」，但它不自己建立連線，而是由呼叫的人傳進來（依賴注入）。
正式環境傳真的物件；測試時傳假的（fake）或 mock，就不必真的連線。
"""
from typing import Protocol

from .parser import Expense, ExpenseError, parse_expense


class ExpenseRepo(Protocol):
    def is_member(self, user_id: str) -> bool: ...
    def add(self, user_id: str, expense: Expense) -> None: ...


class LineClient(Protocol):
    def reply(self, reply_token: str, text: str) -> None: ...


def handle_message(user_id: str, reply_token: str, text: str, repo: ExpenseRepo, line: LineClient) -> None:
    if not repo.is_member(user_id):
        line.reply(reply_token, "請先登入")
        return
    try:
        expense = parse_expense(text)
    except ExpenseError as e:
        line.reply(reply_token, str(e))
        return
    repo.add(user_id, expense)
    line.reply(reply_token, f"已記錄：{expense.item} {expense.amount:,} 元（{expense.category}）")
