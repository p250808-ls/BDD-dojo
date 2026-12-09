"""把 網站.feature 接到 Playwright（步驟定義，由 AI 維護）。

page 是 pytest-playwright 提供的瀏覽器分頁；site_url 在 conftest.py，會在背景開一個本機網站。
找元素時用「角色、標籤、test id」，不依賴 CSS 結構，畫面改版比較不容易壞。
"""
import re
from pathlib import Path

import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Page, expect
from pytest_bdd import given, parsers, scenarios, then, when

pytestmark = pytest.mark.e2e

scenarios("網站.feature")

CHAPTERS = {
    "作品簡介": "intro.html", "總覽": "index.html", "寫規格": "stage1.html", "設計使用體驗": "ux.html",
    "對 AI 說什麼": "claude.html", "練習素材": "practice.html", "部署與上線後檢查": "stage4.html",
}
PAGES = [
    "intro", "deck/index", "index", "ux", "stage1", "stage2", "stage3", "stage4",
    "rules", "review", "practice", "claude",
]
SPEC_BOX = "你的規格"


@given(parsers.re(r"打開「(?P<chapter>.+)」這一章"))
def _open(page: Page, site_url, chapter):
    page.goto(f"{site_url}/{CHAPTERS[chapter]}")


@when(parsers.re(r"點學習路線的「(?P<name>.+)」"))
def _click_route(page: Page, name):
    page.get_by_role("link", name=re.compile(re.escape(name))).first.click()


@when(parsers.re(r"點連結「(?P<name>.+)」"))
def _click_link(page: Page, name):
    page.get_by_role("link", name=re.compile(re.escape(name))).first.click()


@when(parsers.re(r"點側欄的「(?P<name>.+)」"))
def _click_sidebar(page: Page, name):
    page.get_by_role("navigation", name="章節").get_by_role("link", name=name).click()


def _deck(page: Page):
    return page.frame_locator("iframe[title*='簡報']")


@then(parsers.re(r"簡報顯示「(?P<text>.+)」"))
def _deck_count(page: Page, text):
    expect(_deck(page).get_by_test_id("slide-count")).to_have_text(text)


@when(parsers.re(r"按簡報的「(?P<button>.+)」"))
def _deck_press(page: Page, button):
    _deck(page).get_by_role("button", name=button).click()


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


# ---------- 設計使用體驗工作台 ----------
def _free_mode(page: Page):
    """拖拉、畫布上的元件只在「自由模式」出現；工作台預設是「引導模式」。"""
    free = page.get_by_role("button", name="自由模式")
    if free.get_attribute("aria-pressed") != "true":
        free.click()


@then(parsers.re(r"引導顯示第 (?P<n>\d+) 步「(?P<name>.+)」"))
def _guide_step(page: Page, n, name):
    expect(page.locator(".ux-guide h3")).to_have_text(f"第 {n} 步：{name}")


@when(parsers.re(r"把第 (?P<n>\d+) 個畫面取名「(?P<name>.+)」"))
def _guide_name(page: Page, n, name):
    box = page.locator(".ux-guide").get_by_label(f"畫面 {n} 的名稱")
    box.fill(name)
    box.press("Tab")


@when(parsers.re(r"在引導裡加入「(?P<part>.+)」"))
def _guide_add(page: Page, part):
    page.locator(".ux-guide").get_by_role("button", name=f"加入{part}").click()


@when(parsers.re(r"把剛加入的元件文字改成「(?P<text>.+)」"))
def _guide_rename_last(page: Page, text):
    box = page.locator(".ux-guide [data-g-text]").last
    box.fill(text)
    box.press("Tab")


@when(parsers.re(r"點進度列的「(?P<name>.+)」"))
def _guide_jump(page: Page, name):
    page.locator(".ux-steps").get_by_role("button", name=re.compile(name)).click()


@then(parsers.re(r"引導問「(?P<text>.+)」"))
def _guide_asks(page: Page, text):
    expect(page.locator(".ux-g-question")).to_contain_text(text)
def _drag_above(page: Page, rows, src, dst):
    """抓住「src」那一列左邊的拖拉把手，放到「dst」那一列的上半部。"""
    source = rows.filter(has=page.locator(f'input[value="{src}"]')).locator(".ux-grip")
    target = rows.filter(has=page.locator(f'input[value="{dst}"]'))
    source.drag_to(target, target_position={"x": 20, "y": 4})


@when(parsers.re(r"在引導裡把畫面「(?P<src>.+)」拖到「(?P<dst>.+)」上面"))
def _guide_drag_screen(page: Page, src, dst):
    _drag_above(page, page.locator(".ux-guide .ux-g-item"), src, dst)


