"""測試 tools/clean_error.py：報表會貼到公開的 PR，錯誤訊息裡的金鑰和資料夾位置要先拿掉。

這裡的金鑰全部是假的，而且拆開來寫，金鑰掃描才不會誤認成真的金鑰。
"""
import importlib.util
import time
from pathlib import Path

import pytest

TOOLS = Path(__file__).parent.parent / "tools"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


clean_error = _load("clean_error")
HIDDEN, LIMIT, clean, one_line = clean_error.HIDDEN, clean_error.LIMIT, clean_error.clean, clean_error.one_line

NO_ENV: dict[str, str] = {}
FAKE_BODY = "FAKE0fake1FAKE2fake3FAKE4fake5FAKE6fake7"


@pytest.mark.parametrize("before, secret", [
    ("", "sk-" + "ant-" + "api03-" + FAKE_BODY),
    ("", "gh" + "p_" + FAKE_BODY),
    ("", "github" + "_pat_" + FAKE_BODY),
    ("", "AK" + "IA" + "FAKEFAKEFAKEFAKE"),
    ("", "AI" + "za" + FAKE_BODY),
    ("", "xo" + "xb-" + FAKE_BODY),
    ("", "ey" + "J" + FAKE_BODY + "." + FAKE_BODY + "." + FAKE_BODY),
    ("Authorization: Bearer ", FAKE_BODY),
    ("api_key=", FAKE_BODY),
    ('"password": "', FAKE_BODY),
], ids=["Anthropic", "GitHub", "GitHub 新式", "AWS", "Google", "Slack", "JWT", "Bearer", "等號", "JSON"])
def test_金鑰會被遮住(before, secret):
    result = clean(f"連線失敗 {before}{secret} 請重試", NO_ENV)
    assert secret not in result
    assert "連線失敗" in result and HIDDEN in result and "請重試" in result


def test_私鑰整段都遮住():
    dashes = "-" * 5
    text = f"讀到 {dashes}BEGIN PRIVATE KEY{dashes}\n{FAKE_BODY}\n{dashes}END PRIVATE KEY{dashes} 就停了"
    assert clean(text, NO_ENV) == f"讀到 {HIDDEN} 就停了"


def test_網址裡的帳號密碼會被遮住():
    assert clean(f"打不開 https://user:{FAKE_BODY}@example.com/a", NO_ENV) == f"打不開 https://{HIDDEN}@example.com/a"


def test_環境變數裡的金鑰看不出格式也會被遮住():
    result = clean("伺服器說 plain-looking-value 不對", {"MY_API_KEY": "plain-looking-value"})
    assert result == f"伺服器說 {HIDDEN} 不對"


def test_中文字後面沒有空格也認得出金鑰和資料夾():
    secret = "sk-" + "ant-" + FAKE_BODY
    assert clean(f"金鑰{secret}不對", NO_ENV) == f"金鑰{HIDDEN}不對"
    assert clean("讀不到C:\\Users\\王 小明\\main.py", {"HOME": "C:\\Users\\王 小明"}) == "讀不到…/main.py"
    assert clean("讀不到/home/bob/x/main.py", {"HOME": "/home/amy"}) == "讀不到…/main.py"


def test_太長時先遮金鑰再截斷():
    secret = "sk-" + "ant-" + FAKE_BODY
    result = one_line("字" * (LIMIT - 7) + secret)  # 先截斷的話只剩「sk-ant-」，格式不完整就認不出來
    assert "sk-" not in result


@pytest.mark.parametrize("home, path", [
    ("C:\\Users\\amy", "C:\\Users\\amy\\proj\\main.py"),
    ("C:\\Users\\amy", "C:/Users/amy/proj/main.py"),
    ("C:\\Users\\amy", "C:\\\\Users\\\\amy\\\\proj\\\\main.py"),
    ("C:\\Users\\amy", "file:///C:/Users/amy/proj/main.py"),
    ("C:\\Users\\王 小明", "C:\\Users\\王 小明\\我的 專案\\main.py"),
    ("/Users/amy", "/Users/amy/proj/main.py"),
    ("/Users/王 小明", "/Users/王 小明/我的 專案/main.py"),
    ("/home/amy", "/home/amy/proj/main.py"),
    ("/home/王 小明", "/home/王 小明/我的 專案/main.py"),
], ids=["Windows", "Windows 正斜線", "Windows 兩條斜線", "file 網址", "Windows 空格和中文",
        "Mac", "Mac 空格和中文", "Linux", "Linux 空格和中文"])
