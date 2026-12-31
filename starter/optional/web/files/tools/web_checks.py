"""用真的瀏覽器檢查網頁畫面，結果存進 web-results/，再交給中文報表。

用法（第一次先執行 uv run --group e2e playwright install chromium；本機和 CI 是同一個指令）：
    uv run --group dev --group e2e python tools/web_checks.py

做兩件事：
1. 照 tools/web_checks.toml 打開網站，每一頁用電腦和手機的寬度各看一次。
2. 照 specs/畫面*.feature 操作：執行 tests/e2e/ 的步驟，網址放在環境變數 SITE_URL。

要先登入才看得到的頁面：寫一個 tests/e2e/prepare.py，裡面放 prepare(page, url)，用假的測試帳號登入。
瀏覽器只連得到這次打開的網站：想連到外部網站、或這台電腦的其他服務，都攔下來，只列出來。中途出錯就沒有結果檔，等於沒跑完，會被擋下。
每次執行會先清空 web-results/，不要把自己的檔案放在裡面。
"""
import fnmatch
import http.client
import importlib.util
import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path
from urllib.parse import unquote, urlsplit

from clean_error import clean, one_line

CONFIG = Path("tools/web_checks.toml")
OUT = Path("web-results")
RESULT = OUT / "web.json"
WIDTHS = {"電腦": 1280, "手機": 375}
IMPACT = {"critical": "重大", "serious": "嚴重", "moderate": "中等", "minor": "輕微"}
# 一定不是網頁的檔案；其他的（包含名稱裡有點的頁面，例如 /v1.2）都當成網頁
FILES = set(".pdf .csv .xls .xlsx .doc .docx .ppt .pptx .zip .txt .json .xml .ics .png .jpg .jpeg .gif .webp .svg .ico "
            ".mp3 .mp4 .webm .css .js .mjs .map .woff .woff2 .ttf .apk .exe".split())
# axe 的說明是英文，常見的幾種先換成白話；其他照原文
PLAIN = {
    "label": "輸入框沒有名稱", "select-name": "下拉選單沒有名稱", "button-name": "按鈕沒有名稱",
    "link-name": "連結沒有文字", "image-alt": "圖片沒有文字說明", "color-contrast": "文字和背景的顏色太接近",
    "html-has-lang": "網頁沒有寫是什麼語言", "document-title": "網頁沒有標題",
    "scrollable-region-focusable": "會捲動的區域沒辦法用鍵盤捲",
}


# ── 判斷（不用瀏覽器，specs 直接檢查這一段） ──

def tidy(path: str) -> str:
    """同一頁的不同寫法算同一頁：/orders、/orders/、/orders?page=2；/index.html 就是 /。"""
    path = "/" + path if not path.startswith(("/", "http://", "https://")) else path
    path = re.sub(r"(^|/)index\.html?$", r"\1", unquote(urlsplit(path).path)) or "/"
    return path.rstrip("/") or "/"


def is_page(path: str) -> bool:
    """看起來是網頁，不是檔案（例如 .pdf、.csv）。"""
    return Path(tidy(path)).suffix.lower() not in FILES


def quote(text: str) -> str:
    """網頁上的字用程式碼的樣子顯示：不會變成排版符號，也不會通知到別人（@）。"""
    return "`" + " ".join(text.split()).replace("`", "'") + "`"


def place(url: str) -> str:
    """連到哪裡：外部網站寫名稱；這台電腦的其他服務要連埠號一起寫，才知道是哪一個。"""
    parts = urlsplit(url)
    host = parts.hostname or url
    if re.fullmatch(r"(.+\.)?localhost|::1|127(\.\d+){3}", host):
        return f"這台電腦的其他服務 {quote(host + (f':{parts.port}' if parts.port else ''))}"
    return f"外部網站 {quote(host)}"


def own_file(url: str) -> str | None:
    """網頁寫的是自己電腦裡的檔案（C:\\…、file:///…）時，回傳檔名。資料夾常有使用者的名字，不可以寫進報表。"""
    if not re.match(r"(file|[a-z]):", url, re.I):
        return None
    return re.split(r"[\\/]", unquote(url).split("?")[0].rstrip("\\/"))[-1]


