"""把 specs/PostgreSQL檢查.feature 接到 tools/report.py 和起手包選配的 tools/db_checks.py 上（步驟定義）。

這個檔案由 AI 維護。不開資料庫：直接給「從資料庫看到的事」，檢查怎麼判斷、報表怎麼寫。
真的 PostgreSQL 由 starter/optional/database/try_kit.py 試跑。
"""
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../specs/PostgreSQL檢查.feature")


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
db_checks = _load("db_checks", ROOT / "starter/optional/database/files/tools/db_checks.py")
FEATURE = "specs/資料庫.feature"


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
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)     # 在 GitHub 上跑測試時，不要寫進真的摘要頁
    return {"repo": repo, "facts": {"version": "16.0", "tables": {}}, "expected": {}, "ran": [], "db": None,
            "config": {"app_role": "app_user", "tenant_tables": {}, "shared_tables": []}}


PROBLEMS = {
    "沒有打開客戶隔離": {"rls": False},
    "看得到別的客戶的資料": {"cross": ["read"]},
    "改得到別的客戶的資料": {"cross": ["update"]},
    "刪得掉別的客戶的資料": {"cross": ["delete"]},
    "可以用別的客戶的名義新增資料": {"cross": ["insert"]},
    "可以把自己的資料改成別的客戶的": {"cross": ["give"]},
    "沒有說是哪個客戶時，還看得到資料": {"unset": True},
    "可以被程式的帳號一次清空": {"truncate": True},
    "沒有放兩個客戶的假資料": {"empty": True},
    "連自己的資料都看不到": {"blind": True},
    "沒有分客戶的欄位": {"no_column": True},
    "改得到系統內建的資料": {"cross": ["builtin"]},
}
ROLES = {"是資料庫的管理員": "superuser", "可以跳過客戶隔離": "bypassrls", "是資料表的主人": "owner"}


@given(parsers.re(r"資料庫有「每個客戶分開」的表「(?P<one>.+)」，和「大家共用」的表「(?P<two>.+)」，都正常"))
def _tables(run, one, two):
    run["config"] |= {"tenant_tables": {one: "customer_id"}, "shared_tables": [two]}
    run["facts"]["tables"] = {one: {"columns": ["id", "customer_id"], "column": "customer_id", "rls": True},
                              two: {"columns": ["name"]}}


@given(parsers.re(r"資料庫只有「大家共用」的表「(?P<name>.+)」"))
def _shared_only(run, name):
    run["config"]["shared_tables"] = [name]
    run["facts"]["tables"] = {name: {"columns": ["name"]}}


@given(parsers.re(r"「(?P<name>\w+)」這張表(?P<what>.+)"))
def _problem(run, name, what):
    run["facts"]["tables"][name] |= PROBLEMS[what]


@given(parsers.re(r"程式用的帳號(?P<what>.+)"))
def _role(run, what):
    run["facts"]["role"] = [ROLES[what]]


@given(parsers.re(r"資料庫多了一張沒寫進清單的表「(?P<name>.+)」"))
def _extra(run, name):
    run["facts"]["tables"][name] = {"columns": ["id"]}


@given(parsers.re(r"清單多寫了一張資料庫沒有的表「(?P<name>.+)」"))
def _gone(run, name):
    run["config"]["shared_tables"].append(name)


@given(parsers.re(r"「(?P<name>.+)」在清單裡也寫成「大家共用」"))
def _twice(run, name):
    run["config"]["shared_tables"].append(name)


@given("資料庫裡一張表都沒有")
def _no_tables(run):
    assert run["facts"]["tables"] == {}


@given(parsers.re(r"合併過的建表檔案「(?P<name>.+)」又被改了"))
def _changed(run, name):
    run["facts"]["changed"] = [name]


@given(parsers.re(r"新的建表檔案會刪掉資料「(?P<word>.+)」"))
def _destroys(run, word):
    run["facts"]["destroys"] = [("db/migrations/0002.sql", word)]


@given(parsers.re(r"有一個會跳過隔離的函式「(?P<name>.+)」"))
def _function(run, name):
    run["facts"]["functions"] = [name]


@given(parsers.re(r"「大家共用」的表「(?P<name>\w+)」(?P<what>有分客戶的欄位|接到每個客戶分開的表)「(?P<word>\w+)」"))
def _mixed(run, name, what, word):
    run["config"]["shared_tables"].append(name)
    column = what == "有分客戶的欄位"
    run["facts"]["tables"][name] = {"columns": ["id", word] if column else ["id"], "refs": [] if column else [word]}