@pytest.mark.parametrize("quote", ["", "'"], ids=["沒有引號", "有引號"])
def test_使用者資料夾會被拿掉_留下檔名(home, path, quote):
    result = clean(f"找不到 {quote}{path}{quote} 這個檔案", {"HOME": home})
    assert result == f"找不到 {quote}…/main.py{quote} 這個檔案"


@pytest.mark.parametrize("path", ["C:\\Users\\bob\\x\\main.py", "/Users/bob/x/main.py", "/home/bob/x/main.py"],
                         ids=["Windows", "Mac", "Linux"])
def test_別台電腦的使用者資料夾也會被拿掉(path):
    assert clean(f"{path}:12: ValueError", {"HOME": "/home/amy"}) == "…/main.py:12: ValueError"


def test_別台電腦有空格的資料夾_有引號時也會被拿掉():
    assert clean("找不到 'C:\\Users\\王 小明\\我的 專案\\main.py'", {"HOME": "/home/amy"}) == "找不到 '…/main.py'"


@pytest.mark.parametrize("path", ["C:\\Users\\amy", "/Users/amy", "/home/amy"], ids=["Windows", "Mac", "Linux"])
def test_只寫到使用者資料夾時不會留下使用者名稱(path):
    assert clean(f"不能寫入 {path} 請檢查", {"HOME": path}) == "不能寫入 … 請檢查"


@pytest.mark.parametrize("text", [
    "AssertionError: assert '14px' == '16px'",
    "assert '3/4' == '2/4'",
    "ValueError: invalid literal for int() with base 10: '✗餐飲'",
    "Page.goto: net::ERR_CONNECTION_REFUSED at http://127.0.0.1:5123/level.html?n=4&step=2",
    "Locator.click: Timeout 5000ms exceeded.",
    "沒有載入：js/ui/codebox.js（net::ERR_CONNECTION_REFUSED）",
    "KeyError: 'token'",
    "Token：每次 / 全部，日期 12/25/2026",
])
def test_一般的錯誤訊息一個字都不會少(text):
    assert clean(text, NO_ENV) == text


# ── 名稱後面接金鑰的各種寫法 ──

@pytest.mark.parametrize("before, after", [
    ("passphrase=", ""), ("private_key=", ""), ("access_key: ", ""), ("DB_PASS=", ""), ("pwd=", ""), ("session=", ""),
    ("Authorization: ", ""), ("authorization: token ", ""), ("Cookie: sid=", ""), ("Set-Cookie: a=1; sid=", "; Path=/"),
    ("密碼：", ""), ("金鑰是 ", ""), ("權杖=", ""), ("password：", ""), ("password => ", ""),
    ("('x-api-key', '", "')"), ("(b'x-api-key', b'", "')"), ('{\\"api_key\\": \\"', '\\"}'), ("x-api-key ", ""),
])
def test_有名稱的金鑰_換一種寫法也會被遮住(before, after):
    result = clean(f"連線失敗 {before}{FAKE_BODY}{after} 請重試", NO_ENV)
    assert FAKE_BODY not in result
    assert "連線失敗" in result and HIDDEN in result and result.endswith("請重試")


@pytest.mark.parametrize("text, secret", [
    ("password=Fake123", "Fake123"),
    ("password: fk12", "fk12"),
    ('password="fake one two"', "one two"),
    ('{"password": "fake one two"}', "one two"),
    ("password=fake'secretpart99", "secretpart99"),
    ('"password": "fake\'secretpart99"', "secretpart99"),
], ids=["7 個字", "4 個字", "有空格", "JSON 有空格", "中間有引號", "引號裡有引號"])
def test_短的_有空格或引號的密碼也會被遮住(text, secret):
    result = clean(f"連線失敗 {text} 請重試", NO_ENV)
    assert secret not in result
    assert HIDDEN in result and result.endswith("請重試")


# ── 網址 ──

