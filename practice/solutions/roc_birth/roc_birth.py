"""民國生日解析（參考解答）。改編自我工作中寫過的功能，情境換成軟體公司的員工名冊匯入。"""
import re
import unicodedata
from datetime import date

ROC_OFFSET = 1911
_SEP = r"[/.\-年月]"


class BirthError(ValueError):
    """str(錯誤) 就是給使用者看的原因。"""


def _split(s: str) -> tuple[int, int, int]:
    if m := re.fullmatch(rf"(\d{{4}}){_SEP}(\d{{1,2}}){_SEP}(\d{{1,2}})日?", s):
        return int(m[1]), int(m[2]), int(m[3])
    if m := re.fullmatch(rf"(\d{{1,3}}){_SEP}(\d{{1,2}}){_SEP}(\d{{1,2}})日?", s):
        return int(m[1]) + ROC_OFFSET, int(m[2]), int(m[3])
    if re.fullmatch(r"\d{8}", s) and s[:2] in ("19", "20"):
        return int(s[:4]), int(s[4:6]), int(s[6:])
    if re.fullmatch(r"\d{6,7}", s):
        s = s.zfill(7)
        return int(s[:3]) + ROC_OFFSET, int(s[3:5]), int(s[5:])
    raise BirthError("出生日期看不懂")


def parse_birth(text: str, today: date) -> date:
    s = unicodedata.normalize("NFKC", text or "").replace("民國", "").replace(" ", "").strip()
    if not s:
        raise BirthError("沒有出生日期")
    y, m, d = _split(s)
    try:
        born = date(y, m, d)
    except ValueError:
        raise BirthError("出生日期不存在") from None
    if born.year < 1900 or born > today:
        raise BirthError("出生日期不合理")
    return born
