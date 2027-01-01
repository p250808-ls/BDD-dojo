"""把 specs/網頁畫面檢查.feature 接到 tools/report.py 和起手包選配的 tools/web_checks.py 上（步驟定義）。

這個檔案由 AI 維護。不開瀏覽器：直接給「瀏覽器看到的事」，檢查怎麼判斷、報表怎麼寫。
真的瀏覽器由 starter/optional/web/try_kit.py 試跑。
"""
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../specs/網頁畫面檢查.feature")


def _repo_root() -> Path:
    for folder in Path(__file__).resolve().parents:
        if (folder / "CLAUDE.md").is_file() and (folder / "starter").is_dir():
            return folder
    raise FileNotFoundError("找不到 repo 的根目錄")


def _load(name: str, path: Path):
    if str(path.parent) not in sys.path:     # 守門員會載入同資料夾的 shared.py，報表會載入 clean_error.py
        sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ROOT = _repo_root()
report = _load("report", Path(__file__).parent.parent / "tools/report.py")
web_checks = _load("web_checks", ROOT / "starter/optional/web/files/tools/web_checks.py")
FEATURE = "specs/畫面.feature"


def _git(repo, *args):
    subprocess.run(["git", "-c", "core.hooksPath=", *args], cwd=repo, check=True, capture_output=True)


def _add(run, path, text="x\n"):
    target = run["repo"] / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    _git(run["repo"], "add", "-f", path)


@pytest.fixture
def run(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    monkeypatch.chdir(repo)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)     # 在 GitHub 上跑測試時，不要寫進真的摘要頁
    return {"repo": repo, "seen": [], "config": {"pages": [], "skip": []}, "expected": {}, "ran": [], "web": None}


def _page(run, path):
    """這一頁在手機寬度看到的事。"""
    return next(s for s in run["seen"] if s["path"] == path and s["width"] == 375)


@given(parsers.re(r"網站有「(?P<one>[^」]+)」和「(?P<two>[^」]+)」兩頁，都正常"))
def _two_pages(run, one, two):
    run["config"]["pages"] = [one, two]
    run["seen"] = [{"path": p, "final": p, "width": w, "status": 200} for p in (one, two) for w in (1280, 375)]


@given(parsers.re(r"畫面規格有 (?P<n>\d+) 個場景，全部照著操作通過"))
def _scenes(run, n):
    names = [f"場景{i}" for i in range(int(n))]
    run["expected"] = {FEATURE: dict.fromkeys(names, 1)}
    run["ran"] = [{"feature": FEATURE, "scenario": name, "outcome": "passed"} for name in names]


@given(parsers.re(r"「(?P<path>[^」]+)」這一頁(?P<what>(?!有連結).+)"))
def _problem(run, path, what):
    seen = _page(run, path)
    word = (re.search("「(.+)」", what) or [None, ""])[1]
    if code := re.search(r"錯誤代號是 (\d+)", what):
        seen["status"] = int(code[1])
    elif what == "連不上":
        seen.update(status=None, failure="示範")
    elif what == "是空白的":
        seen["blank"] = True
    elif what.endswith("網站卻回首頁"):
        seen["swapped"] = [word]
    elif what.endswith("是壞掉的檔案"):
        seen["broken"] = [word]
    elif what.startswith("的圖片寫成"):
        seen["own"] = [word]
    elif what.startswith("找不到圖片"):
        seen["missing"] = [word]
    elif what == "的程式執行時出錯":
        seen["errors"] = ["TypeError: 示範"]
    elif what == "在手機上要左右滑才看得完":
        seen["wide"] = True
    elif what.endswith("的無障礙問題"):
        level = {"重大": "critical", "嚴重": "serious", "中等": "moderate", "輕微": "minor"}[word]
        seen["axe"] = [{"impact": level, "text": "示範"}]
    elif what == "沒有手機設定":
        seen["tiny"] = True
    elif what.startswith(("被帶到外部網站", "被帶到這台電腦的其他服務")):
        seen["away"] = f"http://{word}/a"
    elif what.startswith("打開後被帶到"):
        seen["final"] = word
    elif what.startswith(("想連到外部網站", "想連到這台電腦的其他服務")):
        seen["outside"] = [f"http://{word}/a"]
    else:
        raise AssertionError(f"沒有接上：{what}")


@given(parsers.re(r"(?P<where>網頁的程式|打不開的頁面|畫面規格)出錯，錯誤是「(?P<error>.+)」"))
def _error(run, where, error):
    if where == "畫面規格":
        run["expected"] = {FEATURE: {"送出訂單": 1}}
        run["ran"] = [{"feature": FEATURE, "scenario": "送出訂單", "outcome": "failed", "error": error}]
    else:
        run["seen"][0].update({"errors": [error]} if where == "網頁的程式" else {"status": None, "failure": error})


@given(parsers.re(r"「(?P<path>[^」]+)」這一頁有連結到「(?P<link>.+)」"))
def _link(run, path, link):
    """跟真的一樣：連到別的網站的連結，瀏覽器那一段就不會交過來。"""
    _page(run, path)["links"] = [link] if link.startswith("/") else []


