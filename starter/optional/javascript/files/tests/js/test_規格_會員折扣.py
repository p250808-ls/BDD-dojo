"""把 specs/會員折扣.feature 接到 web/rules/ 的規則上（步驟定義，由 AI 維護）。"""
import pytest
from js_rules import call
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../../specs/會員折扣.feature")


@pytest.fixture
def order():
    return {}


@given(parsers.re(r"會員是「(?P<member>.+)」"))
def _member(order, member):
    order["member"] = member


@when(parsers.re(r"結帳金額是「(?P<total>\d+)」元"))
def _checkout(order, total):
    order["price"] = call("discount.ts", "price", int(total), order["member"])


@then(parsers.re(r"要付「(?P<price>.+)」元"))
def _price(order, price):
    assert str(order["price"]) == price


@when(parsers.re(r"庫存剩「(?P<count>\d+)」件"))
def _stock(order, count):
    order["label"] = call("stock.js", "stockLabel", int(count))


@then(parsers.re(r"顯示「(?P<label>.+)」"))
def _label(order, label):
    assert order["label"] == label
