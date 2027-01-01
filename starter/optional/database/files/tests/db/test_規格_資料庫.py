"""把 specs/資料庫.feature 接到臨時的 PostgreSQL 上（步驟定義，由 AI 維護）。

下面的 tickets_of 和 take 代表專案的程式：真的專案要改成呼叫 app/ 裡的程式，不要在這裡另外寫一份，才檢查得到程式。
"""
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../../specs/資料庫.feature")


def tickets_of(connection, customer):
    """（代表專案的程式）某個客戶的工單清單。"""
    with connection.transaction():
        connection.execute("SELECT set_config('app.tenant_id', %s, true)", [str(customer)])
        return [row[0] for row in connection.execute("SELECT title FROM tickets ORDER BY id")]


def take(connection, customer, title, person):
    """（代表專案的程式）接一張工單，回傳有沒有接到。"""
    with connection.transaction():
        connection.execute("SELECT set_config('app.tenant_id', %s, true)", [str(customer)])
        done = connection.execute("UPDATE tickets SET owner = %s WHERE title = %s AND owner IS NULL", [person, title])
        return done.rowcount == 1


@pytest.fixture
def world():
    return {"customers": {}}


@given(parsers.re(r"「(?P<name>.+)」有工單「(?P<title>.+)」"))
def _ticket(db, world, name, title):
    admin = db.admin()
    if name not in world["customers"]:
        world["customers"][name] = uuid.uuid4()
        admin.execute("INSERT INTO customers (id, name, plan) VALUES (%s, %s, '基本')",
                      [world["customers"][name], name])
    admin.execute("INSERT INTO tickets (customer_id, title) VALUES (%s, %s)", [world["customers"][name], title])


@when(parsers.re(r"「(?P<name>.+)」打開工單清單"))
def _list(db, world, name):
    world["seen"] = "、".join(tickets_of(db.app(), world["customers"][name]))


@when(parsers.re(r"「(?P<one>.+)」和「(?P<two>.+)」同時接「(?P<name>.+)」的工單「(?P<title>.+)」"))
def _take(db, world, one, two, name, title):
    with ThreadPoolExecutor() as pool:
        world["taken"] = sum(pool.map(lambda who: take(db.app(), world["customers"][name], title, who), [one, two]))


@then(parsers.re(r"看到的工單是「(?P<titles>.+)」"))
def _seen(world, titles):
    assert world["seen"] == titles


@then(parsers.re(r"接到的有「(?P<count>.+)」人"))
def _count(world, count):
    assert str(world["taken"]) == count
