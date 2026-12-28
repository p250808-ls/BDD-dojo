"""錯誤訊息寫進報表前先整理：拿掉電腦上的資料夾位置，遮住金鑰和密碼。

報表會貼到公開的 PR 上，所以 tools/report.py 先用這一份規則整理，再截短、寫進報表。
只整理文字，不判斷測試有沒有通過。改規則時，兩種測試都要過：該遮的要遮住，普通句子要看得懂。
這是最後一道保險，不是放心使用真金鑰的理由：測試一律用假的金鑰。
"""
import os
import re
from collections.abc import Mapping
from urllib.parse import quote, unquote

HIDDEN = "（已隱藏）"
LIMIT = 300

# 環境變數的名稱有這些字，就把它的值當成金鑰
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|PASSPHRASE|CREDENTIAL|(?:^|_)(?:PASS|AUTH)$|_PWD$",
                         re.IGNORECASE)
# 金鑰的開頭：中文字、標點，和「\\n」「\\t」「\\r」（錯誤訊息常把換行印成這樣）後面都算
_BEFORE = r"(?:(?<![A-Za-z0-9_])|(?<=\\[ntr]))"
# 常見服務的金鑰格式：Anthropic／OpenAI、GitHub、AWS、Google、Slack、JWT、Stripe、Hugging Face、npm、SendGrid、GitLab
SECRET_VALUE = re.compile(
    r"(?:sk-ant-|glpat-)[\w-]{6,}|github_pat_\w{16,}|"
    + _BEFORE + r"(?:sk-[\w-]{6,}|gh[a-z]_\w{16,}|A[KS]IA[0-9A-Z]{12,}|AIza[\w-]{20,}|ya29\.[\w-]{10,}"
    r"|xox[a-z]-[\w-]{8,}|xapp-[\w-]{8,}|[sr]k_(?:live|test)_\w{8,}|whsec_\w{8,}|hf_[A-Za-z0-9]{16,}"
    r"|npm_[A-Za-z0-9]{16,}|SG\.[\w-]{10,}\.[\w-]{10,}|eyJ[\w-]{8,4000}\.[\w-]+(?:\.[\w-]+)?)", re.ASCII)
PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.DOTALL)

# 說明用的常見字：整個值就是其中一個時，當成說明文字（明確列出來，要加字就加在這裡）
PLAIN = {
    "必填", "選填", "空的", "沒有", "none", "null", "true", "false",
    "required", "optional", "mandatory", "missing", "invalid", "incorrect", "undefined", "unknown", "unspecified",
    "expired", "revoked", "rejected", "disabled", "forbidden", "unauthorized", "unauthenticated", "unavailable",
    "unsupported", "unexpected", "unrecognized", "malformed", "mismatch", "mismatched", "incomplete", "insufficient",
    "provided", "configured", "verified", "accepted", "generated",
    "identifier", "punctuation", "character", "whitespace", "authentication", "authorization", "validation",
    "verification", "credentials", "configuration", "functionality", "information",
    "AssertionError", "ValueError", "TypeError", "KeyError", "RuntimeError", "PermissionError",
}
PLAIN = {word.lower() for word in PLAIN}
# 值的結尾：標點之後是空白、中文字、「&」、換行符號或整段結束
_VALUE_END = r"[.,;:!?)\]}\"'>]*(?:\\[nrt]|(?![!-%'-~]))"
_NOT_PLAIN = r"(?![=>\\\"']{0,4}(?:" + "|".join(sorted(PLAIN)) + ")" + _VALUE_END + ")"
BEARER = re.compile(_BEFORE + r"(Bearer:?|Basic)\s+" + _NOT_PLAIN + r"[\w.~+/=-]{8,}", re.IGNORECASE)

# ── 「名稱=值」「"名稱": "值"」：名稱留著，值遮住 ──
# 值的字；單引號後面還接英文或數字時，也算值的一部分
_VALUE = r"(?:[!-&(-~]|'(?=[A-Za-z0-9]))"
# 看起來像金鑰的值：有英文也有數字
_MIXED = r"(?=[^\s,;&'\"]{0,60}\d)(?=[^\s,;&'\"]{0,60}[A-Za-z])"
# tokens 後面的值：「數字:亂碼」這種機器人金鑰也要認得
_COUNT = r"(?!s[\\\"']*\s*[=:]\s*\d[\d_]*(?![\w-]|:(?=[\w-]{0,60}\d)(?=[\w-]{0,60}[A-Za-z])[\w-]{8,}))"
_LOGIN_WORD = r"(?:password|passwd|passphrase|(?<![A-Za-z])pwd)"
_NAME = (r"(?:api[_-]?key|access[_-]?key|private[_-]?key|token" + _COUNT
         + r"|secret|password|passwd|passphrase|credential)")
