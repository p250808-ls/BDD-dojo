"""把 specs/專案一致.feature 接到 repo 裡的檔案上（步驟定義）。

這個檔案由 AI 維護。只讀檔案、不改任何東西。
"""
import re
from pathlib import Path

import pytest
from pytest_bdd import parsers, scenarios, then, when

scenarios("../specs/專案一致.feature")


def _repo_root() -> Path:
    """往上找到 repo 的根目錄（變異測試會把 tests/ 複製到別的地方跑）。"""
    for folder in Path(__file__).resolve().parents:
        if (folder / "CLAUDE.md").is_file() and (folder / "starter").is_dir():
            return folder
    raise FileNotFoundError("找不到 repo 的根目錄")


ROOT = _repo_root()
# 反引號裡、有資料夾又有副檔名的路徑，才當成「檔案」；有 * 的是規則（例如 specs/*.feature），不檢查
FILE_PATH = re.compile(r"`([^`*\s]+/[^`*\s]+\.[A-Za-z]+)`")


@pytest.fixture
def found():
    return {}


@when(parsers.re(r"讀出「(?P<doc>.+)」提到的檔案"))
def _mentioned(found, doc):
    text = (ROOT / doc).read_text(encoding="utf-8")
    found["paths"] = sorted(set(FILE_PATH.findall(text)))
    assert found["paths"], f"{doc} 裡找不到任何檔案路徑"


@then("每個檔案都真的存在")
def _all_exist(found):
    missing = [p for p in found["paths"] if not (ROOT / p).exists()]
    assert not missing, "提到了，但 repo 裡沒有：" + "、".join(missing)


@then(parsers.re(r"「(?P<copy>.+)」和「(?P<main>.+)」的內容一模一樣"))
def _same(copy, main):
    assert (ROOT / copy).read_bytes() == (ROOT / main).read_bytes(), f"{copy} 跟 {main} 不一樣了：改了一份要同步另一份"
