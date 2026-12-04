"""只挑 4 條最重要的路徑，不追求全部覆蓋。

情境 E1：從首頁進到第 1 階段
  Given 打開首頁
  When  點學習路線的「1. 寫驗收條件」
  Then  看到第 1 階段的標題

情境 E2：檢查器抓出模糊的 Then
  Given 打開第 1 階段
  When  寫一個 Then 是「正常」的情境，按「檢查」
  Then  顯示「太模糊」

情境 E3：範例的邊界值都有想到
  Given 打開第 1 階段
  When  按「載入範例」
  Then  6 種情況都打勾，而且重新整理後內容還在

情境 E4：學習進度會記住
  Given 打開第 1 階段
  When  勾完檢查清單的 5 項，再重新整理
  Then  勾選還在，側欄顯示「已完成 1 / 6 章」
"""
import re

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.e2e


def test_E1_從首頁進到第1階段(page: Page, site_url):
    page.goto(f"{site_url}/index.html")
    page.get_by_role("link", name=re.compile("1. 寫驗收條件")).first.click()
    expect(page.get_by_role("heading", level=1)).to_have_text("寫驗收條件：Given / When / Then")


def test_E2_檢查器抓出模糊的Then(page: Page, site_url):
    page.goto(f"{site_url}/stage1.html")
    page.get_by_label("你的驗收條件").fill("情境 1：存檔\n  Given 已登入\n  When 輸入「午餐 120」\n  Then 正常")
    page.get_by_role("button", name="檢查").click()
    expect(page.get_by_test_id("problems")).to_contain_text("太模糊")


def test_E3_範例的邊界值都有想到_重新整理後還在(page: Page, site_url):
    page.goto(f"{site_url}/stage1.html")
    page.get_by_role("button", name="載入範例").click()
    expect(page.get_by_test_id("coverage").locator("li.pass")).to_have_count(6)
    expect(page.get_by_test_id("summary")).to_contain_text("6 個情境，格式都完整")

    page.reload()
    expect(page.get_by_label("你的驗收條件")).to_have_value(re.compile("情境 1：正常輸入"))


def test_E4_學習進度會記住(page: Page, site_url):
    page.goto(f"{site_url}/stage1.html")
    boxes = page.locator(".checklist input[type=checkbox]")
    for i in range(boxes.count()):
        boxes.nth(i).check()

    page.reload()
    expect(page.locator(".checklist input:checked")).to_have_count(5)
    expect(page.get_by_test_id("total-progress")).to_contain_text("已完成 1 / 6 章")