_SHORT_NAME = r"(?<![A-Za-z])(?:pwd|pass|session|authorization)"      # 比較短的名稱
_TAIL = r"[\w-]{0,40}[\"']?\s*"
_NOT_FOLDER = r"(?!/|[A-Za-z]:[\\/])"                                # 資料夾交給後面的路徑規則處理

# 名稱最後是 key 的：值有英文也有數字就遮
_DATA_KEY = "".join(rf"(?<!{word})" for word in (
    "primary", "foreign", "sort", "cache", "partition", "public", "group", "order", "index", "unique", "row",
    "storage"))
_KEY_END = r"(?:[_-]?(?:v?\d{1,3}|old|new|prod|dev|test|live|base64|b64))?"
_KEY_WORDS = r"(?:api|access|secret|private|signing|encryption|account|master)\s{1,3}keys?"
_KEY_NAME = ("(?:" + _KEY_WORDS + "|" + _DATA_KEY + "[_-]key" + _KEY_END
             + r"|(?-i:(?<![A-Za-z0-9_-])KEY)|(?:account|signing|encryption)_?key)")
# KEY 前後接了別的字（STORAGE_KEY、KEY_STAGING、DEPLOY_KEY_EU_1）：值像亂碼就遮
_ANY_KEY = (r"(?:[_-]keys?|(?-i:(?<![A-Za-z0-9_-])KEYS?))" + _KEY_END + r"(?:[_-][A-Za-z0-9]{1,20}){0,4}")
# 由單字和短數字組成的值（created_at_2026、createdAt2026）；用來判斷值是不是亂碼
_CAMEL = r"[A-Z]?[a-z]{1,20}(?:[A-Z][a-z]{1,20})"
_PIECE = r"(?:\d{1,8}|" + _CAMEL + r"{0,4}\d{0,4}|[A-Z]{1,20}\d{0,4})"
_WORDS = r"(?-i:" + _PIECE + r"(?:[-_.:/+]" + _PIECE + "){1,12}|" + _CAMEL + r"{1,4}\d{0,4})"
WORDS = re.compile(_WORDS)
_RANDOM = r"(?!b?[=>\\\"'「]{0,4}[_-]?" + _WORDS + _VALUE_END + ")" + _MIXED
_OPEN = r"\s{0,3}b?\\*[「\"']?"
_IS = r"\\*[\"']?\s{0,3}(?:=>|[=:：]|是|為)" + _OPEN
# 值是有中文資料夾的路徑時，交給後面的路徑規則，只留檔名
_NOT_CHINESE_FOLDER = (r"(?![\"']?(?:[A-Za-z]:[\\/]|/)[^\s'\"<>|，。；：、「」（）()\[\]]{0,200}"
                       r"[\\/][^\W\x00-\x7f])")
KEY_RULES = (
    "(" + _KEY_WORDS + "(?: provided)?" + _IS + ")" + _MIXED + _VALUE + "{8,}",
    "(" + _KEY_NAME + _IS + ")" + _MIXED + _VALUE + "{8,}",
    "(" + _ANY_KEY + _IS + ")" + _NOT_CHINESE_FOLDER + _RANDOM + _VALUE + "{8,}",
    r"((?<![A-Za-z0-9_-])key\s{0,3}=" + _OPEN + ")" + _MIXED + _VALUE + "{20,}",
    r"((?<![A-Za-z])(?:auth|jwt|sid)\\*[\"']?\s{0,3}[=:]" + _OPEN + ")" + _MIXED + _VALUE + "{8,}",
)

# 有引號的值：遮到同一種引號為止，中間可以有空格；引號前面可以有反斜線（錯誤訊息裡的 JSON）
QUOTED = re.compile(
    r"(?P<name>(?:" + _NAME + "|" + _SHORT_NAME + r")[\w-]{0,40}|" + _KEY_NAME + "|(?P<any_key>" + _ANY_KEY + "))"
    r"(?P<sep>(?:\\*[\"']?\s*(?:=>|=|:|：)|\s*==)\s*b?)"
    r"(?P<q>\\*[\"'])(?P<value>[^\n]{1,500}?)(?<!\\)(?P=q)", re.IGNORECASE)
# ('x-api-key', '值')、(b'x-api-key', b'值')
PAIR = re.compile(r"((?:" + _NAME + "|" + _SHORT_NAME + r")[\w-]{0,40}[\"'],\s*b?[\"'])" + _MIXED + r"[^\s\"']{8,}",
                  re.IGNORECASE)