@given(parsers.re(r"使用者同意「(?P<name>.+)」共用，原因是「(?P<reason>.+)」"))
def _reason(run, name, reason):
    run["config"]["shared_reasons"] = {name: reason}


@given(parsers.re(r"「(?P<name>\w+)」的外鍵沒有一起帶客戶，接到「(?P<other>\w+)」"))
def _loose(run, name, other):
    run["facts"]["tables"][name]["loose"] = [other]


@given(parsers.re(r"「(?P<name>\w+)」試著新增時出錯"))
def _unsure(run, name):
    run["facts"]["tables"][name]["unsure"] = ["insert"]


@given(parsers.re(r"程式可以從「(?P<name>\w+)」這張檢視表寫入"))
def _view_writes(run, name):
    run["facts"]["tables"][name]["view_writes"] = True


@given(parsers.re(r"「(?P<name>.+)」有些資料沒有寫是哪個客戶的"))
def _nobody(run, name):
    run["facts"]["tables"][name]["nobody"] = True


@given(parsers.re(r"「(?P<name>\w+)」跟著「(?P<parent>\w+)」分客戶"))
def _follows(run, name, parent):
    run["config"]["tenant_tables"] = {name: f"ticket_id -> {parent}", **run["config"]["tenant_tables"]}
    run["facts"]["tables"] = {name: {"columns": ["id", "ticket_id"], "column": "ticket_id", "rls": True},
                              **run["facts"]["tables"]}


@given("這是第一次推送")
def _first(run):
    run["facts"] |= {"first": True, "compared": False}


@given("找不到 main 的版本可以比對")
def _no_base(run):
    run["facts"]["compared"] = False


@given(parsers.re(r"資料庫規格有 (?P<n>\d+) 個場景，全部通過"))
def _scenes(run, n):
    names = [f"場景{i}" for i in range(int(n))]
    run["expected"] = {FEATURE: dict.fromkeys(names, 1)}
    run["ran"] = [{"feature": FEATURE, "scenario": name, "outcome": "passed"} for name in names]


@given(parsers.re(r"資料庫規格的「(?P<name>.+)」場景(?P<how>執行後對不上|有一句沒接上檢查|被跳過|沒有任何測試接上)"))
def _bad_scene(run, name, how):
    run["expected"] = {FEATURE: {name: 1}}
    outcome = {"執行後對不上": "failed", "有一句沒接上檢查": "failed", "被跳過": "skipped"}.get(how)
    run["ran"] = [{"feature": FEATURE, "scenario": name, "outcome": outcome, "error": "示範"}] if outcome else []


@given(parsers.re(r"資料庫規格出錯，錯誤是「(?P<error>.+)」"))
def _error(run, error):
    run["expected"] = {FEATURE: {"示範": 1}}
    run["ran"] = [{"feature": FEATURE, "scenario": "示範", "outcome": "failed", "error": error}]


@given(parsers.re(r"資料庫規格的「(?P<name>.+)」場景，卡在『(?P<step>.+)』這一句"))
def _stuck(run, name, step):
    run["expected"] = {FEATURE: {name: 1}}
    run["ran"] = [{"feature": FEATURE, "scenario": name, "outcome": "failed", "error": "assert '2' == '1'",
                   "step": step}]


@given(parsers.re(r"在「(?P<where>自己的電腦|GitHub)」檢查，(那裡沒有裝 PostgreSQL|中途停下來，原因是「(?P<why>.+)」)"))
def _stopped(run, monkeypatch, where, why):
    """照檢查程式的做法停下來，看它寫的結果檔。"""
    if where == "GitHub":
        monkeypatch.setenv("CI", "true")

    def stop():
        raise db_checks.Stop(why) if why else db_checks.NoPostgres("這台電腦沒有裝 PostgreSQL")
    monkeypatch.setattr(db_checks, "find_programs", stop)
    monkeypatch.setattr(db_checks.signal, "signal", lambda *_: None)
    _add(run, "tools/db_checks.toml", 'app_role = "app_user"\nshared_tables = ["plans"]\n')
    _add(run, "db/migrations/0001.sql", "SELECT 1;\n")
    assert db_checks.main() == 2
    run["db"] = db_checks.RESULT.read_text(encoding="utf-8")


@given("專案還沒有資料庫規格")
def _no_scenes(run):
    assert run["expected"] == {}


@given(parsers.re(r"資料庫檢查(?P<how>中途出錯，沒有產生結果|產生的結果看不懂)"))
def _broken(run, how):
    run["db"] = "" if how.startswith("中途") else "這不是結果"


@given(parsers.re(r"專案裡有「(?P<path>.+)」，但沒有裝資料庫檢查"))
def _not_installed(run, path):
    _add(run, path)