@when(parsers.re(r"在引導裡把元件「(?P<src>.+)」拖到「(?P<dst>.+)」上面"))
def _guide_drag_part(page: Page, src, dst):
    _drag_above(page, page.locator(".ux-guide .ux-g-row"), src, dst)


def _names(boxes):
    return [boxes.nth(i).input_value() for i in range(boxes.count())]


@then(parsers.re(r"引導的畫面順序是「(?P<order>.+)」"))
def _guide_screen_order(page: Page, order):
    expect(page.locator(".ux-guide .ux-g-item")).to_have_count(len(order.split("、")))
    assert _names(page.locator(".ux-guide .ux-g-item input")) == order.split("、")


@then(parsers.re(r"引導的元件順序是「(?P<order>.+)」"))
def _guide_part_order(page: Page, order):
    expect(page.locator(".ux-guide [data-g-text]")).to_have_count(len(order.split("、")))
    assert _names(page.locator(".ux-guide [data-g-text]")) == order.split("、")


@given(parsers.re(r"把「(?P<part>.+)」拖到「(?P<screen>.+)」"))
@when(parsers.re(r"把「(?P<part>.+)」拖到「(?P<screen>.+)」"))
def _drag_part(page: Page, part, screen):
    _free_mode(page)
    page.locator(".ux-palette-item", has_text=part).first.drag_to(page.get_by_test_id(f"drop-{screen}"))


@when(parsers.re(r"把「(?P<src>.+)」的按鈕連結拖到「(?P<dst>.+)」"))
def _drag_link(page: Page, src, dst):
    page.get_by_test_id(f"drop-{src}").locator(".ux-link-handle").first.drag_to(page.get_by_test_id(f"drop-{dst}"))


def _show(page: Page, tab):
    page.locator(".ux-out-tab", has_text=tab).first.click()


@then(parsers.re(r"UX 檢查顯示「(?P<text>.+)」"))
def _check_shows(page: Page, text):
    _show(page, "UX 檢查")
    expect(page.get_by_test_id("ux-checks")).to_contain_text(text)


@then(parsers.re(r"UX 檢查不再顯示「(?P<text>.+)」"))
def _check_not(page: Page, text):
    _show(page, "UX 檢查")
    expect(page.get_by_test_id("ux-checks")).not_to_contain_text(text)


@then(parsers.re(r"畫面規格包含「(?P<text>.+)」"))
def _feature_has(page: Page, text):
    page.get_by_role("button", name="畫面規格", exact=True).click()
    expect(page.get_by_test_id("ux-feature")).to_contain_text(text)


@then(parsers.re(r"文案表有「(?P<text>.+)」"))
def _copy_has(page: Page, text):
    page.get_by_role("button", name="文案表", exact=True).click()
    expect(page.get_by_test_id("ux-copy")).to_contain_text(text)


# ---------- 無障礙 ----------
IMPACT = {"嚴重": "critical", "重大": "serious"}


@pytest.fixture
def axe_results():
    return {}


@when("用無障礙檢查打開每一頁")
def _axe_all(page: Page, site_url, axe_results):
    axe = Axe()
    for name in PAGES:
        page.goto(f"{site_url}/{name}.html")
        page.wait_for_load_state("networkidle")
        axe_results[name] = axe.run(page).response["violations"]


@then(parsers.re(r"沒有「(?P<a>.+)」或「(?P<b>.+)」等級的問題"))
def _axe_none(axe_results, a, b):
    bad = {IMPACT[a], IMPACT[b]}
    found = [f"{page}：{v['help']}（{len(v['nodes'])} 處）"
             for page, vs in axe_results.items() for v in vs if v.get("impact") in bad]
    assert not found, "無障礙問題：\n" + "\n".join(found)


# ---------- 手機 ----------
PHONE = {"width": 390, "height": 844}


@pytest.fixture
def overflow():
    return {}


@when(parsers.re(r"用手機尺寸（寬 (?P<width>\d+)）打開每一頁"))
def _phone_all(page: Page, site_url, overflow, width):
    page.set_viewport_size({"width": int(width), "height": PHONE["height"]})
    for name in PAGES:
        page.goto(f"{site_url}/{name}.html")
        overflow[name] = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        overflow.setdefault("copy", {})[name] = page.evaluate(COPY_OVERLAP)


@then("每一頁的內容都沒有超出螢幕")
def _no_overflow(overflow):
    wide = {name: px for name, px in overflow.items() if name != "copy" and px > 0}
    assert not wide, f"這些頁面比手機螢幕寬（多出的 px）：{wide}"


