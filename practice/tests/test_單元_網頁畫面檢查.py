"""選配的網頁畫面檢查：規格沒寫到的細節（單元測試，由 AI 維護）。不開瀏覽器。"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest


def _load(name: str, path: Path):
    if str(path.parent) not in sys.path:     # 報表會載入同資料夾的 clean_error.py
        sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ROOT = next(p for p in Path(__file__).resolve().parents if (p / "CLAUDE.md").is_file() and (p / "starter").is_dir())
report = _load("report", Path(__file__).parent.parent / "tools/report.py")
# web_checks.py 會載入 clean_error.py：和報表放在同一個資料夾，所以先載入報表
web_checks = _load("web_checks", ROOT / "starter/optional/web/files/tools/web_checks.py")


@pytest.mark.parametrize("path, same", [
    ("/", "/"), ("", "/"), ("/index.html", "/"), ("/a/index.html", "/a"), ("/a/", "/a"), ("/a?x=1#y", "/a"),
    ("a", "/a"), ("/%E8%A8%82%E5%96%AE", "/訂單"), ("/myindex.html", "/myindex.html")])
def test_同一頁的不同寫法(path, same):
    assert web_checks.tidy(path) == same


@pytest.mark.parametrize("path, page", [
    ("/", True), ("/orders/12", True), ("/a.html", True), ("/a.HTM?x=1", True), ("/a.pdf", False),
    ("/a.csv?x=1", False), ("/v1.2", True), ("/a.PDF", False)])
def test_看起來是網頁還是檔案(path, page):
    assert web_checks.is_page(path) is page


def _seen(**more):
    return {"path": "/", "final": "/", "width": 375, "status": 200, **more}


def test_沒有寫等級的無障礙問題_當成要擋下():
    bad, notes = web_checks.page_problems(_seen(axe=[{"impact": None, "text": "示範"}]))
    assert len(bad) == 1 and notes == []


def test_網頁上的字不會變成排版符號或通知別人():
    bad, _ = web_checks.page_problems(_seen(errors=["@someone `x` | 表格"]))
    assert bad == ["網頁的程式執行時出錯：`@someone 'x' | 表格`"]


def test_清單少寫開頭的斜線_也算同一頁():
    seen = [{**_seen(), "path": "orders", "final": "/orders", "links": ["/orders"]}]
    assert web_checks.judge(seen, {"pages": ["orders"]}, {}, [])["problems"] == []


def test_向網站要資料沒成功_只列出來():
    bad, notes = web_checks.page_problems(_seen(failed=["/api/orders"]))
    assert bad == [] and "/api/orders" in notes[0]


@pytest.mark.parametrize("url, where", [
    ("https://a.example.com:8443/x?key=1", "外部網站 `a.example.com`"),
    ("http://127.example.com/", "外部網站 `127.example.com`"),
    ("http://127.0.0.1:8000/x", "這台電腦的其他服務 `127.0.0.1:8000`"),
    ("http://127.0.0.1/", "這台電腦的其他服務 `127.0.0.1`"),
    ("ws://localhost:5173/", "這台電腦的其他服務 `localhost:5173`"),
    ("http://[::1]:80/", "這台電腦的其他服務 `::1:80`"),
    ("http://api.localhost:3000/", "這台電腦的其他服務 `api.localhost:3000`"),
    ("http://amy:secret@localhost:3000/", "這台電腦的其他服務 `localhost:3000`")])
def test_分得出外部網站和這台電腦的其他服務(url, where):
    assert web_checks.place(url) == where


@pytest.mark.parametrize("url, name", [
    ("file:///C:/Users/amy/a.png", "a.png"), ("c:\\Users\\amy\\a.png", "a.png"),
    ("C:/Users/amy/a%20b.png?x=1", "a b.png"),
    ("file:///home/amy/", "amy"), ("https://a.example.com/a.png", None), ("line://ti/p", None)])
def test_看得出網頁寫的是自己電腦裡的檔案_只留檔名(url, name):
    assert web_checks.own_file(url) == name


def test_網頁上的字有換行時_不會在報表多出一行():
    assert web_checks.quote("/a\n✅ 全部通過") == "`/a ✅ 全部通過`"


def test_連到同一個地方好幾次_只列一次():
    _, notes = web_checks.page_problems(_seen(outside=["https://a.example.com/1", "https://a.example.com/2"]))
    assert notes == ["想連到外部網站 `a.example.com`，檢查時沒有真的連"]


def test_瀏覽器只連得到這次打開的網站():
    assert web_checks.only("http://127.0.0.1:4321")["args"] == ["--proxy-bypass-list=<-loopback>;127.0.0.1:4321"]


def test_同一個問題在兩種寬度都有_只寫一次():
    seen = [_seen(width=w, missing=["/a.png"]) for w in (1280, 375)]
    assert len(web_checks.judge(seen, {"pages": ["/"]}, {}, [])["problems"]) == 1


def test_場景大綱少跑一列_算沒有執行():
    feature = "specs/畫面.feature"
    ran = [{"feature": feature, "scenario": "甲", "outcome": "passed"}]
    found = web_checks.judge([_seen()], {"pages": ["/"]}, {feature: {"甲": 2}}, ran)
    assert found["scenario_problems"] == [{"where": "甲", "text": found["scenario_problems"][0]["text"]}]
    assert found["scenario_problems"][0]["text"].startswith("沒有執行（應該 2 次，實際 1 次）")


def test_數出畫面規格每個場景要跑幾次(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "specs").mkdir()
    (tmp_path / "specs/畫面_訂單.feature").write_text("""# language: zh-TW
功能: 示範
  背景:
    假設 甲
  場景: 一次
    那麼 乙
  場景大綱: 兩次
    那麼 <字>
    例子:
      | 字 |
      | 一 |
      | 二 |
""", encoding="utf-8")
    (tmp_path / "specs/成績.feature").write_text("# language: zh-TW\n功能: 別的\n", encoding="utf-8")
    assert web_checks.expected_scenarios() == {"specs/畫面_訂單.feature": {"一次": 1, "兩次": 2}}


@pytest.mark.parametrize("data", ["null", "[]", "{}", '{"pages": 3}',
                                  '{"pages": ["/"], "features": 0, "scenarios": 0, "problems": [3]}'])
def test_結果看不懂_算沒跑完(tmp_path, data):
    (tmp_path / "w.json").write_text(data, encoding="utf-8")
    rows, _, status = report.web_checks(str(tmp_path / "w.json"))
    assert status == "failed" and "沒有跑完" in rows[0]


def test_畫面規格是空的_不可以算通過(tmp_path):
    found = web_checks.judge([_seen()], {"pages": ["/"]}, {"specs/畫面.feature": {}}, [])
    (tmp_path / "w.json").write_text(json.dumps(found), encoding="utf-8")
    assert report.web_checks(str(tmp_path / "w.json"))[2] == "failed"