@pytest.mark.parametrize("url", [
    f"redis://:{FAKE_BODY}@example.com/0",
    f"https://{FAKE_BODY}@example.com/a",
    f"https://user:fake@{FAKE_BODY}@example.com/a",
    f"https://user:fake/{FAKE_BODY}@example.com/a",
    f"https://example.com/a?key={FAKE_BODY}",
    f"https://example.com/a?n=1&sig={FAKE_BODY}&m=2",
    f"https://example.com/a?X-Amz-Signature={FAKE_BODY}",
    f"https://hooks.slack.com/services/T000/B000/{FAKE_BODY}",
], ids=["只有密碼", "只有權杖", "密碼有 @", "密碼有斜線", "key", "sig", "AWS 簽章", "Slack 通知網址"])
def test_網址裡的金鑰會被遮住(url):
    result = clean(f"打不開 {url} 請重試", NO_ENV)
    assert FAKE_BODY not in result
    assert result.startswith("打不開 ") and HIDDEN in result and result.endswith(" 請重試")


# ── 其他服務的格式 ──

@pytest.mark.parametrize("secret", [
    "gl" + "pat-" + FAKE_BODY, "sk" + "_live_" + FAKE_BODY, "wh" + "sec_" + FAKE_BODY, "h" + "f_" + FAKE_BODY,
    "np" + "m_" + FAKE_BODY, "S" + "G." + FAKE_BODY + "." + FAKE_BODY, "AS" + "IA" + "FAKEFAKEFAKEFAKE",
    "ya" + "29." + FAKE_BODY, "xa" + "pp-1-" + FAKE_BODY,
], ids=["GitLab", "Stripe", "Stripe 通知", "Hugging Face", "npm", "SendGrid", "AWS 臨時", "Google 登入", "Slack App"])
def test_其他服務的金鑰會被遮住(secret):
    assert clean(f"連線失敗 {secret} 請重試", NO_ENV) == f"連線失敗 {HIDDEN} 請重試"


@pytest.mark.parametrize("before", ["\\n", "\\t", "_", "key"], ids=["換行符號", "定位符號", "底線", "英文字"])
def test_金鑰前面黏著別的字也認得出來(before):
    assert clean(f"讀到{before}sk-" + "ant-" + FAKE_BODY + " 不對", NO_ENV) == f"讀到{before}{HIDDEN} 不對"


# ── 環境變數 ──

@pytest.mark.parametrize("name", ["DB_PASS", "DB_PWD", "PROXY_AUTH"])
def test_更多名稱的環境變數也當成金鑰(name):
    assert clean("伺服器說 plain-looking-value 不對", {name: "plain-looking-value"}) == f"伺服器說 {HIDDEN} 不對"


@pytest.mark.parametrize("url", [
    "postgres://user:plain-looking-value@db.example.com/x", "https://plain-looking-value@example.com/1",
], ids=["帳號和密碼", "只有權杖"])
def test_環境變數是網址時_只遮裡面的密碼(url):
    result = clean("伺服器說 plain-looking-value 不對，網站 https://example.com/1 正常", {"DATABASE_URL": url})
    assert result == f"伺服器說 {HIDDEN} 不對，網站 https://example.com/1 正常"


@pytest.mark.parametrize("value, shown", [
    ("fake/key+99", "fake%2Fkey%2B99"),
    ("fakeline1\nfakeline2", "fakeline1\\nfakeline2"),
    ("fake123", "fake123"),
], ids=["網址編碼過", "有換行", "7 個字"])
def test_環境變數的金鑰_換個樣子出現也會被遮住(value, shown):
    result = clean(f"伺服器說 {shown} 不對", {"MY_KEY": value})
    assert not [part for part in shown.split("\\n") if part in result]
    assert HIDDEN in result


@pytest.mark.parametrize("env", [
    {"PWD": "plain-looking-value"}, {"OLDPWD": "plain-looking-value"}, {"GIT_AUTHOR_NAME": "plain-looking-value"},
    {"MY_KEY": "abcdef"}, {"MY_KEY": "1"},
], ids=["目前資料夾", "上一個資料夾", "作者名稱", "普通短字", "一個數字"])
def test_不是金鑰的環境變數不會被遮(env):
    assert clean("伺服器說 plain-looking-value 不對 abcdef 1", env) == "伺服器說 plain-looking-value 不對 abcdef 1"


# ── 不可以遮太多：報表要看得懂 ──