@given(parsers.re(r"用手機尺寸打開「(?P<chapter>.+)」這一章"))
def _open_phone(page: Page, site_url, chapter):
    page.set_viewport_size(PHONE)
    page.goto(f"{site_url}/{CHAPTERS[chapter]}")


@when(parsers.re(r"點一下元件盒的「(?P<name>.+)」"))
def _tap_part(page: Page, name):
    _free_mode(page)
    page.locator(".ux-palette-items").get_by_role("button", name=name).click()


@then(parsers.re(r"看到提示「(?P<text>.+)」"))
def _see_hint(page: Page, text):
    expect(page.get_by_text(text)).to_be_visible()


# ---------- 作者 ----------
@pytest.fixture
def page_texts():
    return {}


@when("打開每一頁")
def _open_all(page: Page, site_url, page_texts):
    for name in PAGES:
        page.goto(f"{site_url}/{name}.html")
        page_texts[name] = page.locator("body").inner_text()


@then(parsers.re(r"每一頁都看得到「(?P<text>.+)」"))
def _every_page_shows(page_texts, text):
    missing = [name for name, body in page_texts.items() if text not in body]
    assert not missing, f"這些頁面看不到「{text}」：{missing}"


# ---------- 即時規格 ----------
@when(parsers.re(r"點一下畫面裡的「(?P<text>.+)」"))
def _select_part(page: Page, text):
    _free_mode(page)
    page.locator(".ux-board [data-part]", has_text=text).first.click()


@when(parsers.re(r"把文字改成「(?P<text>.+)」"))
def _change_text(page: Page, text):
    page.locator(".ux-props").get_by_label("文字").fill(text)


@then(parsers.re(r"即時規格包含「(?P<text>.+)」"))
def _live_contains(page: Page, text):
    expect(page.get_by_test_id("ux-live")).to_contain_text(text)


@when(parsers.re(r"把第 (?P<n>\d+) 個畫面的名稱打成「(?P<name>.+)」，還沒離開欄位"))
def _guide_typing(page: Page, n, name):
    box = page.locator(".ux-guide").get_by_label(f"畫面 {n} 的名稱")
    box.fill("")
    box.press_sequentially(name)
    expect(box).to_be_focused()


@then(parsers.re(r"即時規格裡「(?P<a>.+)」排在「(?P<b>.+)」前面"))
def _live_order(page: Page, a, b):
    """只看現在的規格（不算被劃掉的舊句子）。"""
    spans = page.locator("[data-testid=ux-live] > span:not(.removed)")
    expect(spans.filter(has_text=a).first).to_be_visible()
    text = "\n".join(spans.all_inner_texts())
    assert text.index(a) < text.index(b), text


@when(parsers.re(r"按「(?P<button>.+)」並確認"))
def _press_confirm(page: Page, button):
    page.once("dialog", lambda d: d.accept())
    page.get_by_role("button", name=button, exact=True).click()


@when(parsers.re(r"把功能名稱打成「(?P<name>.+)」，還沒離開欄位"))
def _title_typing(page: Page, name):
    box = page.get_by_label("功能名稱")
    box.fill("")
    box.press_sequentially(name)
    expect(box).to_be_focused()


@then("即時規格沒有劃掉的舊句子")
def _live_no_removed(page: Page):
    expect(page.locator("[data-testid=ux-live] .removed")).to_have_count(0)


@when(parsers.re(r"把第 (?P<n>\d+) 個元件的文字改成「(?P<text>.+)」後，直接按「(?P<button>.+)」"))
def _type_then_click(page: Page, n, text, button):
    """不按 Tab、不點別的地方：打完字就直接用滑鼠按按鈕。"""
    page.locator(".ux-guide [data-g-text]").nth(int(n) - 1).fill(text)
    page.locator(".ux-guide").get_by_role("button", name=button).click()


@then(parsers.re(r"引導顯示「(?P<text>.+)」"))
def _guide_shows(page: Page, text):
    expect(page.locator(".ux-guide")).to_contain_text(text)


@when(parsers.re(r"在自由模式把第 (?P<n>\d+) 個畫面的名稱打成「(?P<name>.+)」，還沒離開欄位"))
def _free_typing(page: Page, n, name):
    _free_mode(page)
    box = page.locator(".ux-screen").nth(int(n) - 1).get_by_label("畫面名稱")
    box.fill("")
    box.press_sequentially(name)
    expect(box).to_be_focused()


