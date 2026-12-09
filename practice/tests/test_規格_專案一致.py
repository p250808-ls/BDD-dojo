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


def _count_scenarios(feature: str) -> int:
    """場景算 1 個；場景大綱的例子表格，每一列（不算標題列）算 1 個，跟報表的算法一樣。"""
    count, in_outline, header_next = 0, False, False
    for line in (raw.strip() for raw in feature.splitlines()):
        if line.startswith("場景:"):
            count, in_outline = count + 1, False
        elif line.startswith("場景大綱:"):
            in_outline = True
        elif in_outline and line.startswith("例子:"):
            header_next = True
        elif in_outline and line.startswith("|"):
            if header_next:
                header_next = False
            else:
                count += 1
    return count


@when(parsers.re(r"數出「(?P<a>.+)」和「(?P<b>.+)」裡一共有幾個場景"))
def _scenarios_in(found, a, b):
    """報表算的是 CI 跑的規格：specs/（步驟在 tests/）和 solutions/ 底下的範例解答。"""
    files = sorted((ROOT / a).rglob("*.feature")) + sorted((ROOT / b).rglob("*.feature"))
    found["scenarios"] = sum(_count_scenarios(f.read_text(encoding="utf-8")) for f in files)


@then("簡報範例報表寫的場景數跟它一樣")
def _deck_sample(found):
    deck = (ROOT / "site" / "deck" / "index.html").read_text(encoding="utf-8")
    said = re.findall(r"你寫的場景：(\d+) 個通過", deck)
    assert said, "簡報裡找不到範例報表的「你寫的場景：N 個通過」"
    assert all(int(n) == found["scenarios"] for n in said), f"簡報寫 {said} 個，規格裡實際有 {found['scenarios']} 個"

