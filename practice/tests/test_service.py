"""第 3 階段：處理外部依賴。示範兩種做法：

1. 手寫的假物件（fake）：最好懂，適合資料庫這種「存進去、再查出來」的東西。
2. unittest.mock.Mock：適合「只想確認有沒有被呼叫、參數對不對」，例如 LINE 回覆。
"""
from unittest.mock import Mock

import pytest

from ledger.parser import Expense
from ledger.service import handle_message


class FakeRepo:
    """假的資料庫：用 list 代替資料表。"""

    def __init__(self, members=()):
        self.members = set(members)
        self.rows: list[tuple[str, Expense]] = []

    def is_member(self, user_id):
        return user_id in self.members

    def add(self, user_id, expense):
        self.rows.append((user_id, expense))


@pytest.fixture
def repo():
    return FakeRepo(members={"U001"})       # Given 使用者 U001 已登入


@pytest.fixture
def line():
    return Mock()                             # 假的 LINE：記下所有呼叫，不會真的送出


def test_記錄成功_寫入資料庫並回覆(repo, line):            # 情境 13
    handle_message("U001", "token-1", "午餐 120", repo, line)

    assert repo.rows == [("U001", Expense("午餐", "餐飲", 120))]
    line.reply.assert_called_once_with("token-1", "已記錄：午餐 120 元（餐飲）")


def test_還沒登入_不寫入資料庫(repo, line):                # 情境 12
    handle_message("U999", "token-1", "午餐 120", repo, line)

    assert repo.rows == []
    line.reply.assert_called_once_with("token-1", "請先登入")


def test_輸入錯誤_回覆原因且不寫入(repo, line):            # 情境 4（在 service 層再確認一次）
    handle_message("U001", "token-1", "午餐 一百", repo, line)

    assert repo.rows == []
    line.reply.assert_called_once_with("token-1", "金額請輸入數字")


def test_資料庫壞掉時_錯誤往外丟_不假裝成功(line):
    """用 Mock 的 side_effect 模擬「資料庫連不上」。這種情況用真的資料庫很難製造。"""
    broken = Mock()
    broken.is_member.return_value = True
    broken.add.side_effect = ConnectionError("db down")

    with pytest.raises(ConnectionError):
        handle_message("U001", "token-1", "午餐 120", broken, line)
    line.reply.assert_not_called()
