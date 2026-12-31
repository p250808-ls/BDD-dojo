"""把 specs/畫面.feature 接到瀏覽器上（步驟定義，由 AI 維護）。

找元素時用看得到的名稱（標籤、按鈕文字、標題），不依賴網頁的結構，畫面改版比較不容易壞。
"""
from playwright.sync_api import Page, expect
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../../specs/畫面.feature")

PAGES = {"訂單清單": "/", "新增訂單": "/new.html"}


@given(parsers.re(r"在「(?P<name>.+)」畫面"))
def _open(page: Page, name):
    page.goto(PAGES[name])


@when(parsers.re(r"在「(?P<label>.+)」填入「(?P<text>.*)」"))
def _fill(page: Page, label, text):
    page.get_by_label(label, exact=True).fill(text)


@when(parsers.re(r"按「(?P<name>.+)」"))
def _press(page: Page, name):
    page.get_by_role("button", name=name, exact=True).click()


@then(parsers.re(r"看到「(?P<text>.+)」"))
def _see(page: Page, text):
    expect(page.get_by_text(text, exact=True)).to_be_visible()
