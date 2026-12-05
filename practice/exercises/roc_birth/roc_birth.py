"""練習：民國生日解析。程式由 AI 寫；先確認你的規格全部是紅的，再請 AI 寫這裡。"""
from datetime import date


class BirthError(ValueError):
    """str(錯誤) 就是給使用者看的原因。"""


def parse_birth(text: str, today: date) -> date:
    raise NotImplementedError("功能還沒寫")