@pytest.mark.parametrize("text", [
    "金鑰是否正確",
    "金鑰是空的",
    "密碼：必填",
    "password: 必填",
    "max_tokens=4096",
    "max_tokens=4096000000",
    "{'input_tokens': 12345678, 'output_tokens': 87654321}",
    "密碼：至少 8 個字，要有英文和數字",
    "金鑰是 ANTHROPIC_API_KEY，寫在 .env",
    "assert ['token', 'password'] == ['x-api-key', 'content-type']",
    "329 passed, pass=329 fail=0",
    "test session: starts",
    "session=3",
    "task-list-12345 和 risk-analysis 都通過",
    "commit 60eb9183ef8baba1146372f1d10576b8eece7bfb",
    "http://127.0.0.1:5123/level.html?n=4&step=2&at=a@b",
    "bypass=required-value-1",
    "password: 'must be at least 8 characters'",
])
def test_普通句子一字不差(text):
    assert clean(text, NO_ENV) == text


# ── 很長的錯誤訊息 ──

LONG = 200_000
LONG_TEXTS = {
    "一般文字": "錯誤 line 12 ", "英文字黏在一起": "a", "資料夾": "/aa bb", "Windows 資料夾": "C:\\aa bb\\",
    "斜線": "/",
    "反斜線": "\\", "引號": "'", "網址": "https://a:b", "網址參數": "?key=", "名稱": "password", "名稱和等號": "token=",
    "JWT 開頭": "-eyJaaaaaaaaa", "私鑰開頭": "-----BEGIN PRIVATE KEY-----", "金鑰開頭": "sk-", "Cookie": "Cookie: a=",
    "空格": " ", "個人資料夾": "/home/amy/aa bb ",
    # 中間沒有空格的，要另外測：有空格的例子會剛好避開最慢的情況
    "檔案接逗號": "/home/amy/x.py,", "檔案接換行符號": "/home/amy/x.py\\n", "橫線接資料夾": "-/home/amy/",
    "個人資料夾黏在一起": "/home/amy",
    "KEY 和等號": "KEY=", "底線 KEY": "_KEY=", "API key": "API key: ", "key 接空格": "key   ",
    "數字接冒號": "tokens=1:", "密鑰": "密鑰：", "機器人網址": "/bot123456:", "通知網址": "/webhooks/123456/",
    "儲存空間金鑰": "STORAGE_KEY=", "排序欄位接冒號": "sort_key:", "排序欄位和單字": "sort_key=ab_",
    "KEY 接很多字": "_KEY_A", "KEY 接單字": "_key-ab-12", "API key 接空格": "API key ",
    "說明字": "password: required ", "說明字黏在一起": "token:required",
    "basic 接說明字": "basic validation ", "說明字和標點": "token:required..",
    "中文斜線": "餐飲/交通/", "中文斜線接標點": "餐飲/交通/娛樂！", "KEYS 和等號": "_KEYS=", "兩個等號": "api_key == ",
    "兩個等號和引號": "api_key == '",
    "KEYS 接資料夾": "_KEYS=/home/a1/", "KEYS 接中文資料夾": "_KEYS=/home/a1/小明 ",
}


