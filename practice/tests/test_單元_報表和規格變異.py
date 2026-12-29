"""測試 tools/report.py 和 tools/spec_mutation.py：失敗原因怎麼分、跑太久怎麼算、原本的錯誤有沒有遮住。

跑太久用假的執行結果測，不會真的等。金鑰全部是假的，而且拆開來寫，金鑰掃描才不會誤認成真的金鑰。
"""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

TOOLS = Path(__file__).parent.parent / "tools"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


report, tool = _load("report"), _load("spec_mutation")
SECRET = "sk-" + "ant-" + "FAKE0fake1FAKE2fake3"
SAME, SLOW, NO_PAGE, BROKEN = "結果和規格不一樣", "等太久", "網頁打不開", "步驟出錯"


# ── 報表：四種失敗原因 ──

@pytest.mark.parametrize("error, kind", [
    ("AssertionError: assert '1' == '2'", SAME),
    ("AssertionError", SAME),
    ("assert '1' == '2'", SAME),
    ("AssertionError: 打不開 net::ERR_FAILED", SAME),
    ("Failed: DID NOT RAISE <class 'ValueError'>", SAME),
    ("看不出是哪一種錯誤", SAME),
    ("playwright._impl._errors.Error: Page.goto: net::ERR_CONNECTION_REFUSED at http://127.0.0.1:1/", NO_PAGE),
    ("playwright._impl._errors.TimeoutError: Locator.click: Timeout 5000ms exceeded.", SLOW),
    ("playwright._impl._errors.Error: Timeout 5000ms exceeded.", SLOW),
    ("subprocess.TimeoutExpired: Command 'x' timed out after 5 seconds", SLOW),
    ("selenium.common.exceptions.TimeoutException: Message: 沒有出現", SLOW),
    ("httpx.ReadTimeout: 沒有回應", SLOW),
    ("httpx.ConnectTimeout", SLOW),
    ("TimeoutError", SLOW),
    ("Failed: Timeout >5.0s", SLOW),
    ("ValueError: 設定寫著 TimeoutError", BROKEN),
    ("KeyError: 'token'", BROKEN),
    ("NoPermission: 不能存取", BROKEN),
    ("StopIteration", BROKEN),
])
def test_失敗原因分成四種(error, kind):
    assert report.explain(f"第一行\nE   {error}\nE   第二行").startswith(kind)


def test_還沒接上步驟和功能還沒寫_說明不變():
    no_step = report.explain("E   StepDefinitionNotFoundError: Timeout 5000ms exceeded")
    assert no_step.startswith("這句規格還沒有對應的程式")
    assert report.explain("E   NotImplementedError: net::ERR_FAILED").startswith("功能還沒寫")


# ── 報表：跑太久和原本的錯誤 ──

GOOD = {"total": 3, "killed": 3, "survived": [], "unchecked": [], "fixed": [], "features": ["specs/支出.feature"]}
PLACE = {"file": "specs/支出.feature", "line": 5, "text": "那麼 金額是「120」"}
TOO_LONG = PLACE | {"changed": "「120」改成「121」", "seconds": 300}


def _build(spec_mutation: dict) -> tuple[str, bool]:
    steps = [{"keyword": "那麼", "name": "金額是「120」", "result": {"status": "passed"}}]
    feature = {"name": "支出", "uri": "specs/支出.feature",
               "elements": [{"id": "test_合計", "name": "合計", "steps": steps}]}
    return report.build([feature], {}, None, None, [], "測試報表", spec_mutation=spec_mutation)


def test_跑太久會寫出是哪一句和幾秒_但不擋合併():
    text, ok = _build(GOOD | {"timeouts": [TOO_LONG]})
    assert ok
    assert "；**有 1 個跑太久**，沒辦法檢查 |" in text
    assert "有 1 個跑太久（只列出，不擋合併）" in text
    assert "- `specs/支出.feature` 第 5 行：那麼 金額是「120」（「120」改成「121」，跑了 300 秒）" in text


def test_每一個值都跑太久_擋合併_也看得到是哪一句():
    text, ok = _build(GOOD | {"total": 0, "killed": 0, "timeouts": [TOO_LONG]})
    assert not ok
    assert "規格預期值一次都沒有改掉" in text
    assert "（「120」改成「121」，跑了 300 秒）" in text
    assert "不擋合併" not in text


def test_沒有跑太久時_報表不提這件事():
    text, ok = _build(GOOD | {"timeouts": []})
    assert ok
    assert "跑太久" not in text


def test_沒被檢查的句子附上原本的錯誤_金鑰和資料夾已遮住():
    error = f"ValueError: 讀不到 /home/bob/x/main.py，金鑰 {SECRET}"
    text, ok = _build(GOOD | {"unchecked": [PLACE | {"reason": "步驟出錯，沒辦法判斷", "error": error}]})
    assert ok
    assert "原本的錯誤：`ValueError: 讀不到 …/main.py，金鑰 （已隱藏）`" in text


# ── 規格變異測試：跑太久、步驟出錯和真的抓到，要分清楚 ──

FEATURE = """# language: zh-TW
功能: 支出

  場景: 合計
    當 算錢
    那麼 金額是「120」
    而且 說明是「餐飲」
"""


@pytest.fixture
def project(tmp_path, monkeypatch):
    """只有一份規格的小專案；不真的跑 pytest，由各個測試決定每次執行的結果。"""
    (tmp_path / "specs").mkdir()
    feature = tmp_path / "specs" / "支出.feature"
    feature.write_text(FEATURE, encoding="utf-8")
    bound = {feature: {"test": tmp_path / "test_支出.py", "scenarios": {"合計"}}}
    monkeypatch.setattr(tool, "bound_features", lambda _project: bound)
    return tmp_path


