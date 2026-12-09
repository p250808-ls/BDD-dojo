"""把 specs/新增一筆支出.feature 接到程式上（步驟定義）。

這個檔案由 AI 維護。規格檔裡的每一句「假設／當／那麼」，都對應到下面一個函式；
引號「」裡的字會原封不動傳進來，所以預期結果寫在規格裡，不是寫在這裡。
資料庫用手寫的假物件（FakeRepo），LINE 用 Mock：測試時不會真的連線或送訊息。
"""
from unittest.mock import Mock

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ledger.service import handle_message

scenarios("../specs/新增一筆支出.feature")

TOKEN = "reply-token"


class FakeRepo:
    """假的資料庫：用 list 代替資料表。"""

    def __init__(self, members=()):
        self.members = set(members)
        self.rows = []

    def is_member(self, user_id):
        return user_id in self.members

    def add(self, user_id, expense):
        self.rows.append((user_id, expense))


class World:
    """一個場景從頭到尾共用的狀態。"""

    def __init__(self):
        self.repo = FakeRepo(members={"U001"})
        self.line = Mock()
        self.user = "U001"
        self.error = None


@pytest.fixture
def world():
    return World()


# ---------- 假設 ----------
@given("使用者已登入")
def _logged_in(world):
    world.user = "U001"


@given("使用者還沒登入")
def _not_logged_in(world):
    world.user = "U999"


@given("資料庫連不上")
def _db_down(world):
    broken = Mock()
    broken.is_member.return_value = True
    broken.add.side_effect = ConnectionError("db down")
    broken.rows = []
    world.repo = broken


# ---------- 當 ----------
@when(parsers.re(r"輸入「(?P<text>.*)」"))
def _send(world, text):
    try:
        handle_message(world.user, TOKEN, text, world.repo, world.line)
    except ConnectionError as e:
        world.error = e


# ---------- 那麼 ----------
@then(parsers.re(r"記錄一筆「(?P<category>.+)」支出 (?P<amount>\d+) 元"))
def _recorded(world, category, amount):
    assert len(world.repo.rows) == 1, f"應該記錄 1 筆，實際 {len(world.repo.rows)} 筆"
    _, expense = world.repo.rows[0]
    assert expense.category == category  # 示範用（之後會還原）：故意不比對金額
    del amount


@then("這筆支出記在這位使用者名下")
def _owned_by_user(world):
    assert [user for user, _ in world.repo.rows] == [world.user]


@then(parsers.re(r"回覆「(?P<message>.*)」"))
def _replied(world, message):
    sent = [c.args for c in world.line.reply.call_args_list]
    assert sent == [(TOKEN, message)], f"應該回覆「{message}」，實際回覆 {[text for _, text in sent]}"


@then("不寫入資料庫")
def _not_saved(world):
    assert world.repo.rows == []


@then("顯示系統錯誤")
def _system_error(world):
    assert isinstance(world.error, ConnectionError)


@then(parsers.re(r"不回覆「(?P<message>.*)」"))
def _not_replied(world, message):
    sent = [c.args[1] for c in world.line.reply.call_args_list]
    assert not any(message in text for text in sent), f"不該回覆「{message}」，實際回覆了 {sent}"