def message(text: str) -> str:
    """錯誤原文：先遮住金鑰、拿掉電腦上的資料夾位置，再顯示。"""
    return quote(one_line(text)) if text.strip() else "（沒有說明）"


def page_problems(seen: dict) -> tuple[list[str], list[str]]:
    """一頁在一種寬度看到的事：回傳（要擋下的, 只列出來的）。"""
    if seen.get("away"):
        return [f"被帶到{place(seen['away'])}，沒有檢查到"], []
    status = seen.get("status")
    if not status or status >= 400:
        return ["打不開" + (f"（錯誤代號 {status}）" if status else f"：{message(seen.get('failure', ''))}")], []
    if tidy(seen["final"]) != tidy(seen["path"]):
        return [f"被帶到 {quote(tidy(seen['final']))}，沒有檢查到。要先登入的話，在 tests/e2e/prepare.py 登入；"
                "本來就會換頁的話，清單改成換過去的那一頁"], []
    bad = ["整頁是空白的"] if seen.get("blank") else []
    bad += [f"找不到檔案 {quote(name)}" for name in seen.get("missing", [])]
    bad += [f"找不到檔案 {quote(name)}（網站回的是網頁，不是檔案）" for name in seen.get("swapped", [])]
    bad += [f"找不到檔案 {quote(own_file(url) or '')}（網頁寫的是自己電腦裡的位置，別人看不到。"
            "請放進專案，改寫網站裡的路徑）" for url in seen.get("own", [])]
    bad += [f"圖片沒有顯示出來 {quote(name)}（檔案是空的、壞掉，或內容不是圖片）" for name in seen.get("broken", [])]
    bad += [f"網頁的程式執行時出錯：{message(text)}" for text in seen.get("errors", [])]
    if seen.get("tiny"):
        bad.append("沒有手機設定（viewport），手機上會把整頁縮小、字變得很小")
    elif seen.get("wide"):
        device = "手機" if seen.get("width") == WIDTHS["手機"] else "電腦"
        bad.append(f"{device}寬度要左右滑才看得完整頁")
    places = dict.fromkeys(place(url) for url in seen.get("outside", []))
    notes = [f"想連到{where}，檢查時沒有真的連" for where in places]
    notes += [f"打開時向 {quote(name)} 要資料沒有成功" for name in seen.get("failed", [])]
    for issue in seen.get("axe", []):
        text = f"無障礙問題（{IMPACT.get(issue['impact'], issue['impact'])}）：{issue['text']}"
        # 沒有寫等級的，當成嚴重的處理
        (notes if issue["impact"] in ("moderate", "minor") else bad).append(text)
    return bad, notes


def judge(seen: list[dict], config: dict, expected: dict, ran: list[dict]) -> dict:
    """整理成報表要的內容。

    seen：每一頁每種寬度看到的事；expected：{規格檔: {場景: 應該跑幾次}}；ran：實際跑過的場景和結果。
    """
    problems, notes = [], []
    seen = [{**one, "path": tidy(one["path"])} for one in seen]

    def add(where: list, page: str, text: str) -> None:
        if {"where": page, "text": text} not in where:
            where.append({"where": page, "text": text})

    for one in seen:
        bad, light = page_problems(one)
        for text in bad:
            add(problems, one["path"], text)
        for text in light:
            add(notes, one["path"], text)
    listed = {tidy(p) for p in config.get("pages", [])}
    skips = config.get("skip", [])
    for one in seen:
        for link in one.get("links", []):
            page = tidy(link)
            if page in listed or not is_page(link):
                continue
            if any(fnmatch.fnmatchcase(page, tidy(s["path"])) for s in skips):
                continue
            add(problems, page, f"沒有列入檢查（從 {quote(one['path'])} 點得到）。請加進 tools/web_checks.toml")
    for skip in skips:
        add(notes, skip["path"], f"你同意不檢查：{skip.get('reason') or '（沒有寫原因）'}")

    scenes, total = [], 0
    for feature, names in expected.items():
        for name, times in names.items():
            total += times
            mine = [r for r in ran if r["feature"] == feature and r["scenario"] == name]
            for result in mine:
                if result["outcome"] == "skipped":
                    scenes.append({"where": name, "text": "被跳過，沒有真的檢查"})
                elif result["outcome"] != "passed":
                    scenes.append({"where": name, "text": f"沒通過：{message(result.get('error', ''))}"})
            if len(mine) < times:
                scenes.append({"where": name, "text": f"沒有執行（應該 {times} 次，實際 {len(mine)} 次）。"
                               "同一份規格裡有兩個場景同名時，也會這樣，請改成不同的名稱"})
    return {"pages": sorted({one["path"] for one in seen}), "problems": problems, "notes": notes,
            "features": len(expected), "scenarios": total, "scenario_problems": scenes}