def _main(project: Path, monkeypatch, answer) -> tuple[dict, list[str]]:
    """answer(規格內容) 決定這次執行的結果。回傳（結果檔, 跑過的規格內容）。"""
    seen = []

    def run_one(_copy, _feature, _test, text):
        seen.append(text)
        return answer(text)
    monkeypatch.setattr(tool, "run_one", run_one)
    out = project / "out.json"
    assert tool.main(["--project", str(project), "--out", str(out), "--jobs", "1"]) == 0
    return json.loads(out.read_text(encoding="utf-8")), seen


def test_跑太久不算抓到_也不再重試(project, monkeypatch):
    def answer(text):
        if "「120」" not in text:
            return tool.Run("timeout", "", 300.4)
        return tool.Run("passed" if "「餐飲」" in text else "failed")
    result, seen = _main(project, monkeypatch, answer)
    assert (result["total"], result["killed"], result["survived"]) == (1, 1, [])
    assert result["timeouts"] == [{"file": "specs/支出.feature", "line": 6, "text": "那麼 金額是「120」",
                                   "changed": "「120」改成「121」", "seconds": 300}]
    assert [s["line"] for s in result["unchecked"]] == [6]
    assert "跑太久" in result["unchecked"][0]["reason"]
    assert len(seen) == 3      # 沒改跑一次、兩個值各跑一次


def test_還沒改任何值就跑太久_每一句各列一次(project, monkeypatch):
    result, seen = _main(project, monkeypatch, lambda _text: tool.Run("timeout", "", 300))
    assert (result["total"], result["killed"], result["then_checked"]) == (0, 0, 0)
    assert [t["line"] for t in result["timeouts"]] == [6, 7]
    assert len(seen) == 1


def test_步驟出錯不算抓到_附上原本的錯誤(project, monkeypatch):
    def answer(text):
        if "「餐飲」" not in text:
            return tool.Run("error", "ValueError: 沒有這個分類")
        return tool.Run("passed" if "「120」" in text else "failed")
    result, _seen = _main(project, monkeypatch, answer)
    assert (result["total"], result["killed"], result["timeouts"]) == (1, 1, [])
    assert [(s["line"], s["error"]) for s in result["unchecked"]] == [(7, "ValueError: 沒有這個分類")]


def test_門檻值試到跑太久就停():
    tried = []

    def run(value):
        tried.append(value)
        return tool.Run("timeout", "", 300)
    done, value = tool.tighter(run, "5", "0")
    assert (done.status, tried, value) == ("timeout", ["3"], "3")


def _run_one(tmp_path, monkeypatch, fake):
    """用假的 pytest 執行一次 run_one；回傳（結果, 執行時的規格內容, 執行後的規格內容）。"""
    target, during = tmp_path / "a.feature", []
    target.write_text("原本的規格", encoding="utf-8")

    def run(command, **options):
        during.append(target.read_text(encoding="utf-8"))
        return fake(command, options)
    monkeypatch.setattr(tool, "subprocess", SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired))
    done = tool.run_one(tmp_path, Path("a.feature"), Path("test_a.py"), "改過的規格")
    return done, during, target.read_text(encoding="utf-8")


def test_超過時間上限會停掉_並還原規格(tmp_path, monkeypatch):
    def fake(command, options):
        assert options["timeout"] == 300
        raise subprocess.TimeoutExpired(command, options["timeout"])
    done, during, after = _run_one(tmp_path, monkeypatch, fake)
    assert (done.status, during, after) == ("timeout", ["改過的規格"], "原本的規格")


@pytest.mark.parametrize("code, output, status, error", [
    (0, "1 passed", "passed", ""),
    (1, "E   AssertionError: x\nFAILED test_a.py::test_合計 - AssertionError: x", "failed", ""),
    (1, "E   assert '1' == '2'\nFAILED test_a.py::test_合計 - assert '1' == '2'", "failed", ""),
    (1, f"E   ValueError: 金鑰 {SECRET} 不對\nFAILED test_a.py::test_合計 - ValueError: x", "error",
     "ValueError: 金鑰 （已隱藏） 不對"),
    (1, "FAILED test_a.py::test_合計 - ValueError: 轉不過去", "error", "ValueError: 轉不過去"),
    (2, "", "error", "沒有留下錯誤訊息"),
    (1, "E   pytest_bdd.exceptions.StepDefinitionNotFoundError: 沒有這一句", "no_step", ""),
], ids=["通過", "比對沒過", "比對沒過（沒寫說明）", "步驟出錯", "只有摘要", "什麼都沒有", "對不上步驟"])
def test_依照執行結果分類_步驟出錯時留下遮過的錯誤(tmp_path, monkeypatch, code, output, status, error):
    done, _during, after = _run_one(
        tmp_path, monkeypatch, lambda command, _options: subprocess.CompletedProcess(command, code, output, ""))
    assert (done.status, done.error, after) == (status, error, "原本的規格")


def test_錯誤有好幾行時_先遮整段再挑一行():
    dashes = "-" * 5
    text = tool.original_error(f"E   ValueError: {dashes}BEGIN PRIVATE KEY{dashes}\nE   FAKE0fake1FAKE2fake3")
    assert text == "ValueError: （已隱藏）"


def test_畫面用英文編碼時_摘要照樣印得出來(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONUTF8"} | {"PYTHONIOENCODING": "cp1252"}
    done = subprocess.run([sys.executable, str(TOOLS / "spec_mutation.py"), "--project", str(tmp_path),
                           "--out", str(tmp_path / "out.json")], capture_output=True, env=env)
    assert done.returncode == 0, done.stderr.decode("utf-8", errors="replace")
    assert "規格預期值：改掉 0 個" in done.stdout.decode("utf-8")
