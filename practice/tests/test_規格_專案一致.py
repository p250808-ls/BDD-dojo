"""把 specs/專案一致.feature 接到 repo 裡的檔案上（步驟定義）。

這個檔案由 AI 維護。只讀檔案、不改任何東西。
"""
import importlib.util
import re
import subprocess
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


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# 專案裡沒有、但規則要認得的寫法（深一層的設計檔、大寫、反斜線）
EXTRA_PATHS = ["ux/記帳/設計.json", "UX/流程/設計.JSON", "a/ux/b/c.json", "Practice\\Specs\\A.FEATURE",
               "x/pytest.ini", "practice/.coveragerc", "app/ux.json", "practice/tests/conftest.py"]


@when("拿專案裡的每一個檔案，分別問守門員和中文報表")
def _ask_both(found):
    guard = _load("guard", ROOT / ".claude" / "hooks" / "guard.py")
    report = _load("report", ROOT / "practice" / "tools" / "report.py")
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    paths = files + EXTRA_PATHS
    found["guard"] = {p: ("規格" if guard.SPEC.search(guard.norm(p)) else "關卡" if guard.is_protected(p) else "")
                      for p in paths}
    found["report"] = {p: report.kind(p) for p in paths}


@then("兩邊判斷是規格的檔案一樣，判斷是自動關卡的檔案也一樣")
def _same_kinds(found):
    diff = {p: (g, found["report"][p]) for p, g in found["guard"].items() if g != found["report"][p]}
    assert not diff, "（守門員, 報表）判斷不一樣的檔案：" + str(diff)


@then(parsers.re(r"「(?P<ci>.+)」把這次改到的所有檔案交給報表，沒有先只挑 \.feature 或用自己的規則篩選"))
def _ci_passes_all(ci):
    text = (ROOT / ci).read_text(encoding="utf-8")
    assert "'*.feature'" not in text, "CI 還在用 git diff 只挑 .feature"
    assert "--changed-specs" not in text and "--changed-gates" not in text, "CI 還在自己分規格和關卡"
    assert re.search(r"args\+=\(--changed ", text), "CI 沒有把改到的檔案交給報表（--changed）"


@when(parsers.re(r"數出「(?P<folder>[^」]+)」裡一共有幾個場景"))
def _scenarios_in_one(found, folder):
    files = sorted((ROOT / folder).rglob("*.feature"))
    found["scenarios"] = sum(_count_scenarios(f.read_text(encoding="utf-8")) for f in files)


@then("簡報每一處提到 E2E 場景數的地方都跟它一樣")
def _deck_e2e(found):
    deck = (ROOT / "site" / "deck" / "index.html").read_text(encoding="utf-8")
    said = [n for line in deck.splitlines() if "E2E" in line for n in re.findall(r"(\d+) 個[^，。<]{0,8}場景", line)]
    assert said, "簡報裡找不到 E2E 的場景數"
    real = found["scenarios"]
    assert all(int(n) == real for n in said), f"簡報寫 {said} 個，E2E 規格裡實際有 {real} 個"


def _verdicts() -> set[str]:
    """中文報表實際會寫的兩種結論（拿掉粗體記號）。"""
    report = _load("report", ROOT / "practice" / "tools" / "report.py")
    ok = {"name": "f", "uri": "f.feature", "elements": [
        {"id": "a", "name": "a", "steps": [{"name": "x", "keyword": "當", "result": {"status": "passed"}}]}]}
    bad = {"name": "f", "uri": "f.feature", "elements": [
        {"id": "a", "name": "a", "steps": [{"name": "x", "keyword": "當", "result": {"status": "failed",
                                                                                   "error_message": "E x"}}]}]}
    out = set()
    for results in ([ok], [bad]):
        text, _ = report.build(results, {}, None, None, [], "t")
        out.add(next(line for line in text.splitlines() if line.startswith(("✅", "❌"))).replace("**", ""))
    return out


@then(parsers.re(r"「(?P<path>.+)」裡每一句「能不能合併」的結論，都是中文報表實際會寫的結論"))
def _same_verdicts(path):
    verdicts = _verdicts()
    # 範例報表寫在反引號裡（run: `✅ ……`），取反引號後面的文字
    lines = [ln.split("`")[-1].strip() for ln in (ROOT / path).read_text(encoding="utf-8").splitlines()]
    said = [ln for ln in lines if ln.startswith(("✅", "❌")) and "合併" in ln]
    assert said, f"{path} 裡找不到結論"
    wrong = [ln for ln in said if ln not in verdicts]
    assert not wrong, f"這些結論跟報表寫的不一樣：{wrong}；報表實際寫的是：{sorted(verdicts)}"


@when(parsers.re(r"讀出第 4 章教的分支保護「Required approvals」要設幾個"))
def _approvals(found):
    page = (ROOT / "site" / "stage3.html").read_text(encoding="utf-8")
    m = re.search(r"Required approvals 設 (\d+)", page)
    assert m, "第 4 章找不到 Required approvals 的設定"
    found["approvals"] = int(m[1])


@then("設的是 0 個時，網站每一頁都沒有說合併前要有人核准")
def _no_approval_claim(found):
    if found["approvals"]:
        return
    pages = sorted((ROOT / "site").rglob("*.html")) + sorted((ROOT / "site").rglob("*.js"))
    wrong = [f"{p.relative_to(ROOT)}：{m[0]}" for p in pages
             for m in re.finditer(r"[^。<>]*核准[^。<>]*合併[^。<>]*", p.read_text(encoding="utf-8"))]
    assert not wrong, "第 4 章教的是 Required approvals 設 0，這些地方卻說合併要有人核准：" + str(wrong)

