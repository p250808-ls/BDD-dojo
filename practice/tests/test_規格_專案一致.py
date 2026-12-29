"""把 specs/專案一致.feature 接到 repo 裡的檔案上（步驟定義）。

這個檔案由 AI 維護。只讀檔案、不改任何東西。
"""
import importlib.util
import re
import subprocess
import sys
import tomllib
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


@when(parsers.re(r"數出(?P<folders>(「[^」]+」[、和])+「[^」]+」)裡一共有幾個場景"))   # 兩個以上的資料夾
def _scenarios_in(found, folders):
    """報表算的是 CI 跑的規格：specs/（步驟在 tests/）、solutions/ 底下的範例解答、第 8 章的電商資安範例。"""
    files = [f for folder in re.findall(r"「([^」]+)」", folders) for f in sorted((ROOT / folder).rglob("*.feature"))]
    found["scenarios"] = sum(_count_scenarios(f.read_text(encoding="utf-8")) for f in files)


@then("簡報範例報表寫的場景數跟它一樣")
def _deck_sample(found):
    deck = (ROOT / "site" / "deck" / "index.html").read_text(encoding="utf-8")
    said = re.findall(r"你寫的場景：(\d+) 個通過", deck)
    assert said, "簡報裡找不到範例報表的「你寫的場景：N 個通過」"
    assert all(int(n) == found["scenarios"] for n in said), f"簡報寫 {said} 個，規格裡實際有 {found['scenarios']} 個"


def _load(name: str, path: Path):
    if str(path.parent) not in sys.path:     # 守門員會載入同資料夾的 shared.py
        sys.path.insert(0, str(path.parent))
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
    # git 用 UTF-8 印中文檔名：指定 UTF-8 讀，Windows 預設編碼（例如 cp950）讀不懂時輸出才不會變成 None
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                           check=True).stdout.split()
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
    assert "git diff" not in text and "--changed " not in text, "CI 還在自己列出改到的檔案，沒有全部交給報表去找"
    report = next((s for s in _ci_steps(ci) if "tools/report.py" in s), "")
    # 報表自己跟比對的版本（PR 的基準，或 push 之前的版本）比，改到的所有檔案都算
    assert re.search(r'--changed-since "\$\{\{ github\.event\.pull_request\.base\.sha \|\| github\.event\.before \}\}"',
                     report), "CI 沒有把改到的檔案交給報表（--changed-since）"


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



