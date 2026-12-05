"""把 網站.feature 接到 Playwright（步驟定義，由 AI 維護）。

page 是 pytest-playwright 提供的瀏覽器分頁；site_url 在 conftest.py，會在背景開一個本機網站。
找元素時用「角色、標籤、test id」，不依賴 CSS 結構，畫面改版比較不容易壞。
"""
import re

import pytest
from playwright.sync_api import Page, expect
from pytest_bdd import given, parsers, scenarios, then, when

pytestmark = pytest.mark.e2e

scenarios("網站.feature")

CHAPTERS = {"總覽": "index.html", "寫規格": "stage1.html"}
SPEC_BOX = "你的規格"


@given(parsers.re(r"打開「(?P<chapter>.+)」這一章"))
def _open(page: Page, site_url, chapter):
    page.goto(f"{site_url}/{CHAPTERS[chapter]}")


@when(parsers.re(r"點學習路線的「(?P<name>.+)」"))
def _click_route(page: Page, name):
    page.get_by_role("link", name=re.compile(re.escape(name))).first.click()


@then(parsers.re(r"看到標題「(?P<title>.+)」"))
def _see_title(page: Page, title):
    expect(page.get_by_role("heading", level=1)).to_have_text(title)


@when(parsers.re(r"在規格欄寫下一個「(?P<then>.+)」的場景"))
def _write_vague(page: Page, then):
    page.get_by_label(SPEC_BOX).fill(
        f"# language: zh-TW\n功能: 記帳\n  場景: 存檔\n    假設 已登入\n    當 輸入「午餐 120」\n    {then}")


@when(parsers.re(r"按「(?P<button>.+)」"))
def _press(page: Page, button):
    page.get_by_role("button", name=button).click()


@then(parsers.re(r"格式檢查顯示「(?P<text>.+)」"))
def _problems_show(page: Page, text):
    expect(page.get_by_test_id("problems")).to_contain_text(text)


@then(parsers.re(r"(?P<n>\d+) 種常見情況都打勾"))
def _coverage_all(page: Page, n):
    expect(page.get_by_test_id("coverage").locator("li.pass")).to_have_count(int(n))


@then(parsers.re(r"摘要顯示「(?P<text>.+)」"))
def _summary_show(page: Page, text):
    expect(page.get_by_test_id("summary")).to_contain_text(text)


@when("重新整理頁面")
def _reload(page: Page):
    page.reload()


@then("規格欄裡還是範例的內容")
def _draft_kept(page: Page):
    expect(page.get_by_label(SPEC_BOX)).to_have_value(re.compile("場景: 正常輸入"))


@when("勾完這一章的檢查清單")
def _check_all(page: Page):
    boxes = page.locator(".checklist[data-key] input[type=checkbox]")
    for i in range(boxes.count()):
        boxes.nth(i).check()


@then("檢查清單還是全部勾著")
def _still_checked(page: Page):
    boxes = page.locator(".checklist[data-key] input[type=checkbox]")
    expect(boxes).to_have_count(5)
    expect(page.locator(".checklist[data-key] input:checked")).to_have_count(5)


@then(parsers.re(r"側欄顯示「(?P<text>.+)」"))
def _sidebar_show(page: Page, text):
    expect(page.get_by_test_id("total-progress")).to_contain_text(text)