@then(parsers.re(r"即時規格和「(?P<tab>.+)」分頁的內容一模一樣"))
def _live_equals_feature(page: Page, tab):
    page.locator(".ux-out-tab", has_text=tab).click()
    feature = page.get_by_test_id("ux-feature").inner_text().rstrip("\n").split("\n")
    spans = page.locator("[data-testid=ux-live] > span:not(.removed)")
    shown = ["" if t == " " else t for t in spans.all_text_contents()]
    assert shown == feature


@then(parsers.re(r"即時規格把「(?P<text>.+)」標成剛改的"))
def _live_marks(page: Page, text):
    expect(page.locator("[data-testid=ux-live] .added", has_text=text).first).to_be_visible()


@then(parsers.re(r"即時規格顯示「(?P<text>.+)」"))
def _live_summary(page: Page, text):
    expect(page.locator(".ux-live-diff")).to_contain_text(text)


# ---------- 章節連貫（側欄是唯一的標準） ----------
CN_NUM = "零一二三四五六七八九十"


def _sidebar(page: Page) -> list[tuple[str, str, str]]:
    """側欄的每一項：（章號或符號, 名稱, 檔名），照側欄順序。"""
    items = []
    for link in page.get_by_role("navigation", name="章節").get_by_role("link").all():
        step = link.locator(".step").inner_text().strip()
        title = link.inner_text().strip().removeprefix(step).strip()
        items.append((step, title, link.get_attribute("href")))
    return items


def _numbered(page: Page) -> list[tuple[str, str, str]]:
    return [item for item in _sidebar(page) if item[0].isdigit()]


def _pager(page: Page, label: str):
    return page.locator("nav.pager a").filter(
        has=page.locator("small", has_text=re.compile(f"^{re.escape(label)}$")))


@pytest.fixture
def walked():
    return {}


@when(parsers.re(r"一直點「(?P<label>.+)」，直到沒有「(?P=label)」為止"))
def _walk(page: Page, walked, label):
    walked["sidebar"] = _sidebar(page)
    path = [page.url.rsplit("/", 1)[-1]]
    for _ in range(30):                      # 防止繞圈圈
        link = _pager(page, label)
        if link.count() == 0:
            break
        link.first.click()
        page.wait_for_load_state()
        path.append(page.url.rsplit("/", 1)[-1])
    walked["path"] = path


def _slice(sidebar, start, end):
    names = [title for _, title, _ in sidebar]

    def find(name):                          # 寫名稱開頭就好，例如「總覽」對到「總覽與測試方法地圖」
        hits = [i for i, title in enumerate(names) if title.startswith(name)]
        assert len(hits) == 1, f"側欄裡「{name}」對到 {len(hits)} 項：{names}"
        return hits[0]

    a, b = find(start), find(end)
    items = sidebar[a:b + 1] if a <= b else sidebar[b:a + 1][::-1]
    return [href for _, _, href in items]


def _describe(sidebar, hrefs):
    names = {href: title for _, title, href in sidebar}
    return " → ".join(names.get(h, h) for h in hrefs)


@then(parsers.re(r"經過的頁面依序是側欄從「(?P<start>.+)」(到|倒回)「(?P<end>.+)」的每一頁"))
def _walk_matches(walked, start, end):
    sidebar = walked["sidebar"]
    expected = _slice(sidebar, start, end)
    assert walked["path"] == expected, (
        f"\n應該是：{_describe(sidebar, expected)}\n實際是：{_describe(sidebar, walked['path'])}")


@when("打開側欄裡有章號的每一章")
def _open_numbered(page: Page, site_url, page_texts):
    page.goto(f"{site_url}/index.html")
    page_texts["numbered"] = _numbered(page)
    page_texts["pages"] = {}
    for name in PAGES:
        page.goto(f"{site_url}/{name}.html")
        eyebrow = page.locator("main .eyebrow")
        page_texts["pages"][f"{name}.html"] = {
            "title": page.title(),
            "eyebrow": eyebrow.first.inner_text() if eyebrow.count() else "",
            "h1": page.locator("main h1, h1").first.inner_text().strip(),
            "pager": [(a.get_attribute("href"), a.inner_text()) for a in page.locator("nav.pager a").all()],
        }