@pytest.mark.parametrize("piece", LONG_TEXTS.values(), ids=LONG_TEXTS.keys())
def test_很長的錯誤訊息不會卡住(piece):
    secret = "sk-" + "ant-" + FAKE_BODY
    text = (piece * (LONG // len(piece) + 1))[:LONG] + " " + secret
    began = time.perf_counter()
    result = clean(text, {"HOME": "/home/amy"})
    took = time.perf_counter() - began
    assert secret not in result
    assert took < 5, f"{LONG} 個字花了 {took:.1f} 秒"


# ── 超過 200 個字的路徑：規則每次最多往後看 200 個字，更長的也不可以漏 ──

@pytest.mark.parametrize("home", ["C:\\Users\\amy", "/home/amy", "C:\\Users\\amy 小明", "/home/amy 小明"],
                         ids=["Windows", "Linux", "Windows 有空格", "Linux 有空格"])
@pytest.mark.parametrize("folders", [["abcdefghi"] * 40, ["a" * 250], ["我的 專案"] * 60, ["v1.2"] * 60],
                         ids=["很多層", "一層就很長", "有空格", "有小數點"])
def test_超過200個字的路徑_使用者名稱和金鑰都不會漏(home, folders):
    secret = "sk-" + "ant-" + FAKE_BODY
    slash = "\\" if "\\" in home else "/"
    folder = slash.join([home, *folders])
    assert len(folder) > 200
    result = clean(f"找不到 {folder}{slash}main.py 請重試", {"HOME": home})
    assert result == "找不到 …/main.py 請重試"
    # 金鑰放在路徑中間、最後面和後面的文字裡
    for text in (f"{folder}{slash}{secret}{slash}main.py 請重試", f"{folder}{slash}{secret} 請重試",
                 f"{folder}{slash}main.py {secret} 請重試", f"{folder}{slash}main.py?api_key={FAKE_BODY} 請重試"):
        result = clean(f"找不到 {text}", {"HOME": home})
        assert not [word for word in ("amy", "小明", secret, FAKE_BODY) if word in result]
        assert result.startswith("找不到 …") and result.endswith("請重試")


@pytest.mark.parametrize("home", ["C:\\Users\\amy", "/home/amy"], ids=["Windows", "Linux"])
def test_檔名超過200個字_使用者名稱和金鑰都不會漏(home):
    secret = "sk-" + "ant-" + FAKE_BODY
    slash = "\\" if "\\" in home else "/"
    result = clean(f"找不到 {home}{slash}{'a' * 250}.py 金鑰 {secret} 和/或 {home}{slash}main.py 請重試",
                   {"HOME": home})
    assert not [word for word in ("amy", secret, FAKE_BODY) if word in result]
    assert result.startswith("找不到 …") and result.endswith("…/main.py 請重試")


# ── 先遮再截短：截短的位置剛好落在金鑰中間時，也不可以留下半段 ──

NAMED = ["API key: ", "MY_KEY=", "password=", "tokens=123456789:", "Bearer ", "https://user:"]


@pytest.mark.parametrize("before", NAMED)
@pytest.mark.parametrize("shown", [1, 4, 8, 20, 39])
def test_截短的位置在金鑰中間_不會留下半段(before, shown):
    lead = LIMIT - len(before) - shown      # 先截短的話，剛好會留下金鑰的前 shown 個字
    text = "字" * lead + before + FAKE_BODY + ("@example.com/a" if "://" in before else "")
    assert text[:LIMIT].endswith(FAKE_BODY[:shown])
    result = one_line(text)
    assert "FAKE0"[:shown] not in result
    assert len(result) <= LIMIT + 1


@pytest.mark.parametrize("shown", [4, 8, 20, 39])
def test_報表也是先遮再截短(shown):
    report, before = _load("report"), "API key: "
    for prefix in ("結果和規格不一樣：", ""):      # 報表會在前面加說明，兩種算法都要剛好切在金鑰中間
        lead = LIMIT - len(prefix) - len(before) - shown
        error = f"E   AssertionError: {'字' * lead}{before}{FAKE_BODY}"
        for text in (report.explain(error), report.describe_other("test_讀設定", error)):
            assert FAKE_BODY[:4] not in text
            assert "字字字" in text


def test_報表挑出一行之前_先遮整段錯誤():
    """私鑰有好幾行：先挑出一行再遮的話，那一行看不出是私鑰。"""
    dashes = "-" * 5
    text = _load("report").explain(f"讀到\n{dashes}BEGIN PRIVATE KEY{dashes}\n{FAKE_BODY}")
    assert FAKE_BODY not in text and HIDDEN in text


# ── 名稱最後是 key 的，和其他常見名稱 ──

@pytest.mark.parametrize("before, after", [
    ("API key = ", ""), ("API key：", ""), ("API key 是 ", ""), ('"API key": "', '"'), ("Secret key: ", ""),
    ("Incorrect API key provided: ", ""), ("KEY: ", ""), ("KEY='", "'"), ("MY_KEY=", ""), ("DEPLOY_KEY_V2=", ""),
    ("my-key: ", ""), ('{"encryption_key": "', '"}'), ('{\\"encryption_key\\": \\"', '\\"}'), ("signingKey=", ""),
    ("AccountName=demo;AccountKey=", "=="), ("auth: ", ""), ("connect.sid=", ""), ("tokens: 123456789:", ""),
    ('tokens="123456789:', '"'), ("密鑰是 ", ""), ("令牌=", ""), ("口令：", ""),
    ("https://discord.com/api/webhooks/123456/", ""), ("https://api.telegram.org/bot123456789:", "/send"),
])
def test_更多名稱的金鑰會被遮住(before, after):
    result = clean(f"連線失敗 {before}{FAKE_BODY}{after} 請重試", NO_ENV)
    assert FAKE_BODY[:8] not in result
    assert result.startswith("連線失敗 ") and HIDDEN in result and result.endswith(" 請重試")


def test_有引號的金鑰_中間有空格也整段遮住_後面的內容留著():
    assert clean("MY_KEY='fake one 2 three four' 不對", NO_ENV) == f"MY_KEY='{HIDDEN}' 不對"
    assert clean('api_key="fake one two three" 不對', NO_ENV) == f'api_key="{HIDDEN}" 不對'
    assert clean(f'{{"encryption_key": "{FAKE_BODY}", "n": 1}}', NO_ENV) == f'{{"encryption_key": "{HIDDEN}", "n": 1}}'


@pytest.mark.parametrize("text", [
    "金鑰是空的",
    "密鑰是空的",
    "password: 必填",
    "max_tokens=4096",
    "KEY 不存在",
    "KEY=",
    "KEY=空的",
    "KEY: 必填",
    "API key: 必填",
    "API key: required",
    "API key: missing",
    "API key 是空的",
    "API key 不存在",
    "找不到 MY_KEY 這個環境變數",
    "MY_KEY: required",
    "MY_KEY=None",
    "KeyError: 'api_key'",
    "KeyError: 'KEY'",
    "tokens=4096",
    "tokens=4096: 太多了",
    "tokens=4096:limit",
    "input_tokens=4096:output_tokens=1234",
    "total_tokens: 12345678",
    "primary_key=order_item_id_2",
    "sort_key: created_at_2026",
    "cache_key=user-12345-profile",
    "foreign_key=customer_id_01",
    "sorted(key=str.lower)",
    "key=lambda x: x[1]",
    "monkey=business2026",
    "keyboard=layout12345",
    "hotkey: ctrl+shift+f5",
    "key=item-12345",
    "auth=None",
    "auth=basic",
    "auth: required",
    "author=someone12345",
    "sid=3",
    "sid=12345678",
    "inside=abcdefg12345",
    "jwt=missing",
    "jwt: expired",
    "令牌過期",
    "口令錯誤",
    "密鑰：必填",
    "鍵盤 KEY 是 Enter",
    "assert 'KEY' == 'VALUE'",
])
def test_更多普通句子一字不差(text):
    assert clean(text, NO_ENV) == text


# ── KEY 前後接了別的字：名稱留著，值像亂碼就遮 ──

RANDOM_VALUES = {"大小寫和數字": "FAKE0fake1FAKE2fake3", "十六進位": "0fa1ce2fa3ce4fa5ce6fa7ce",
                 "分成幾段": "fa1ce000-0fa1-4ce2-8fa3-0ce4fa5ce6fa", "結尾是等號": "FAKE0fake1+FAKE2/fake3=="}


@pytest.mark.parametrize("name", [
    "AZURE_STORAGE_KEY", "STORAGE_KEY", "PRIMARY_KEY", "PUBLIC_KEY", "GROUP_KEY", "CACHE_KEY", "ORDER_KEY", "INDEX_KEY",
    "SORT_KEY", "PARTITION_KEY", "FOREIGN_KEY", "UNIQUE_KEY", "ROW_KEY", "storage-key", "STORAGE_KEY_2",
    "DEPLOY_KEY_STAGING", "DEPLOY_KEY_BACKUP", "DEPLOY_KEY_EU_WEST_1", "KEY_STAGING", "deploy-key-staging",
    "STORAGE_KEY_BACKUP",
])
@pytest.mark.parametrize("value", RANDOM_VALUES.values(), ids=RANDOM_VALUES.keys())
def test_KEY前後接別的字_值像亂碼就遮住(name, value):
    for before, after in (("=", ""), (": ", ""), (" = ", ""), ("='", "'"), ('": "', '"'), ('\\": \\"', '\\"')):
        assert clean(f"連線失敗 {name}{before}{value}{after} 請重試", NO_ENV) \
            == f"連線失敗 {name}{before}{HIDDEN}{after} 請重試"


@pytest.mark.parametrize("text", [
    "PRIMARY_KEY=order_id_2026",
    "assert {'primary_key': 'order_id_2026'} == {'primary_key': 'order_id_2027'}",
    "partition_key: region-tw-2026-12",
    "cache_key=user:12345:profile",
    "group_key=createdAt2026",
    "sort_key_name=created_at_2026",
    "primary_key_column=order_item_id_2",
    "找不到 DEPLOY_KEY_STAGING 這個環境變數",
    "DEPLOY_KEY_STAGING: required",
    "AZURE_STORAGE_KEY=None",
])
def test_看得出單字的名稱和說明會留著(text):
    assert clean(text, NO_ENV) == text


# ── 說明字留著，其他的值照樣遮 ──

@pytest.mark.parametrize("text", [
    "password: required",
    "password: incorrect",
    "password: required.",
    "(password: required)",
    "Password: Required, email: optional",
    "api_key: required",
    "token: undefined",
    "secret=undefined",
    "token: expired, please log in again",
    "SyntaxError: Unexpected token: identifier",
    "SyntaxError: Unexpected token: punctuation",
    "test_password=AssertionError",
    "assert 'password: required' == 'password: incorrect'",
    "assert 'api_key: required\\n' == 'api_key: undefined\\n'",
    '{"password": "incorrect"}',
    "basic validation failed",
    "Basic authentication is disabled",
    "Bearer authentication required",
])
def test_說明字會留著(text):
    assert clean(text, NO_ENV) == text


@pytest.mark.parametrize("before, value", [
    ("password=", "correcthorsebattery"), ("password: ", "correcthorsebattery"), ("api_key=", "fakefakefakefake"),
    ("password=", "required2026"), ("password=", "requiredcorrecthorse"), ("password=", "required.correcthorse"),
    ("password=", "required-correcthorse"), ("token: ", "identifierFAKE0fake1"), ("secret=", "xrequired"),
    ("Basic ", "correcthorsebattery"), ("Bearer ", "authenticationFAKE0fake1"), ("Bearer ", "validation.FAKE0fake1"),
    ("Basic ", "validation=="),
])
def test_不是整個都是說明字_照樣遮住(before, value):
    assert clean(f"連線失敗 {before}{value} 請重試", NO_ENV) == f"連線失敗 {before}{HIDDEN} 請重試"


@pytest.mark.parametrize("before", ["Invalid API key ", "API key ", "api-key ", "ApiKey "])
def test_API_key後面直接接金鑰也會被遮住(before):
    assert clean(f"{before}{FAKE_BODY} 不對", NO_ENV) == f"{before}{HIDDEN} 不對"


# ── 報表上的名稱也要先遮，而且不影響通過或沒通過 ──

def _report_with(name: str, step: str, status: str) -> tuple[str, bool]:
    """一份只有一個場景的報表；功能名稱、場景名稱、例子名稱和句子都放進同一段字。"""
    steps = [{"keyword": "當", "name": step, "result": {"status": status, "error_message": "E   assert 1 == 2"}}]
    feature = {"name": name, "uri": "specs/示範.feature",
               "elements": [{"id": f"test_示範[{name}]", "name": name, "steps": steps}]}
    failures = {f"test_示範[{name}]": "E   assert 1 == 2"} if status == "failed" else {}
    return _load("report").build([feature], failures, None, None, [], "測試報表")


NAMED_KEY, NAMED_HIDDEN = f"API key: {FAKE_BODY}", f"API key: {HIDDEN}"


def test_通過的場景_名稱先遮住_仍然算通過():
    text, ok = _report_with(NAMED_KEY, "做一件事", "passed")
    assert FAKE_BODY not in text
    assert f"- ✅ {NAMED_HIDDEN}（{NAMED_HIDDEN}）" in text
    assert ok and "1 個通過、0 個沒通過" in text


@pytest.mark.parametrize("status", ["failed", "skipped"])
def test_沒通過的場景_名稱和卡在哪一句先遮住_仍然算沒通過(status):
    text, ok = _report_with(NAMED_KEY, f"輸入 {NAMED_KEY}", status)
    assert FAKE_BODY not in text
    assert f"| {NAMED_HIDDEN}（{NAMED_HIDDEN}） | 當 輸入 {NAMED_HIDDEN} |" in text
    assert not ok and "0 個通過、1 個沒通過" in text


def test_步驟還沒接上時_卡在哪一句先遮住():
    error = f'StepDefinitionNotFoundError: Step definition is not found: When "輸入 {NAMED_KEY}". Line 5'
    feature = {"name": "示範", "elements": [{"id": "test_示範", "name": "示範", "steps": []}]}
    text, ok = _load("report").build([feature], {"test_示範": error}, None, None, [], "測試報表")
    assert FAKE_BODY not in text and f"| 輸入 {NAMED_HIDDEN} |" in text
    assert not ok


def test_被跳過和載入失敗的測試_名稱先遮住_仍然算沒通過():
    report = _load("report")
    feature = {"name": "示範", "elements": [{"id": "test_a", "name": "示範", "steps": [
        {"keyword": "當", "name": "做一件事", "result": {"status": "passed"}}]}]}
    text, ok = report.build([feature], {}, None, None, [], "測試報表", skipped=[f"讀設定[{NAMED_KEY}]"])
    assert FAKE_BODY not in text and f"- 讀設定[{NAMED_HIDDEN}]" in text
    assert not ok
    assert FAKE_BODY not in report.describe_other(f"tests/{NAMED_KEY}", "collection failure")


def test_兩個名稱遮完變成一樣_還是分開算():
    names = [f"test_讀設定[API key: {FAKE_BODY}{i}]" for i in range(2)]
    text, ok = _load("report").build([], {n: "E   assert 1 == 2" for n in names}, None, None, [], "測試報表")
    assert FAKE_BODY not in text and "測試程式本身出錯（2 個）" in text
    assert not ok


# ── 中文斜線、複數的 KEYS、兩個等號 ──

@pytest.mark.parametrize("text", [
    "分類 餐飲/交通/娛樂 不對", "餐飲/交通/娛樂！", "日期 １１５/３/１ 不對", "assert '餐飲/交通/娛樂' == '餐飲/交通'",
    "json.dumps(sort_keys=True)", "primary_keys=order_id_2026", "expected_keys=3", "monkeys=business2026",
    "assert 'password' == 'content-type'", "assert 'api_key' == 'token'", "assert token == 'required'",
    "assert sort_key == 'created_at_2026'", "assert session == '3'",
])
def test_中文斜線_KEYS_兩個等號_普通句子一字不差(text):
    assert clean(text, NO_ENV) == text


@pytest.mark.parametrize("text, expected", [
    ("讀不到/home/amy/x/main.py", "讀不到…/main.py"),
    ("讀不到/家/小明/main.py", "讀不到…/main.py"),
    ("讀不到/home/小明/專案", "讀不到…/專案"),
    ("讀不到 /家/小明/專案", "讀不到 …/專案"),
    ("讀不到：/家/小明/專案", "讀不到：…/專案"),
    ("DEPLOY_KEYS=/home/user1/小明/k.json", "DEPLOY_KEYS=…/k.json"),
    ("DEPLOY_KEYS: C:\\Users\\amy1\\小明\\k.json", "DEPLOY_KEYS: …/k.json"),
    ("分類是餐飲/交通/娛樂，讀不到/home/amy/x/main.py", "分類是餐飲/交通/娛樂，讀不到…/main.py"),
])
def test_黏著中文字的真路徑仍然拿掉(text, expected):
    assert clean(text, NO_ENV) == expected


@pytest.mark.parametrize("name", ["DEPLOY_KEYS", "DEPLOY_KEYS_STAGING", "deploy-keys", "KEYS", "API_KEYS"])
@pytest.mark.parametrize("before, after", [("=", ""), (": ", ""), ("='", "'"), (" == '", "'"), ('": "', '"')])
def test_複數的KEYS也會被遮住(name, before, after):
    assert clean(f"連線失敗 {name}{before}{FAKE_BODY}{after} 請重試", NO_ENV) \
        == f"連線失敗 {name}{before}{HIDDEN}{after} 請重試"


@pytest.mark.parametrize("name", ["api_key", "settings.api_key", "password", "DEPLOY_KEY", "token"])
@pytest.mark.parametrize("before, after", [(" == '", "'"), ("=='", "'"), (' == "', '"'), (" == b'", "'")])
def test_兩個等號後面有引號的值也會被遮住(name, before, after):
    assert clean(f"assert {name}{before}{FAKE_BODY}{after} 不對", NO_ENV) \
        == f"assert {name}{before}{HIDDEN}{after} 不對"