# ── 打開網站 ──

def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Site:
    """照清單的指令打開網站，用完連同它叫起來的程式一起關掉。"""

    def __init__(self, command: str):
        port = free_port()
        self.url = f"http://127.0.0.1:{port}"
        args = [a.replace("{port}", str(port)) for a in shlex.split(command)]
        if args[0] in ("python", "python3"):
            args[0] = sys.executable
        args[0] = shutil.which(args[0]) or args[0]
        # 紀錄裡可能有不該公開的內容，不放進會上傳的 web-results/
        self.log = Path(tempfile.mkdtemp(prefix="web-checks-")) / "server.log"
        with self.log.open("wb") as log:
            self.process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                            env=dict(os.environ, PYTHONUTF8="1"), start_new_session=os.name != "nt")

    def wait(self, seconds: int = 60) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.process.poll() is not None:
                break
            connection = http.client.HTTPConnection(self.url.removeprefix("http://"), timeout=5)
            try:
                connection.request("GET", "/")
                connection.getresponse()             # 有回應就是開好了；是不是錯誤頁由後面判斷
                return
            except (OSError, http.client.HTTPException):
                time.sleep(0.2)
            finally:
                connection.close()
        raise RuntimeError(f"網站打不開。紀錄：\n{self.log.read_text(encoding='utf-8', errors='replace')[-2000:]}")

    def close(self) -> None:
        if self.process.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.process.pid)], capture_output=True)
            else:
                os.killpg(self.process.pid, signal.SIGKILL)
        self.process.wait(timeout=30)
        shutil.rmtree(self.log.parent, ignore_errors=True)


# ── 看每一頁 ──

def only(url: str) -> dict:
    """瀏覽器只連得到這次打開的網站：其他的路都指到一個不存在的地方，換頁、即時連線也出不去。

    proxy 的 bypass 不能寫埠號（步驟裡的 page.request 會看不懂），所以埠號用瀏覽器的參數寫。
    tests/e2e/conftest.py 有同樣的設定，要一起改。
    """
    return {"proxy": {"server": "http://127.0.0.1:9", "bypass": "127.0.0.1"},
            "args": [f"--proxy-bypass-list=<-loopback>;{url.removeprefix('http://')}"]}


def phone(width: int) -> dict:
    """手機寬度就當成手機打開：漏寫手機設定的網頁，真的手機會把整頁縮小，只縮視窗看不出來。"""
    mobile = width == WIDTHS["手機"]
    return {"viewport": {"width": width, "height": 800 if mobile else 900}, "is_mobile": mobile, "has_touch": mobile}