@given(parsers.re(r"使用者同意不檢查「(?P<path>.+)」，原因是「(?P<reason>.+)」"))
def _skip(run, path, reason):
    run["config"]["skip"] = [{"path": path, "reason": reason}]


@given("檢查清單裡一頁都沒有")
def _no_pages(run):
    assert run["seen"] == []


@given(parsers.re(r"畫面規格的「(?P<name>.+)」場景(?P<how>操作後對不上|有一句沒接上檢查|被跳過|沒有任何測試接上)"))
def _bad_scene(run, name, how):
    run["expected"] = {FEATURE: {name: 1}}
    outcome = {"操作後對不上": "failed", "有一句沒接上檢查": "failed", "被跳過": "skipped"}.get(how)
    run["ran"] = [{"feature": FEATURE, "scenario": name, "outcome": outcome, "error": "示範"}] if outcome else []


@given("專案還沒有畫面規格")
def _no_scenes(run):
    assert run["expected"] == {}


@given(parsers.re(r"網頁畫面檢查(?P<how>中途出錯，沒有產生結果|產生的結果看不懂)"))
def _broken(run, how):
    run["web"] = "" if how.startswith("中途") else "這不是結果"


@given(parsers.re(r"專案裡有「(?P<path>.+)」，但沒有裝網頁畫面檢查"))
def _not_installed(run, path):
    _add(run, path)


@given("專案裡沒有網頁")
def _no_web(run):
    _add(run, "app/main.py")


@when("檢查網頁畫面、產生中文報表")
def _judge(run, tmp_path, capsys):
    result = web_checks.judge(run["seen"], run["config"], run["expected"], run["ran"])
    run["web"] = json.dumps(result, ensure_ascii=False)
    _report(run, tmp_path, capsys)


@when("產生中文報表")
def _report(run, tmp_path, capsys):
    results = [{"name": "示範功能", "uri": "specs/示範.feature", "elements": [
        {"id": "test_1", "name": "示範", "steps": [
            {"keyword": "當", "name": "做一件事", "result": {"status": "passed"}}]}]}]
    (tmp_path / "report.json").write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
    args = [str(tmp_path / "report.json")]
    if run["web"] is not None:
        if run["web"]:
            (tmp_path / "web.json").write_text(run["web"], encoding="utf-8")
        args += ["--web", str(tmp_path / "web.json")]
    run["code"] = report.main(args)
    run["text"] = capsys.readouterr().out


@then(parsers.re(r"結論是「(?P<verdict>.+)」"))
def _verdict(run, verdict):
    first = next(line for line in run["text"].splitlines() if line.startswith(("✅", "❌")))
    said = "可以合併" if first.startswith("✅") else "不能合併"
    assert (said, run["code"]) == (verdict, 0 if verdict == "可以合併" else 1), run["text"]


@then(parsers.re(r"報表寫「(?P<text>.+)」"))
def _says(run, text):
    assert text in run["text"].replace("**", ""), run["text"]


@then(parsers.re(r"報表沒有寫「(?P<text>.+)」"))
def _not_says(run, text):
    assert text not in run["text"], run["text"]


@then(parsers.re(r"報表「(?P<name>.+)」這一項標示「(?P<mark>.+)」"))
def _marked(run, name, mark):
    assert f"| {mark} {name} |" in run["text"], run["text"]


@then("有裝網頁畫面檢查時，CI 會執行它，並把結果交給報表")
def _ci():
    text = (ROOT / "starter/project/.github/workflows/ci.yml").read_text(encoding="utf-8")
    jobs = dict(re.findall(r"\n  (\w+):\n(    name:.*?)(?=\n  \w+:\n    name:|\Z)", text, re.S))
    installed = "hashFiles('tools/web_checks.py') != ''"
    steps = re.split(r"\n(?=      - )", jobs["web"])
    runs = [s for s in steps if "python tools/web_checks.py" in s]
    saves = [s for s in steps if "upload-artifact" in s and "path: web-results/" in s]
    assert runs and all(f"if: {installed}" in s and "continue-on-error" not in s for s in runs)
    assert saves and all(f"if: always() && {installed}" in s for s in saves)
    assert re.search(r"needs: \[.*\bweb\b.*\]", jobs["check"]) and "if: always()" in jobs["check"]
    assert f"${{{{ {installed} && '--web web-results/web.json' || '' }}}}" in jobs["check"]


@then(parsers.re(r"守門員和中文報表把「(?P<path>.+)」當成「(?P<what>.+)」"))
def _gate(path, what):
    guard = _load("guard", ROOT / ".claude/hooks/guard.py")
    kinds = {"自動關卡" if guard.is_protected(path) and not guard.SPEC.search(path) else "一般檔案",
             {"關卡": "自動關卡"}.get(report.kind(path), "一般檔案")}
    assert kinds == {what}