@then("分頁標題、頁首和上下章按鈕寫的章號和名稱，都跟側欄一樣")
def _numbers_agree(page_texts):
    problems = []
    for n, title, href in page_texts["numbered"]:
        info = page_texts["pages"][href]
        if not info["title"].startswith(f"第 {n} 章：{title}｜"):
            problems.append(f"{href} 的分頁標題是「{info['title']}」，應該是「第 {n} 章：{title}」")
        if not info["eyebrow"].startswith(f"第 {n} 章"):
            problems.append(f"{href} 的頁首是「{info['eyebrow']}」，應該從「第 {n} 章」開始")
        if not info["h1"].startswith(title):
            problems.append(f"{href} 的大標題是「{info['h1']}」，應該從「{title}」開始")
    by_href = {href: (n, title) for n, title, href in page_texts["numbered"]}
    for page_name, info in page_texts["pages"].items():
        for href, text in info["pager"]:
            if href in by_href:
                n, title = by_href[href]
                if f"{n}. {title}" not in text:
                    problems.append(f"{page_name} 往 {href} 的按鈕寫「{text.strip()}」，應該寫「{n}. {title}」")
    assert not problems, "\n" + "\n".join(problems)


@when("打開簡報")
def _open_deck(page: Page, site_url, page_texts):
    page.goto(f"{site_url}/index.html")
    page_texts["numbered"] = _numbered(page)
    page_texts["methods"] = page.locator("#methods + p + table tbody tr").count()
    page.goto(f"{site_url}/deck/index.html")


@then("「學習路線」那一頁列出的章號和名稱，跟側欄有章號的章一樣")
def _deck_route_items(page: Page, page_texts):
    cards = page.locator("#route .step")
    listed = [(c.locator(".n").inner_text().strip(), c.locator("h3").inner_text().strip()) for c in cards.all()]
    expected = [(n, title) for n, title, _ in page_texts["numbered"]]
    assert listed == expected, f"\n簡報列的：{listed}\n側欄的：{expected}"


@then("「學習路線」那一頁標題寫的章數，跟側欄有章號的章數一樣")
def _deck_route_count(page: Page, page_texts):
    heading = page.locator("#route h2").inner_text()
    count = len(page_texts["numbered"])
    assert f"{CN_NUM[count]}章" in heading, f"簡報標題是「{heading}」，網站有 {count} 章"


@then("簡報裡每一章的介紹頁，寫的章號和名稱都跟側欄一樣")
def _deck_chapter_slides(page: Page, page_texts):
    by_n = {n: title for n, title, _ in page_texts["numbered"]}
    problems = []
    for text in page.locator("section .eyebrow").all_inner_texts():
        m = re.match(r"第 (\d+) 章 · (.+)", text.strip())
        if m and by_n.get(m[1]) != m[2].strip():
            problems.append(f"簡報寫「{text.strip()}」，網站第 {m[1]} 章是「{by_n.get(m[1])}」")
    assert not problems, "\n" + "\n".join(problems)


@then("簡報寫的測試方法數量，跟總覽的測試方法地圖列數一樣")
def _deck_methods(page: Page, page_texts):
    said = re.findall(r"(\d+) 種測試方法", page.locator("body").text_content())   # 沒翻到的頁也要讀
    assert said, "簡報裡找不到「N 種測試方法」"
    methods = page_texts["methods"]
    assert all(int(n) == methods for n in said), f"簡報寫 {said} 種，總覽的地圖有 {methods} 列"