SCROLL = """async () => {
    // 「捲到才載入」的圖片，不會自己載入就查不到有沒有壞：先改成馬上載入，再往下捲，讓用程式載入的也出現。
    // 除了整頁，頁面裡自己會捲的區域也要捲。用 instant：網頁設了平滑捲動時，才不會還沒動就以為到底了
    const wait = (ms) => new Promise((done) => setTimeout(done, ms));
    const load = () => document.querySelectorAll('img[loading="lazy"]').forEach((i) => { i.loading = "eager"; });
    const before = [...document.querySelectorAll("*")].map((e) => [e, e.scrollTop, e.scrollLeft]);
    const down = async (area) => {
        area.scrollTo({ top: 0, behavior: "instant" });
        for (let i = 0; i < 40; i++) {                  // 一直長出新內容的，最多捲 40 次
            load();
            const from = area.scrollTop;
            const step = () => area.scrollBy({ top: area.clientHeight * 0.8, behavior: "instant" });
            step();
            await wait(50);
            if (area.scrollTop !== from) continue;
            await wait(300);                            // 到底了：等一下，看會不會長出新內容
            step();
            if (area.scrollTop === from) break;
        }
    };
    const page = document.scrollingElement || document.documentElement;
    await down(page);
    const areas = [...document.querySelectorAll("*")].filter((e) => e !== page && e.scrollHeight > e.clientHeight + 1
        && e.clientHeight > 0 && /auto|scroll/.test(getComputedStyle(e).overflowY)).slice(0, 20);
    for (const area of areas) {
        area.scrollIntoView({ block: "center", behavior: "instant" });
        await down(area);
    }
    load();
    await Promise.race([
        Promise.all([...document.images].filter((i) => !i.complete).map((i) => new Promise((done) => {
            i.addEventListener("load", done); i.addEventListener("error", done); }))),
        wait(5000)]);
    for (const [e, top, left] of before) {              // 捲回打開時的樣子，後面的檢查和截圖才準
        if (e.scrollTop !== top || e.scrollLeft !== left) e.scrollTo({ top, left, behavior: "instant" });
    }
}"""
# 載入完了、卻沒有顯示出來的圖片
BROKEN = """async () => (await Promise.all([...document.images]
    .filter((i) => i.complete && !i.naturalWidth && i.getAttribute("src") !== "" && (i.currentSrc || i.src))
    .map((i) => Promise.race([i.decode().then(() => "", () => i.currentSrc || i.src),
        new Promise((done) => setTimeout(() => done(""), 2000))])))).filter(Boolean)"""
FACTS = """() => ({
    width: document.documentElement.clientWidth,
    wide: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
    blank: !document.body || (!document.body.innerText.trim()
           && !document.body.querySelector("img, svg, canvas, video, input, button, select, textarea, iframe")),
    links: [...document.querySelectorAll("a[href]:not([download])")].map((a) => a.href)})"""


def look(browser, url: str, path: str, width: int, state: dict | None) -> tuple[dict, bytes | None]:
    """用一種寬度打開一頁，回傳（看到的事, 截圖）。"""
    from axe_playwright_python.sync_playwright import Axe

    seen = {"path": path, "width": width, "status": None, "final": path, "missing": [], "failed": [],
            "errors": [], "outside": [], "swapped": [], "own": [], "broken": []}
    fine = set()                                # 沒有顯示出來，但不是圖片壞了：轉到外部網站、網站說沒有內容

    def add(key: str, value: str) -> None:
        if value not in seen[key]:
            seen[key].append(value)

    def request(r) -> None:
        if not r.url.startswith((url + "/", "data:", "blob:")):
            if own_file(r.url):
                add("own", r.url)
                return
            add("outside", r.url)
            first = r
            while first.redirected_from:
                first = first.redirected_from
            fine.add(first.url)
            if r.is_navigation_request() and r.frame == page.main_frame:
                seen["away"] = r.url

    def settle() -> None:
        try:
            page.wait_for_load_state("networkidle", timeout=3_000)
        except Exception:  # noqa: BLE001, S110 — 一直有連線的頁面（例如即時更新）等不到，照樣往下檢查
            pass

    def response(r) -> None:
        where = urlsplit(r.url).path
        kind = r.request.resource_type
        if r.status == 204:
            fine.add(r.url)
        # 有些網站找不到檔案時不說找不到，而是回首頁。占位用的 src="#" 是網頁自己的網址，不算
        if (r.status < 400 and kind in ("image", "stylesheet", "script", "font") and where != urlsplit(page.url).path
                and r.headers.get("content-type", "").startswith("text/html")):
            add("swapped", where)
        if r.status < 400 or kind == "document" or where == "/favicon.ico":
            return
        # 圖片、樣式、程式檔找不到，畫面一定壞；向網站要資料沒成功，有可能是正常的（例如查無資料），只列出來
        add("failed" if kind in ("fetch", "xhr") else "missing", where)

    context = browser.new_context(**phone(width), storage_state=state, locale="zh-TW")
    try:
        page = context.new_page()
        page.on("request", request)
        page.on("websocket", lambda s: None if s.url.startswith(url.replace("http", "ws", 1) + "/")
                else add("outside", s.url))
        page.on("response", response)
        page.on("pageerror", lambda e: add("errors", (str(e).splitlines() or [""])[0]))
        page.on("dialog", lambda d: d.dismiss())
        try:
            answer = page.goto(url + "/" + path.lstrip("/"), wait_until="load", timeout=30_000)
        except Exception as e:  # noqa: BLE001 — 連不上、太久沒回應都算打不開
            seen["failure"] = str(e).splitlines()[0]
            return seen, None
        settle()
        if seen.get("away"):
            return seen, None
        seen["status"] = answer.status if answer else 200
        seen["final"] = page.url.removeprefix(url)
        try:
            page.evaluate(SCROLL)
            settle()
            facts = page.evaluate(FACTS)
            for image in page.evaluate(BROKEN):
                name = urlsplit(image).path     # 直接寫在網頁裡的圖片（data:）常拿來占位，不檢查
                mine = image.startswith(url + "/") and image.split("#")[0] != page.url.split("#")[0]
                if mine and image not in fine and name not in seen["missing"] + seen["swapped"]:
                    add("broken", name)
            for _ in range(4):                  # 淡入的動畫播到一半，字是半透明的：等一下再看，還是太淡才算
                found = Axe().run(page).response["violations"]
                if not any(v["id"] == "color-contrast" for v in found):
                    break
                page.wait_for_timeout(1_000)
            picture = page.screenshot(full_page=False)
        except Exception as e:  # noqa: BLE001 — 例如一直自動重新整理的頁面
            seen.update(status=None, interrupted=True,
                        failure=f"檢查到一半網頁變了，沒辦法檢查：{str(e).splitlines()[0]}")
            return seen, None
        seen.update(wide=facts["wide"], blank=facts["blank"],
                    tiny=width == WIDTHS["手機"] and facts["width"] > width + 1,
                    links=[link.removeprefix(url) for link in facts["links"] if link.startswith(url + "/")])
        for v in found:
            first = " ".join(map(str, v["nodes"][0]["target"]))[:100]
            text = f"{PLAIN.get(v['id'], v['help'])}（{len(v['nodes'])} 個地方，例如 {quote(first)}）"
            seen.setdefault("axe", []).append({"impact": v.get("impact"), "text": text})
        return seen, picture
    finally:
        context.close()


