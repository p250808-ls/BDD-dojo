"""試跑選配的網頁畫面檢查：真的開瀏覽器，不用假的結果。

用法（在任何資料夾都可以，不會動到這個 repo）：
    uv run --no-project python starter/optional/web/try_kit.py

做法：在暫存資料夾做一個新專案（起手包＋選配），先確認全部通過；再一次弄壞一個地方，
確認報表真的擋下，而且寫出是哪一種問題；最後試幾種正常的用法，確認不會誤擋。
有一種不對，就以結束碼 1 結束。
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
STARTER = HERE.parents[1] / "project"
OK = "這一關全部通過"
HOME, NEW, SCRIPT = "web/demo/index.html", "web/demo/new.html", "web/demo/demo.js"
SPEC, STEPS, LIST = "specs/畫面.feature", "tests/e2e/test_規格_畫面.py", "tools/web_checks.toml"
EMPTY = "<p>目前沒有訂單。</p>"
PAGE = ('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><title>示範</title>'
        '<meta name="viewport" content="width=device-width, initial-scale=1"></head>'
        '<body><main>%s</main></body></html>\n')
LINK = "<p><a href=\"%s\">連結</a></p>"
SCENE = "\n  場景: 多一個\n    假設 在「新增訂單」畫面\n    那麼 %s\n"
# 要先登入才看得到訂單的小網站
LOGIN_PAGE = (PAGE % "<h1>訂單</h1>").strip()
LOGIN_SITE = '''from http.server import BaseHTTPRequestHandler, HTTPServer
import sys

PAGE = """@PAGE@"""


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        inside = "user=demo" in (self.headers.get("Cookie") or "")
        if self.path == "/login":
            self.send_response(200)
            self.send_header("Set-Cookie", "user=demo; Path=/")
        elif inside:
            self.send_response(200)
        else:
            self.send_response(302)
            self.send_header("Location", "/login")
        self.end_headers()
        self.wfile.write(PAGE.encode())

    def log_message(self, *args):
        pass


HTTPServer(("127.0.0.1", int(sys.argv[1])), Site).serve_forever()
'''.replace("@PAGE@", LOGIN_PAGE)
LOGIN_LIST = 'command = "python login_site.py {port}"\npages = ["/"]\n'
PREPARE = 'def prepare(page, url):\n    page.goto(url + "/login")\n'
LAZY = '<div style="height: 9000px">很長</div><img src="/logo.png" alt="標誌" loading="lazy" width="50" height="50">'
SMOOTH = ("</head>", "<style>html { scroll-behavior: smooth }</style></head>")
# 頁面最下面有一塊自己會捲的區域，圖片在那一塊的最下面，捲到才用程式載入
AREA = ('<div style="height: 3000px">很長</div><div tabindex="0" style="height: 300px; overflow: auto">'
        '<div style="height: 3000px">很長</div><div id="end" style="height: 20px"></div></div>'
        "<script>new IntersectionObserver((seen, watch) => { if (!seen[0].isIntersecting) return; watch.disconnect();"
        " const image = new Image(); image.alt = '標誌'; image.src = '/logo.png'; end.append(image);"
        " }).observe(end)</script>")
LOGO = {"web/demo/logo.svg": "<svg xmlns=\"http://www.w3.org/2000/svg\"/>"}
VIEWPORT = '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
# 登入準備不開畫面，直接送出
PREPARE_REQUEST = 'def prepare(page, url):\n    assert page.request.get(url + "/login").ok\n'
# 找不到檔案時不說找不到，而是回首頁的網站
HOME_SITE = '''from http.server import SimpleHTTPRequestHandler, HTTPServer
import sys
from pathlib import Path


class Site(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/cdn.png":
            self.send_response(302)
            self.send_header("Location", "https://cdn.example.com/a.png")
            self.end_headers()
            return
        if not Path(self.translate_path(self.path)).exists():
            self.path = "/"
        super().do_GET()

    def __init__(self, *args):
        super().__init__(*args, directory="web/demo")


HTTPServer(("127.0.0.1", int(sys.argv[1])), Site).serve_forever()
'''
HOME_LIST = ("python -m http.server {port} --bind 127.0.0.1 --directory web/demo", "python home_site.py {port}")
# 捲到才淡入、捲走就藏起來，每次捲到都重播
FADE = ("<style>p { opacity: 0; transition: opacity 1.2s } p.on { opacity: 1 } section { height: 500px }</style>"
        + "<section><p>捲到這裡才會淡入的文字</p></section>" * 6
        + "<script>const watch = new IntersectionObserver((all) => all.forEach((one) =>"
        " one.target.classList.toggle('on', one.isIntersecting)));"
        " document.querySelectorAll('p').forEach((p) => watch.observe(p))</script>")
SKIP = '\n[[skip]]\npath = "/orders/*"\nreason = "示範的原因"\n'


class Other(BaseHTTPRequestHandler):
    """這台電腦的其他服務：檢查時不可以有任何東西連過來。"""

    visits: list[str] = []

    def do_GET(self):
        self.visits.append(self.path)
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


OTHER = HTTPServer(("127.0.0.1", 0), Other)
CALL = f"<script>new Image().src = 'http://127.0.0.1:{OTHER.server_port}/orders'</script></head>"

# 弄壞哪裡：（說明, {檔案: 改法}, 報表一定要寫到的字）。
# 改法是字串時整個檔案換掉（APPEND 開頭是加在後面），是一對時把前面的字換成後面的，None 是刪掉
BREAKS = [
    ("頁面不見了", {NEW: None}, "`/new.html`：打不開（錯誤代號 404）"),
    ("整頁空白", {HOME: PAGE % ""}, "`/`：整頁是空白的"),
    ("圖片找不到", {HOME: (EMPTY, '<img src="/logo.png" alt="標誌">')}, "找不到檔案 `/logo.png`"),
    ("長頁面最下面、捲到才載入的圖片找不到", {HOME: (EMPTY, LAZY)}, "找不到檔案 `/logo.png`"),
    ("圖片寫成自己電腦裡的位置", {HOME: (EMPTY, r'<img src="C:\Users\amy\logo.png" alt="標誌">')},
     "找不到檔案 `logo.png`（網頁寫的是自己電腦裡的位置"),
    ("圖片找不到，網站卻回首頁", {HOME: (EMPTY, '<img src="/logo.png" alt="標誌">'), "home_site.py": HOME_SITE,
                       LIST: HOME_LIST}, "找不到檔案 `/logo.png`（網站回的是網頁"),
    ("圖片是壞掉的檔案", {HOME: (EMPTY, '<img src="/logo.png" alt="標誌">'), "web/demo/logo.png": "這不是圖片"},
     "圖片沒有顯示出來 `/logo.png`"),
    ("設了平滑捲動的長頁面，最下面的圖片找不到", {HOME: PAGE.replace(*SMOOTH) % LAZY}, "找不到檔案 `/logo.png`"),
    ("只有一塊區域會捲，那一塊最下面的圖片找不到", {HOME: (EMPTY, AREA)}, "找不到檔案 `/logo.png`"),
    ("沒有手機設定", {HOME: (VIEWPORT, "")}, "沒有手機設定"),
    ("自動跳到外部網站", {HOME: ("</head>", "<script>location.href = 'https://www.example.com/'</script></head>")},
     "被帶到外部網站 `www.example.com`"),
    ("錯誤訊息裡有金鑰", {SCRIPT: "throw new Error('讀不到 /home/amy/proj/main.py，API key: FAKE0fake1FAKE2fake3');\n"},
     "讀不到 …/main.py，API key: （已隱藏）"),
    ("樣式檔找不到", {"web/demo/demo.css": None}, "找不到檔案 `/demo.css`"),
    ("網頁的程式出錯", {SCRIPT: "document.querySelector('#沒有').value = 1;\n"}, "網頁的程式執行時出錯"),
    ("手機要左右滑", {HOME: (EMPTY, '<div style="width: 900px">很寬</div>')}, "手機寬度要左右滑"),
    ("輸入框沒有名稱", {HOME: (EMPTY, '<input type="text">')}, "無障礙問題（重大）：輸入框沒有名稱"),
    ("文字顏色太淡", {HOME: (EMPTY, '<p style="color: #ccc">看不清楚</p>')}, "文字和背景的顏色太接近"),
    ("新增一頁沒列入檢查", {HOME: (EMPTY, LINK % "/returns.html"), "web/demo/returns.html": PAGE % "退貨"},
     "`/returns.html`：沒有列入檢查"),
    ("畫面的字不對", {SCRIPT: ("請輸入客戶名稱", "錯誤")}, "沒填客戶名稱，提醒要填：沒通過"),
    ("規格有一句沒接上", {SPEC: "APPEND" + SCENE % "天氣很好"}, "多一個：沒通過"),
    ("步驟自己跳過", {STEPS: ('    page.get_by_role("button"', "    __import__('pytest').skip()\n"
                       '    page.get_by_role("button"')}, "被跳過"),
    ("規格沒有接上任何測試", {STEPS: ('scenarios("../../specs/畫面.feature")', "")}, "沒有執行"),
    ("要登入的網站，沒有準備登入", {"login_site.py": LOGIN_SITE, LIST: LOGIN_LIST, SPEC: None, STEPS: None},
     "`/`：被帶到 `/login`"),
    ("清單裡一頁都沒有", {LIST: ('pages = ["/", "/new.html"]', "pages = []")}, "一頁都沒有檢查到"),
    ("網站打不開", {LIST: ("http.server", "http.沒有")}, "網頁畫面檢查沒有跑完"),
    ("清單格式寫錯", {LIST: "pages = [\n"}, "網頁畫面檢查沒有跑完"),
]
# 正常使用的情況：不可以誤擋
NORMAL = [
    ("同一頁的不同寫法、檔案和外部連結", {HOME: (EMPTY, "".join(
        LINK % to for to in ("/new.html?from=1", "/index.html", "/a.pdf", "https://www.example.com/")))}, ""),
    ("使用者同意不檢查的頁面", {HOME: (EMPTY, LINK % "/orders/12"), LIST: "APPEND" + SKIP}, "示範的原因"),
    ("用到外部字型", {HOME: ("</head>", '<link rel="stylesheet" href="https://fonts.example.com/a.css"></head>')},
     "想連到外部網站 `fonts.example.com`"),
    ("每 5 秒自動重新整理的頁面",
     {HOME: ("</head>", "<script>setTimeout(() => location.reload(), 5000)</script></head>")},
     "沒有問題"),
    ("長頁面最下面、捲到才載入的圖片", {HOME: (EMPTY, LAZY.replace("png", "svg")), **LOGO}, "沒有問題"),
    ("只有一塊區域會捲，圖片在那一塊最下面", {HOME: (EMPTY, AREA.replace("png", "svg")), **LOGO}, "沒有問題"),
    ("捲到才淡入、每次重播的動畫", {HOME: (EMPTY, FADE)}, "沒有問題"),
    ("圖片放在外部網站、占位的圖片", {HOME: (EMPTY, '<img src="/cdn.png" alt="標誌"><img src="#" alt="" hidden>'),
                         "home_site.py": HOME_SITE, LIST: HOME_LIST}, "想連到外部網站 `cdn.example.com`"),
    ("網頁想連到這台電腦的其他服務", {NEW: ("</head>", CALL)},
     f"想連到這台電腦的其他服務 `127.0.0.1:{OTHER.server_port}`"),
    ("還沒有畫面規格", {SPEC: None, STEPS: None}, "還沒有畫面規格"),
    ("要登入的網站，有準備登入", {"login_site.py": LOGIN_SITE, LIST: LOGIN_LIST, SPEC: None, STEPS: None,
                      "tests/e2e/prepare.py": PREPARE}, ""),
    ("要登入的網站，登入準備直接送出", {"login_site.py": LOGIN_SITE, LIST: LOGIN_LIST, SPEC: None, STEPS: None,
                         "tests/e2e/prepare.py": PREPARE_REQUEST}, ""),
]


def shell(folder: Path, *command: str) -> tuple[int, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_STEP_SUMMARY", "VIRTUAL_ENV")}
    done = subprocess.run([shutil.which(command[0]) or command[0], *command[1:]], cwd=folder, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    return done.returncode, done.stdout


def must(folder: Path, *command: str) -> str:
    code, text = shell(folder, *command)
    if code:
        sys.exit(f"❌ 準備時出錯：{' '.join(command)}\n{text}")
    return text


def checks(folder: Path) -> tuple[str, str]:
    """跑網頁畫面檢查，回傳（報表, 檢查時印出的字）。"""
    must(folder, "git", "add", "-A")
    printed = shell(folder, "uv", "run", "--group", "dev", "--group", "e2e", "python", "tools/web_checks.py")[1]
    return shell(folder, "uv", "run", "--no-project", "python", "tools/report.py", "report.json",
                 "--junit", "report.xml", "--web", "web-results/web.json")[1], printed


def change(file: Path, how: str | tuple[str, str] | None) -> bytes | None:
    """改一個檔案，回傳原本的內容（原本沒有就是 None）。"""
    before = file.read_bytes() if file.is_file() else None
    text = "" if before is None else before.decode("utf-8")
    if how is None:
        file.unlink()
        return before
    if isinstance(how, tuple):
        after = text.replace(*how)
    else:
        after = text + how.removeprefix("APPEND") if how.startswith("APPEND") else how
    assert after != text, f"沒有真的改到 {file.name}"
    file.write_text(after, encoding="utf-8", newline="\n")
    return before


def attempt(project: Path, changes: dict) -> tuple[str, str]:
    before = {name: change(project / name, how) for name, how in changes.items()}
    result = checks(project)
    for name, content in before.items():
        if content is None:
            (project / name).unlink()
        else:
            (project / name).write_bytes(content)
    return result


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    missed = blocked = 0
    threading.Thread(target=OTHER.serve_forever, daemon=True).start()
    # ignore_cleanup_errors：Windows 上剛用完的檔案有時還被佔用
    with tempfile.TemporaryDirectory(prefix="web-kit-", ignore_cleanup_errors=True) as temp:
        project = Path(temp) / "project"
        shutil.copytree(STARTER, project, ignore=shutil.ignore_patterns(
            ".venv", "node_modules", "mutants", "spec-mutants", ".git", "web-results", "__pycache__"))
        shutil.copytree(HERE / "files", project, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("web-results", "__pycache__"))
        must(project, "git", "init", "-q")
        # 平常的全部測試不開瀏覽器，也不可以因為裝了選配就出錯
        must(project, "uv", "run", "--group", "dev", "pytest", "--cov", "--cucumberjson=report.json",
             "--junitxml=report.xml")
        # 起手包自己的寫法和資安檢查，也不可以被選配帶進來的程式擋下
        must(project, "uv", "run", "--group", "dev", "ruff", "check", ".")
        must(project, "uv", "run", "--only-group", "security", "bandit", "-q", "-ll", "-r", "tools", "tests")
        text, printed = checks(project)
        print(f"{'✅' if OK in text else '❌'} 什麼都沒弄壞：應該全部通過", flush=True)
        if OK not in text:
            print(text, printed)
            return 1
        for title, changes, wanted in BREAKS:
            text, printed = attempt(project, changes)
            caught = OK not in text and wanted in text.replace("**", "")
            missed += not caught
            details = "" if caught else f"\n{text}\n{printed}"
            print(f"{'✅ 有擋下' if caught else '❌ 沒擋下'}：{title}{details}", flush=True)
        print(f"弄壞 {len(BREAKS)} 種，擋下 {len(BREAKS) - missed} 種", flush=True)
        for title, changes, wanted in NORMAL:
            text, printed = attempt(project, changes)
            fine = OK in text and wanted in text
            blocked += not fine
            details = "" if fine else f"\n{text}\n{printed}"
            print(f"{'✅ 沒有誤擋' if fine else '❌ 誤擋'}：{title}{details}", flush=True)
        print(f"正常使用 {len(NORMAL)} 種，誤擋 {blocked} 種")
        print(f"{'❌' if Other.visits else '✅'} 這台電腦的其他服務被連到 {len(Other.visits)} 次（應該 0 次）")
    return 1 if missed or blocked or Other.visits else 0


if __name__ == "__main__":
    sys.exit(main())
