"""練習：民國生日解析。先寫測試，再來寫這裡。"""
from datetime import date


class BirthError(ValueError):
    """str(錯誤) 就是給使用者看的原因。"""


def parse_birth(text: str, today: date) -> date:
    raise NotImplementedError("先寫測試，看它變紅，再來寫這裡")