def login(browser, url: str) -> dict | None:
    """有 tests/e2e/prepare.py 時先執行它（例如登入），之後每一頁都帶著登入的狀態。"""
    file = Path("tests/e2e/prepare.py")
    if not file.is_file():
        return None
    spec = importlib.util.spec_from_file_location("prepare", file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    context = browser.new_context(locale="zh-TW")
    try:
        page = context.new_page()
        module.prepare(page, url)            # 外部的登入（例如 Google）連不出去，要用測試專用的登入
        return context.storage_state()
    finally:
        context.close()


def look_all(url: str, pages: list[str]) -> list[dict]:
    from playwright.sync_api import sync_playwright

    seen = []
    with sync_playwright() as p:
        browser = p.chromium.launch(**only(url))
        try:
            state = login(browser, url)
            for number, path in enumerate(pages, 1):
                for name, width in WIDTHS.items():
                    for _ in range(3):              # 會自動重新整理的頁面，檢查到一半可能被打斷：重試兩次
                        one, picture = look(browser, url, path, width, state)
                        if not one.get("interrupted"):
                            break
                    seen.append(one)
                    bad = page_problems(one)[0]
                    print(f"{'❌' if bad else '✅'} {path}（{name}）")
                    if bad and picture:
                        shots = OUT / "pages"
                        shots.mkdir(exist_ok=True)
                        file = re.sub(r"[^0-9A-Za-z]+", "-", path).strip("-") or "page"
                        (shots / f"{number:02}-{file}-{width}.png").write_bytes(picture)
        finally:
            browser.close()
    return seen


# ── 照畫面規格操作 ──

# 自己記錄每個場景的結果：一般的結果檔（cucumber.json）會把「沒接上的句子」和「被跳過」寫成通過
RECORDER = '''import json, os
import pytest
from pytest_bdd.scenario import scenario_wrapper_template_registry as registry

found = []


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    report = (yield).get_result()
    template = registry.get(getattr(item, "obj", None))
    if template is None:
        return
    if report.when == "call" or report.outcome != "passed":
        if report.when != "call" and any(f["id"] == item.nodeid and f["outcome"] != "passed" for f in found):
            return
        found[:] = [f for f in found if f["id"] != item.nodeid]
        error = str(call.excinfo.value).strip().splitlines() if call.excinfo else []
        outcome = "skipped" if hasattr(report, "wasxfail") else report.outcome
        found.append({"id": item.nodeid, "feature": template.feature.filename, "scenario": template.name,
                      "outcome": outcome, "error": error[0][:300] if error else ""})


def pytest_sessionfinish(session):
    with open(os.environ["WEB_CHECKS_RECORD"], "w", encoding="utf-8") as out:
        json.dump(found, out)
'''


def expected_scenarios() -> dict:
    """specs/畫面*.feature 裡每個場景應該跑幾次（場景大綱照例子的列數）。"""
    from gherkin.parser import Parser

    result = {}
    for file in sorted(Path("specs").glob("畫面*.feature")):
        document = Parser().parse(file.read_text(encoding="utf-8"))
        names: dict[str, int] = {}
        children = (document.get("feature") or {}).get("children", [])
        children = [c for child in children for c in (child["rule"]["children"] if "rule" in child else [child])]
        for scenario in [c["scenario"] for c in children if "scenario" in c]:
            tables = scenario.get("examples", [])
            times = sum(len(t.get("tableBody", [])) for t in tables) if tables else 1
            names[scenario["name"]] = names.get(scenario["name"], 0) + times
        result[file.as_posix()] = names
    return result


def run_scenarios(url: str) -> list[dict]:
    with tempfile.TemporaryDirectory() as temp:
        (Path(temp) / "_web_checks_recorder.py").write_text(RECORDER, encoding="utf-8")
        record = Path(temp) / "record.json"
        paths = os.pathsep.join(p for p in (temp, os.environ.get("PYTHONPATH", "")) if p)
        env = dict(os.environ, SITE_URL=url, WEB_CHECKS_RECORD=str(record), PYTHONPATH=paths)
        code = subprocess.run([sys.executable, "-m", "pytest", "tests/e2e", "-p", "_web_checks_recorder",
                               "-p", "no:cacheprovider", "--screenshot=only-on-failure",
                               f"--output={OUT / 'scenarios'}"], env=env).returncode
        if code not in (0, 1, 5) or not record.is_file():        # 5：沒有收集到測試，由「沒有執行」列出來
            raise RuntimeError(f"畫面規格沒有執行成功（pytest 結束碼 {code}）")
        ran = json.loads(record.read_text(encoding="utf-8"))
    root = Path.cwd().resolve()
    for one in ran:
        one["feature"] = Path(os.path.relpath(Path(one["feature"]).resolve(), root)).as_posix()
    # 不屬於畫面規格的測試沒過，也不可以當成沒事
    if code == 1 and all(r["outcome"] == "passed" for r in ran):
        raise RuntimeError("tests/e2e/ 裡有測試沒通過，但不是畫面規格的場景")
    return ran


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):     # Windows 導出輸出時預設不是 UTF-8
        sys.stdout.reconfigure(encoding="utf-8")
    shutil.rmtree(OUT, ignore_errors=True)
    RESULT.unlink(missing_ok=True)             # 資料夾刪不掉時，至少不可以留下舊的結果
    OUT.mkdir(exist_ok=True)
    try:
        config = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
        expected = expected_scenarios()
        site = Site(config["command"])
        try:
            site.wait()
            seen = look_all(site.url, config.get("pages", []))
            ran = run_scenarios(site.url) if expected else []
        finally:
            site.close()
        result = judge(seen, config, expected, ran)
    except Exception as e:  # noqa: BLE001 — 任何原因沒跑完，都不留下結果檔，由報表擋下
        print(f"❌ 網頁畫面檢查沒有跑完：{type(e).__name__}：{clean(str(e))}")
        if "playwright install" in str(e):
            print("這台電腦還沒有裝瀏覽器，先執行 uv run --group e2e playwright install chromium。")
        return 2
    RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    bad = result["problems"] + result["scenario_problems"]
    for one in bad:
        print(f"❌ {one['where']}：{one['text']}")
    print(f"檢查了 {len(result['pages'])} 頁、{result['scenarios']} 個畫面場景，有 {len(bad)} 個問題。截圖在 {OUT}/")
    return 1 if bad or not result["pages"] else 0


if __name__ == "__main__":
    sys.exit(main())