COOKIE = re.compile(r"(cookie[\"']?\s*[:=]\s*[\"']?)[\w.-]+=[^\s;\"']*(?:;\s?[\w.-]+=[^\s;\"']*)*", re.IGNORECASE)
ASSIGNED = [re.compile(pattern, re.IGNORECASE) for pattern in (
    "(" + _NAME + _TAIL + r"(?:=>|[=:])\s*[\"']?)" + _NOT_PLAIN + _VALUE + "{8,}",
    "(" + _LOGIN_WORD + _TAIL + r"[=:：]\s*[\"']?)" + _NOT_FOLDER + _MIXED + _VALUE + "{4,}",
    "(" + _NAME + _TAIL + r"=\s*[\"']?)" + _MIXED + _VALUE + "{6,}",
    "(" + _NAME + _TAIL + r"：\s*[\"']?)" + _MIXED + _VALUE + "{8,}",
    "(" + _SHORT_NAME + _TAIL + r"=\s*[\"']?)" + _NOT_FOLDER + _MIXED + _VALUE + "{4,}",
    "(" + _SHORT_NAME + _TAIL + r"[:：]\s*[\"']?(?:[A-Za-z]{1,20}\s+)?)" + _NOT_FOLDER + _MIXED + _VALUE + "{8,}",
    r"(api(?:[_-]|\s{1,3})?key\s+)" + _MIXED + _VALUE + "{16,}",
    r"(密碼(?:是|為|[=:：])\s*[「\"']?)" + _MIXED + _VALUE + "{6,}",
    r"((?:金鑰|密鑰|權杖|令牌|口令)(?:是|為|[=:：])\s*[「\"']?)" + _MIXED + _VALUE + "{8,}",
    *KEY_RULES,
)]

# ── 網址 ──
URL_LOGIN = [re.compile(pattern) for pattern in (
    # 帳號和密碼（密碼裡可以有 @ 或斜線）、只有密碼、只有權杖
    r"(://)(?![^\s/@:]*:\d{1,5}[/?#])[^\s/@:\"']{0,200}:[^\s\"']{1,200}@",
    r"(://)[^\s/@:]+:[^\s/@]+@",
    r"(://)[^\s/@:?#\"']{8,200}@",
)]
URL_PARAMETER = re.compile(r"([?&](?:[\w-]{0,40}[_-])?(?:key|sig|signature|auth)=)[^\s&#\"'<>]{6,}", re.IGNORECASE)
URL_HOOK = re.compile(r"(hooks\.slack\.com/services/|/webhooks/\d{5,25}/|/bot(?=\d{5,20}:))[\w:/-]{16,}")
ENV_LOGIN = re.compile(r"://([^\s/@:]*)(?::(\S*))?@")

# 絕對路徑（Windows、網路磁碟、Mac、Linux，有沒有引號都算）：只留最後的檔名
_START = r"(?:file:/{2,3})?(?:[A-Za-z]:[\\/]|\\\\[\w.$?-]+[\\/]|/(?=[^\s/'\"]+/))"
QUOTED_PATH = re.compile(r"(?P<q>['\"])" + _START + r"[^'\"\n]*(?P=q)")
_REST = r"[^\s'\"<>|，。；：、「」（）()\[\]]"
# 中間的資料夾名稱可以有空格
_WORD = r"[^\s\\/'\"<>|:，。；：、]+"
# 找檔名時一次最多往後看 200 個字，很長的訊息才不會卡住；更長的路徑也會拿掉
_INNER = r"(?:[\\/]+(?!" + _REST + r"{0,200}\.\w{1,6}[\s:])" + _WORD + "(?: " + _WORD + r")*(?=[\\/]))*"
BARE_PATH = re.compile(r"(?<![A-Za-z0-9_:/.\\…-])" + _START + _REST + "+")
# 餐飲/交通/娛樂、１１５/３/１：斜線黏在中文或全形字後面，而且整段沒有英文字母和半形數字，是一般句子，不是路徑
_NOT_ASCII = r"[^\W\x00-\x7f]"
SLASH_WORDS = re.compile("(?:/" + _NOT_ASCII + r"+)+/?[^\w/\\]*")
AFTER_WORD = re.compile(_NOT_ASCII)


def _name(path: str) -> str:
    """只留最後一段。最後一段就是個人資料夾時（C:/Users/某某、/home/某某），那是使用者名稱，也拿掉。"""
    parts = [p for p in re.split(r"[\\/]+", path) if p]
    if len(parts) < 2 or parts[-2].lower() in ("users", "home"):
        return "…"
    return "…/" + parts[-1]