def _glob(pattern: str) -> re.Pattern:
    """Claude Code 先問規則（Edit(…)）的路徑寫法，跟 .gitignore 一樣：
    開頭是 / 從專案根目錄算起；沒有 / 的規則（例如 *.feature）不管在哪一層都算；** 可以是任何層資料夾。"""
    anchored = pattern.startswith("/") or "/" in pattern.rstrip("/")
    body, out, i = pattern.lstrip("/"), "", 0
    while i < len(body):
        if body.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif body.startswith("**", i):
            out, i = out + ".*", i + 2
        elif body[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif body[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(body[i]), i + 1
    return re.compile(("^" if anchored else "^(?:.*/)?") + out + "$")


@when(parsers.re(r"拿「(?P<project>.+)」裡的每一個檔案問守門員"))
def _gate_files(found, project):
    guard = _load("guard", ROOT / ".claude" / "hooks" / "guard.py")
    files = subprocess.run(["git", "-c", "core.quotepath=false", "ls-files", "--", "."], cwd=ROOT / project,
                           capture_output=True, text=True, encoding="utf-8", check=True).stdout.splitlines()
    found["gates"] = [p for p in files if guard.is_protected(p) and not guard.SPEC.search(guard.norm(p))]
    assert found["gates"], f"{project} 裡找不到任何自動關卡的檔案"


@then(parsers.re(r"守門員認定是自動關卡的檔案，「(?P<settings>.+)」的先問規則都會先問"))
def _settings_ask(found, settings):
    import json

    asks = json.loads((ROOT / settings).read_text(encoding="utf-8"))["permissions"]["ask"]
    rules = [_glob(m[1]) for a in asks if (m := re.fullmatch(r"Edit\((.+)\)", a))]
    missing = [p for p in found["gates"] if not any(r.match(p) for r in rules)]
    assert not missing, f"守門員認定是關卡，{settings} 卻不會先問：" + "、".join(missing)


def _ci_steps(ci: str) -> list[str]:
    """CI 設定裡的每一個步驟（從「- name:」或「- uses:」開始的一段文字）。"""
    text = (ROOT / ci).read_text(encoding="utf-8")
    return re.split(r"\n(?=\s+- (?:name|uses):)", text)[1:]


@then(parsers.re(r"「(?P<ci>.+)」有跑規格變異測試，並把結果交給報表"))
def _ci_spec_mutation(ci):
    steps = _ci_steps(ci)
    runs = [s for s in steps if re.search(r"python tools/spec_mutation\.py .*--out (\S+)", s)]
    assert runs, f"{ci} 沒有跑規格變異測試（tools/spec_mutation.py）"
    out = re.search(r"--out (\S+)", runs[0])[1]
    report = next((s for s in steps if "tools/report.py" in s), "")
    # 不可以加條件（例如只在結果檔存在、或只在某個系統才交給報表）：結果檔不在時，報表要知道，才會寫「沒有跑完」並擋下
    run = re.search(r"run: >\n((?:\s+.*\n?)+)", report)
    assert run, f"{ci} 找不到報表的指令"
    plain = re.sub(r"\$\{\{.*?\}\}", "", run[1])        # 拿掉 ${{ … }}：條件式裡的選項不算「一定交給報表」
    assert re.search(rf"(^|\s)--spec-mutation {re.escape(out)}(\s|$)", plain), \
        f"{ci} 的報表沒有一定拿到規格變異測試的結果（--spec-mutation {out}）"


@then(parsers.re(r"「(?P<ci>.+)」裡的規格變異測試出錯時，報表照樣會跑"))
def _ci_spec_mutation_continue(ci):
    step = next(s for s in _ci_steps(ci) if "tools/spec_mutation.py" in s)
    assert re.search(r"continue-on-error:\s*true", step), f"{ci} 的規格變異測試出錯時，後面的報表就不會跑"


@then(parsers.re(r"只看「(?P<folder>.+)」自己的 \.gitignore，「(?P<name>.+)」也會被 git 忽略"))
def _own_gitignore(folder, name, tmp_path):
    """用起手包做的新專案只會帶走它自己的 .gitignore：放進一個空的 git 資料夾單獨檢查，不受外層的規則影響。"""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_bytes((ROOT / folder / ".gitignore").read_bytes())
    # core.excludesFile 設成空的：不看這台電腦個人的忽略清單
    done = subprocess.run(["git", "-c", "core.excludesFile=", "check-ignore", "--no-index", "-q", name], cwd=tmp_path)
    assert done.returncode == 0, f"{folder}/.gitignore 沒有寫到 {name}"


@then(parsers.re(r"「(?P<ci>.+)」有跑資安檢查，並把結果交給報表"))
def _ci_security(ci):
    """每一項都要交給整理程式；整理的結果一定交給報表，不可以加條件（結果不在時報表才會寫「沒有跑完」並擋下）。"""
    steps = _ci_steps(ci)
    summary = next((s for s in steps if "tools/security.py --out security.json" in s), "")
    missing = [o for o in ("--gitleaks", "--env", "--bandit", "--pip-audit", "--accept", "--zizmor", "--web")
               if not re.search(rf"\s{o}(\s|$)", summary)]
    assert not missing, f"{ci} 的資安檢查少了：{missing}"
    report = next((s for s in steps if "tools/report.py" in s), "")
    plain = re.sub(r"\$\{\{.*?\}\}", "", report)      # 拿掉 ${{ … }}：條件式裡的選項不算「一定交給報表」
    assert re.search(r"\s--security security\.json(\s|$)", plain), f"{ci} 的報表沒有一定拿到資安檢查的結果"


@then(parsers.re(r"「(?P<path>.+)」一開始暫時接受 (?P<n>\d+) 個漏洞"))
def _accept_empty(path, n):
    listed = tomllib.loads((ROOT / path).read_text(encoding="utf-8")).get("accept", [])
    assert str(sum(len(e["ids"]) for e in listed)) == n, listed