def _ci() -> str:
    return (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


@then("部署流程圖列出 CI 部署前要等的每一個檢查")
def _deploy_flow(page: Page):
    ci = _ci()
    needs = re.search(r"\n  deploy:\n(?:    .*\n)*?    needs: \[(.+?)\]", ci)
    assert needs, "ci.yml 的 deploy 工作找不到 needs"
    names = [re.search(rf"\n  {job.strip()}:\n    name: (.+)", ci)[1].strip() for job in needs[1].split(",")]
    flow = page.locator(".flow[aria-label='部署流程']").inner_text()
    missing = [n for n in names if n not in flow]
    assert not missing, "部署流程圖沒有列出：" + "、".join(missing)



@then("學習路線的每張卡片，章號、名稱和連結都跟側欄有章號的章一樣")
def _route_cards(page: Page):
    cards = [(c.locator("h3").inner_text().strip(), c.get_attribute("href"))
             for c in page.locator("a.stage-card").all()]
    expected = [(f"{n}. {title}", href) for n, title, href in _numbered(page)]
    assert cards == expected, f"\n總覽卡片：{cards}\n側欄：{expected}"


@then("側欄有章號的每一章，簡報裡都有一張介紹頁")
def _deck_every_chapter(page: Page, page_texts):
    have = {m[1] for t in page.locator("section .eyebrow").all_inner_texts()
            if (m := re.match(r"第 (\d+) 章 · ", t.strip()))}
    missing = [f"第 {n} 章「{title}」" for n, title, _ in page_texts["numbered"] if n not in have]
    assert not missing, "簡報裡沒有介紹頁的章：" + "、".join(missing)


@when("讀出上線後檢查要打開的頁面")
def _smoke_pages(page: Page, site_url, page_texts):
    """上線後檢查（CI 的冒煙測試）在 .github/workflows/ci.yml 裡用一行 for 列出要打開的頁面。"""
    ci = _ci()
    m = re.search(r"for page in (.+?); do", ci)
    assert m, "ci.yml 裡找不到上線後檢查的頁面清單"
    page_texts["smoke"] = m[1].split()
    page.goto(f"{site_url}/index.html")
    page_texts["sidebar"] = _sidebar(page)


@then("側欄的每一頁都在裡面")
def _smoke_covers_sidebar(page_texts):
    missing = [f"{title}（{href}）" for _, title, href in page_texts["sidebar"] if href not in page_texts["smoke"]]
    assert not missing, "上線後檢查沒有打開：" + "、".join(missing)


def _type_like_a_person(page: Page, box, text):
    """像人一樣操作：點進欄位、全選、用鍵盤打字（不用 fill，才會照實反映游標在哪裡）。"""
    box.click()
    page.keyboard.press("ControlOrMeta+A")
    page.keyboard.type(text)


@when(parsers.re(r"把第 (?P<n>\d+) 個元件的文字打成「(?P<text>.+)」後，直接點第 (?P<m>\d+) 個元件的文字欄"))
def _part_then_part(page: Page, n, text, m):
    fields = page.locator(".ux-guide [data-g-text]")
    _type_like_a_person(page, fields.nth(int(n) - 1), text)
    fields.nth(int(m) - 1).click()


@when(parsers.re(r"把功能名稱打成「(?P<name>.+)」後，直接點第 (?P<n>\d+) 個畫面的名稱"))
def _title_then_screen(page: Page, name, n):
    _type_like_a_person(page, page.get_by_label("功能名稱"), name)
    page.locator(".ux-guide").get_by_label(f"畫面 {n} 的名稱").click()


@when(parsers.re(r"在自由模式把第 (?P<n>\d+) 個畫面的名稱打成「(?P<name>.+)」後，直接點第 (?P<m>\d+) 個畫面的名稱"))
def _free_screen_then_screen(page: Page, n, name, m):
    _free_mode(page)
    screens = page.locator(".ux-screen")
    _type_like_a_person(page, screens.nth(int(n) - 1).get_by_label("畫面名稱"), name)
    screens.nth(int(m) - 1).get_by_label("畫面名稱").click()


@when(parsers.re(r"把裡面的字清掉，打「(?P<text>.+)」"))
def _clear_and_type(page: Page, text):
    """只用鍵盤，不重新點欄位：游標如果被搶走，打的字就會不見。"""
    page.keyboard.press("ControlOrMeta+A")
    page.keyboard.press("Backspace")
    page.keyboard.type(text)


@then(parsers.re(r"第 (?P<n>\d+) 個元件的文字是「(?P<text>.+)」"))
def _part_text_is(page: Page, n, text):
    expect(page.locator(".ux-guide [data-g-text]").nth(int(n) - 1)).to_have_value(text)


# 複製按鈕的下緣，比程式碼文字開始的位置（區塊上緣＋上方留白）還低多少 px；0 代表沒有蓋到
COPY_OVERLAP = """[...document.querySelectorAll('.code')].map((box) => {
  const btn = box.querySelector('.copy'), pre = box.querySelector('pre');
  if (!btn || !pre) return 0;
  const textTop = pre.getBoundingClientRect().top + parseFloat(getComputedStyle(pre).paddingTop);
  return Math.max(0, Math.ceil(btn.getBoundingClientRect().bottom - textTop));
}).filter((px) => px > 0)"""


@then("每一頁的複製按鈕都不會蓋住程式碼")
def _copy_clear(overflow):
    covered = {name: px for name, px in overflow["copy"].items() if px}
    assert not covered, f"這些頁面的複製按鈕蓋住了程式碼（蓋住的 px）：{covered}"


@when("勾一個這一章的檢查清單")
def _check_one(page: Page):
    page.locator(".checklist[data-key] input[type=checkbox]").first.check()


@then("目錄按鈕標示為打開")
def _menu_open(page: Page):
    expect(page.locator(".sidebar nav")).to_be_visible()
    expect(page.get_by_role("button", name="目錄")).to_have_attribute("aria-expanded", "true")


@given("這個瀏覽器不能用剪貼簿")
def _no_clipboard(page: Page):
    page.add_init_script(
        "Object.defineProperty(navigator, 'clipboard', {value: {writeText: () => Promise.reject(new Error('不允許'))}})"
    )


@when(parsers.re(r"按第一個程式碼區塊的「(?P<name>.+)」"))
def _press_copy(page: Page, name):
    page.locator(".code").first.get_by_role("button", name=name).click()


@then("那段程式碼已經被選取")
def _code_selected(page: Page):
    code = page.locator(".code pre").first.inner_text()
    page.wait_for_function("window.getSelection().toString().length > 0")
    assert page.evaluate("window.getSelection().toString()").strip() == code.strip()


# ---------- 設計工作台：筆記模式 ----------
NOTE = ".ux-note"


@given(parsers.re(r"切到「(?P<mode>.+)」"))
def _switch_mode(page: Page, mode):
    page.locator(".ux-mode").get_by_role("button", name=mode).click()


@when(parsers.re(r"加一個欄位「(?P<name>.+)」"))
def _note_add_field(page: Page, name):
    page.locator(NOTE).get_by_label("新欄位名稱").fill(name)
    page.locator(NOTE).get_by_role("button", name="加入欄位").click()


@then(parsers.re(r"欄位「(?P<name>.+)」的類型是「(?P<kind>.+)」"))
def _note_field_kind(page: Page, name, kind):
    expect(page.locator(NOTE).get_by_label(f"「{name}」的類型").locator("option:checked")).to_have_text(kind)


@then(parsers.re(r"檢查清單沒有「(?P<text>.+)」"))
def _note_checks_lack(page: Page, text):
    expect(page.get_by_test_id("ux-note-checks")).not_to_contain_text(text)


@when(parsers.re(r"刪掉檢查「(?P<text>.+)」"))
def _note_remove_check(page: Page, text):
    page.get_by_test_id("ux-note-checks").get_by_role("button", name=f"刪除檢查「{text}」").click()


@then(parsers.re(r"拿掉的狀況有「(?P<text>.+)」"))
def _note_removed_has(page: Page, text):
    expect(page.get_by_test_id("ux-note-removed")).to_contain_text(text)


@when(parsers.re(r"把「(?P<text>.+)」放回檢查"))
def _note_restore(page: Page, text):
    page.get_by_test_id("ux-note-removed").get_by_role("button", name=f"放回檢查：{text}").click()


@when(parsers.re(r"自己加一個狀況：欄位「(?P<field>.*)」、狀況「(?P<name>.+)」、輸入「(?P<bad>.*)」、提示「(?P<msg>.+)」"))
def _note_add_own(page: Page, field, name, bad, msg):
    note = page.locator(NOTE)
    note.get_by_label("新狀況的欄位").select_option(field)
    note.get_by_label("新狀況的名稱").fill(name)
    note.get_by_label("會踩到的輸入").fill(bad)
    note.get_by_label("要給使用者的提示").fill(msg)
    note.get_by_role("button", name="加入狀況").click()


@when(parsers.re(r"把檢查「(?P<text>.+)」上移到第 1 項"))
def _note_check_to_top(page: Page, text):
    checks = page.get_by_test_id("ux-note-checks")
    up = checks.get_by_role("button", name=f"上移檢查「{text}」")
    while not up.is_disabled():
        up.click()
    expect(checks.locator(".ux-n-check").first).to_contain_text(text)


@when(parsers.re(r"刪掉欄位「(?P<name>.+)」"))
def _note_delete_field(page: Page, name):
    page.locator(NOTE).get_by_role("button", name=f"刪除欄位「{name}」").click()


@then(parsers.re(r"即時規格不包含「(?P<text>.+)」"))
def _live_lacks(page: Page, text):
    expect(page.locator("[data-testid=ux-live] > span:not(.removed)").filter(has_text=text)).to_have_count(0)


@when("下載設計檔後按「清空」，再匯入剛剛的設計檔")
def _download_clear_import(page: Page, tmp_path):
    with page.expect_download() as info:
        page.get_by_role("button", name="下載設計檔", exact=True).first.click()
    saved = tmp_path / "設計.json"
    info.value.save_as(saved)
    page.once("dialog", lambda d: d.accept())
    page.get_by_role("button", name="清空", exact=True).click()
    page.locator(".ux-root input[type=file]").set_input_files(saved)


@then(parsers.re(r"還有欄位「(?P<name>.+)」"))
def _note_has_field(page: Page, name):
    expect(page.locator(NOTE).get_by_label(f"「{name}」的類型")).to_have_count(1)


@then(parsers.re(r"檢查清單有「(?P<text>.+)」"))
def _note_checks_has(page: Page, text):
    expect(page.get_by_test_id("ux-note-checks")).to_contain_text(text)


# ---------- 筆記模式：試跑與流程圖 ----------
@when(parsers.re(r"試跑時在「(?P<field>.+)」填「(?P<value>.*)」"))
def _trial_fill(page: Page, field, value):
    page.locator(NOTE).get_by_label(f"試跑：{field}").fill(value)


@then(parsers.re(r"試跑的「(?P<field>.+)」空格顯示範例「(?P<text>.+)」"))
def _trial_placeholder(page: Page, field, text):
    expect(page.locator(NOTE).get_by_label(f"試跑：{field}")).to_have_attribute("placeholder", text)


@then(parsers.re(r"流程停在「(?P<text>.+)」"))
def _flow_stopped(page: Page, text):
    stopped = page.get_by_test_id("ux-flow-checks").locator("[data-state=bad]")
    expect(stopped).to_have_count(1)
    expect(stopped).to_contain_text(text)


@then(parsers.re(r"被擋下的提示是「(?P<text>.+)」"))
def _flow_blocked(page: Page, text):
    expect(page.get_by_test_id("ux-flow-blocked")).to_contain_text(f"「{text}」")


@then("這筆沒有存檔")
def _flow_not_saved(page: Page):
    expect(page.get_by_test_id("ux-flow-saved")).to_have_attribute("data-state", "skip")


@then("這筆有存檔")
def _flow_saved(page: Page):
    expect(page.get_by_test_id("ux-flow-saved")).to_have_attribute("data-state", "ok")


@then(parsers.re(r"走的路線顯示「(?P<text>.+)」"))
def _flow_path(page: Page, text):
    expect(page.get_by_test_id("ux-flow-path")).to_contain_text(text)


@then(parsers.re(r"即時規格標出「(?P<text>.+)」"))
def _live_trial(page: Page, text):
    expect(page.locator("[data-testid=ux-live] .trial").first).to_have_text(re.compile(re.escape(text)))


# ---------- 即時規格的寬度（寬螢幕上左右並排時才有分隔線） ----------
WIDE = {"width": 1600, "height": 900}
RESIZER = "調整即時規格的寬度"


def _side_width(page: Page) -> float:
    return page.locator(".ux-side").bounding_box()["width"]


@pytest.fixture
def widths():
    return {}


@given(parsers.re(r"用寬螢幕打開「(?P<chapter>.+)」這一章"))
def _open_wide(page: Page, site_url, chapter, widths):
    page.set_viewport_size(WIDE)
    page.goto(f"{site_url}/{CHAPTERS[chapter]}")
    widths["start"] = _side_width(page)


@when(parsers.re(r"把即時規格左邊的分隔線往(?P<way>左|右)拖 (?P<n>\d+) 像素"))
def _drag_resizer(page: Page, way, n):
    handle = page.get_by_role("separator", name=RESIZER)
    handle.scroll_into_view_if_needed()          # 滑鼠只按得到畫面裡看得到的地方
    box = handle.bounding_box()
    x, y = box["x"] + box["width"] / 2, max(box["y"], 0) + 20
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + (-1 if way == "左" else 1) * int(n), y, steps=10)
    page.mouse.up()