@given("專案裡沒有用資料庫")
def _no_db(run):
    _add(run, "app/main.py")


@given(parsers.re(r"臨時的資料庫在「(?P<host>.+)」的「(?P<port>.+)」，帳號是「(?P<user>.+)」，名稱是「(?P<name>.+)」"))
def _temporary(run, host, port, user, name):
    run["url"], run["environment"] = f"postgresql://{user}:pw@{host}:{port}/{name}", {}


@given(parsers.re(r"環境裡有正式資料庫的設定「(?P<name>.+)」是「(?P<value>.+)」"))
def _setting(run, name, value):
    run["environment"][name] = value


@given(parsers.re(r"\.env 檔裡有正式資料庫的設定「(?P<name>.+)」是「(?P<value>.+)」"))
def _dotenv(run, name, value):
    (run["repo"] / ".env").write_text(f'# 示範\nexport {name}="{value}"\n', encoding="utf-8")
    run["environment"] = db_checks.dotenv_names()


@given(parsers.re(r"專案的檔案裡有「(?P<path>.+)」"))
def _project_file(run, path):
    _add(run, path)
    run["path"] = path


@when("檢查資料庫、產生中文報表")
def _judge(run, tmp_path, capsys):
    result = db_checks.judge(run["facts"], run["config"], run["expected"], run["ran"])
    run["db"] = json.dumps(result, ensure_ascii=False)
    _report(run, tmp_path, capsys)


@when("產生中文報表")
def _report(run, tmp_path, capsys):
    results = [{"name": "示範功能", "uri": "specs/示範.feature", "elements": [
        {"id": "test_1", "name": "示範", "steps": [
            {"keyword": "當", "name": "做一件事", "result": {"status": "passed"}}]}]}]
    (tmp_path / "report.json").write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
    args = [str(tmp_path / "report.json")]
    if run["db"] is not None:
        if run["db"]:
            (tmp_path / "db.json").write_text(run["db"], encoding="utf-8")
        args += ["--db", str(tmp_path / "db.json")]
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


@then(parsers.re(r"第一個列出來的問題是「(?P<name>.+)」"))
def _first_problem(run, name):
    listed = [line for line in run["text"].splitlines() if line.startswith("- `")]
    assert listed[0].startswith(f"- `{name}`"), run["text"]


@then(parsers.re(r"報表「(?P<name>.+)」這一項標示「(?P<mark>.+)」"))
def _marked(run, name, mark):
    assert f"| {mark} {name} |" in run["text"], run["text"]


@then(parsers.re(r"檢查時「(?P<name>.+)」是「(?P<value>.+)」"))
def _now(run, name, value):
    assert db_checks.replaced(run["environment"], run["url"]).get(name, "（拿掉）") == value


@then(parsers.re(r"檢查用的副本「(?P<wanted>.+)」這個檔案"))
def _copied(run, tmp_path, wanted):
    db_checks.copy_project(tmp_path / "copy")
    assert ("有" if (tmp_path / "copy" / run["path"]).is_file() else "沒有") == wanted


@then("有裝資料庫檢查時，CI 會執行它，並把結果交給報表")
def _ci():
    text = (ROOT / "starter/project/.github/workflows/ci.yml").read_text(encoding="utf-8")
    jobs = dict(re.findall(r"\n  (\w+):\n(    name:.*?)(?=\n  \w+:\n    name:|\Z)", text, re.S))
    installed = "hashFiles('tools/db_checks.py') != ''"
    steps = re.split(r"\n(?=      - )", jobs["database"])
    runs = [s for s in steps if "python tools/db_checks.py" in s]
    saves = [s for s in steps if "upload-artifact" in s and "path: db-results/" in s]
    assert runs and all(f"if: {installed}" in s and "continue-on-error" not in s for s in runs)
    assert saves and all(f"if: always() && {installed}" in s for s in saves)
    assert re.search(r"needs: \[.*\bdatabase\b.*\]", jobs["check"]) and "if: always()" in jobs["check"]
    assert f"${{{{ {installed} && '--db db-results/db.json' || '' }}}}" in jobs["check"]


@then(parsers.re(r"守門員和中文報表把「(?P<path>.+)」當成「(?P<what>.+)」"))
def _gate(path, what):
    guard = _load("guard", ROOT / ".claude/hooks/guard.py")
    kinds = {"自動關卡" if guard.is_protected(path) and not guard.SPEC.search(path) else "一般檔案",
             {"關卡": "自動關卡"}.get(report.kind(path), "一般檔案")}
    assert kinds == {what}