def _hide_path(m: re.Match) -> str:
    """路徑只留檔名；用斜線隔開的中文字原樣留著。"""
    if AFTER_WORD.fullmatch(m.string[max(m.start() - 1, 0):m.start()]) and SLASH_WORDS.fullmatch(m[0]):
        return m[0]
    return _name(m[0])


def _folders(env: Mapping[str, str]) -> list[str]:
    """這台電腦的個人和暫存資料夾：名稱有空格、又沒有引號時，靠這份清單才拿得乾淨。"""
    names = ("USERPROFILE", "HOME", "LOCALAPPDATA", "APPDATA", "TEMP", "TMP", "TMPDIR", "GITHUB_WORKSPACE")
    found = {env[n].rstrip("\\/") for n in names if len(env.get(n, "").rstrip("\\/")) > 3}
    return sorted({*found, os.getcwd()}, key=len, reverse=True)


def _hide_quoted(m: re.Match) -> str:
    """引號裡是金鑰就整段遮住。"""
    value, sep = m["value"], m["sep"]
    sentence = "=" not in sep and not re.search(r"[\"']", sep) and re.search(r"\s", value)
    only_key = not re.search(_NAME + "|" + _SHORT_NAME, m["name"], re.IGNORECASE)      # 例如 KEY、MY_KEY
    if only_key and not re.match(r"(?=.*\d)(?=.*[A-Za-z]).{8,}", value):
        return m[0]
    if m["any_key"] and WORDS.fullmatch(re.sub(r"\s+", "_", value.strip())):
        return m[0]
    if sentence or value.strip().lower() in PLAIN or re.fullmatch(r"\d{1,7}", value):
        return m[0]
    return m["name"] + sep + m["q"] + HIDDEN + m["q"]


def _secrets(env: Mapping[str, str]) -> list[str]:
    """環境變數裡的金鑰，以及它換個樣子出現時的寫法（一行一行、網址編碼過）。長的排前面，先遮。"""
    values = set()
    for name, value in env.items():
        if SECRET_NAME.search(name):
            values |= {value, *value.splitlines()}
        elif login := ENV_LOGIN.search(value):        # DATABASE_URL 這類網址：遮裡面的密碼
            values |= {login[2] or login[1], unquote(login[2] or login[1])}
    # 夠長，或有英文也有數字的，當成金鑰
    values = {v for v in values if len(v) >= 8 or re.fullmatch(r"(?=.*\d)(?=.*[A-Za-z]).{6,}", v)}
    return sorted(values | {quote(v, safe=safe) for v in values for safe in ("", "/")}, key=len, reverse=True)


def clean(text: str, env: Mapping[str, str] | None = None) -> str:
    """拿掉資料夾位置、遮住金鑰。env 平常不用給，測試時才換成假的環境變數。"""
    env = os.environ if env is None else env
    for value in _secrets(env):
        text = text.replace(value, HIDDEN)
    text = PRIVATE_KEY.sub(HIDDEN, text)
    text = SECRET_VALUE.sub(HIDDEN, text)
    text = BEARER.sub(lambda m: f"{m[1]} {HIDDEN}", text)
    for pattern in URL_LOGIN:
        text = pattern.sub(lambda m: m[1] + HIDDEN + "@", text)
    text = QUOTED.sub(_hide_quoted, text)
    for pattern in (COOKIE, PAIR, *ASSIGNED, URL_PARAMETER, URL_HOOK):
        text = pattern.sub(lambda m: m[1] + HIDDEN, text)
    text = QUOTED_PATH.sub(lambda m: m["q"] + _name(m[0][1:-1]) + m["q"], text)
    for folder in _folders(env):
        # 同一個資料夾可能寫成 C:\a、C:/a 或 C:\\a
        pattern = r"[\\/]+".join(re.escape(p) for p in re.split(r"[\\/]+", folder))
        # 開頭是斜線的資料夾只從第一個斜線找起，不然一長串斜線會每個都重掃一次，很長的訊息會卡住
        pattern = (r"(?<![\\/])" if folder[0] in "\\/" else "") + pattern
        pattern += r"(?![A-Za-z0-9_-])" + _INNER + r"(?:[\\/]" + _REST + "*)?"
        text = re.sub(pattern, lambda m: _name(m[0]), text, flags=re.IGNORECASE)
    return BARE_PATH.sub(_hide_path, text)


def one_line(text: str, limit: int = LIMIT) -> str:
    """整理成一行，太長就截斷。先遮金鑰再截斷，才不會剩下半段金鑰認不出來。"""
    text = " ".join(clean(text).split())
    return text if len(text) <= limit else text[:limit] + "…"