@when("用 Tab 移到即時規格左邊的分隔線")
def _tab_to_resizer(page: Page):
    handle = page.get_by_role("separator", name=RESIZER)
    for _ in range(200):
        page.keyboard.press("Tab")
        if handle.evaluate("el => el === document.activeElement"):
            return
    raise AssertionError("一直按 Tab 都移不到分隔線")


@when(parsers.re(r"按鍵盤的「(?P<key>.+)」(?P<n>\d+) 次"))
def _press_keys(page: Page, key, n):
    name = {"←": "ArrowLeft", "→": "ArrowRight"}.get(key, key)
    for _ in range(int(n)):
        page.keyboard.press(name)


@then(parsers.re(r"即時規格比原本寬 (?P<n>-?\d+) 像素"))
def _wider_by(page: Page, widths, n):
    assert abs(_side_width(page) - widths["start"] - int(n)) <= 1, \
        f"原本 {widths['start']}，現在 {_side_width(page)}，應該寬 {n}"


@then(parsers.re(r"即時規格的寬度是 (?P<n>\d+) 像素"))
def _width_is(page: Page, n):
    assert abs(_side_width(page) - int(n)) <= 1, f"即時規格的寬度是 {_side_width(page)}，應該是 {n}"
    handle = page.get_by_role("separator", name=RESIZER)
    assert handle.get_attribute("aria-valuenow") == n, "分隔線的 aria-valuenow 要跟寬度一樣，讀螢幕的人才知道"
