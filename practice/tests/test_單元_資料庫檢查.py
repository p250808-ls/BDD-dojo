"""選配的資料庫檢查：規格沒寫到的細節（單元測試，由 AI 維護）。不開資料庫。"""
import importlib.util
import json
import subprocess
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
# db_checks.py 會載入 clean_error.py：和報表放在同一個資料夾，所以先載入報表
db_checks = _load("db_checks", ROOT / "starter/optional/database/files/tools/db_checks.py")


CONFIG = {"app_role": "app_user", "tenant_tables": {"tickets": "customer_id"}, "shared_tables": []}
GOOD = {"columns": ["id", "customer_id"], "column": "customer_id", "rls": True}


def _judge(tables, **more):
    return db_checks.judge({"version": "16.0", "tables": tables, **more}, CONFIG, {}, [])


def test_沒打開隔離的表_只說最重要的那一件():
    assert len(db_checks.table_problems({**GOOD, "rls": False, "cross": ["read"], "unset": True})) == 1


def test_一張表有好幾個問題_每一個都列出來():
    assert len(db_checks.table_problems({**GOOD, "cross": ["read", "insert"], "unset": True, "truncate": True})) == 4


def test_大表切成的小表_跟著大表分類_不用另外寫進清單():
    part = {**GOOD, "part_of": "tickets"}
    assert _judge({"tickets": GOOD, "tickets_2027": part})["problems"] == []
    found = _judge({"tickets": GOOD, "tickets_2027": {**part, "cross": ["read"]}})["problems"]
    assert [p["where"] for p in found] == ["tickets_2027"]


def test_沒有分客戶的專案_不提醒會跳過隔離的函式():
    found = db_checks.judge({"tables": {"plans": {"columns": []}}, "functions": ["f"], "role": ["owner"]},
                            {"app_role": "app_user", "shared_tables": ["plans"]}, {}, [])
    assert found["problems"] == [] and found["notes"] == []


def test_錯誤原文不會變成排版符號_也不會多出一行():
    assert db_checks.quote("@someone `x`\n✅ 全部通過") == "`@someone 'x' ✅ 全部通過`"
    assert db_checks.message(" ") == "（沒有說明）"


def test_場景大綱少跑一列_算沒有執行():
    feature = "specs/資料庫.feature"
    ran = [{"feature": feature, "scenario": "甲", "outcome": "passed"}]
    found = db_checks.judge({"tables": {"tickets": GOOD}}, CONFIG, {feature: {"甲": 2}}, ran)
    assert found["scenario_problems"][0]["text"].startswith("沒有執行（應該 2 次，實際 1 次）")


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def test_數出資料庫規格每個場景要跑幾次(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "specs/資料庫_工單.feature", """# language: zh-TW
功能: 示範
  場景: 一次
    那麼 乙
  場景大綱: 兩次
    那麼 <字>
    例子:
      | 字 |
      | 一 |
      | 二 |
""")
    _write(tmp_path / "specs/成績.feature", "# language: zh-TW\n功能: 別的\n")
    assert db_checks.expected_scenarios() == {"specs/資料庫_工單.feature": {"一次": 1, "兩次": 2}}


@pytest.fixture
def project(tmp_path, monkeypatch):
    """已經合併過 0001 和 0002 的專案，現在在新的分支上。"""
    monkeypatch.chdir(tmp_path)

    def git(*args):
        subprocess.run(["git", "-c", "core.hooksPath=", "-c", "user.name=示範", "-c", "user.email=a@example.com",
                        *args], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q", "-b", "main")
    for name in ("0001_工單", "0002_方案"):
        _write(tmp_path / f"db/migrations/{name}.sql", "CREATE TABLE a ();\n")
    git("add", "-A")
    git("commit", "-q", "-m", "合併過的")
    git("switch", "-q", "-c", "feat")
    return tmp_path / "db/migrations", git


def test_只新增建表檔案_沒有問題(project):
    folder, _ = project
    _write(folder / "0003.sql", "ALTER TABLE a ADD COLUMN b text;\n")
    assert db_checks.compare("main") == {"changed": [], "destroys": [], "compared": True, "first": False}


def test_合併過的建表檔案被改或刪掉_都看得出來(project):
    folder, git = project
    _write(folder / "0001_工單.sql", "CREATE TABLE b ();\n")
    (folder / "0002_方案.sql").unlink()
    git("add", "-A")
    git("commit", "-q", "-m", "改了")
    assert db_checks.compare("main")["changed"] == ["db/migrations/0001_工單.sql", "db/migrations/0002_方案.sql"]


def test_main_後來多了建表檔案_不會說成這個分支刪掉的(project):
    folder, git = project
    git("switch", "-q", "main")
    _write(folder / "0003_別人的.sql", "CREATE TABLE c ();\n")
    git("add", "-A")
    git("commit", "-q", "-m", "別人的")
    git("switch", "-q", "feat")
    assert db_checks.compare("main")["changed"] == []


def test_只看這次新增的檔案會不會刪掉資料_註解不算(project):
    folder, _ = project
    _write(folder / "0003.sql", "-- drop table a;\n/* truncate */\nALTER TABLE a\n  DROP  COLUMN b;\ndelete from a;\n")
    assert db_checks.compare("main")["destroys"] == [
        ("db/migrations/0003.sql", "DROP COLUMN"), ("db/migrations/0003.sql", "DELETE FROM")]


@pytest.mark.parametrize("base, first", [("", False), ("0" * 40, True), ("沒有這個分支", False)])
def test_找不到可以比對的版本_照實說(project, base, first):
    found = db_checks.compare(base)
    assert (found["compared"], found["first"]) == (False, first)


def test_還沒有任何提交_也算第一次(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q"], check=True)
    _write(tmp_path / "db/migrations/0001.sql", "SELECT 1;\n")
    assert db_checks.compare("main")["first"] is True


def test_跟著別張表分客戶的_再跟下去的也算():
    links = {"a": "customer_id", "b": "a_id -> a", "c": "b_id -> b", "d": "customer_id"}
    assert db_checks.followers("a", list(links), links) == ["b", "c"]


def test_沒有建表檔案_停下來(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(db_checks.Stop, match="沒有 .sql 檔"):
        db_checks.migration_files()


@pytest.mark.parametrize("text, wanted", [
    ("", "app_role"),
    ('app_role = "a"\n[tenant_tables]\nt = "id"\n', "兩個不一樣的客戶"),
    ('app_role = "a"\nsetting = "s"\ntenants = ["1", "1"]\n[tenant_tables]\nt = "id"\n', "兩個不一樣的客戶"),
    ('app_role = "a"\ntenants = ["1", "2"]\n[tenant_tables]\nt = "id"\n', "setting")])
def test_清單沒寫完整_停下來說缺什麼(tmp_path, monkeypatch, text, wanted):
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "tools/db_checks.toml", text)
    with pytest.raises(db_checks.Stop, match=wanted):
        db_checks.read_config()


@pytest.mark.parametrize("name, value, wanted", [
    ("DATABASE_URL", "postgresql+asyncpg://amy:x@real/shop", "postgresql+asyncpg://app:pw@127.0.0.1:5999/temp"),
    ("POSTGRES_PRISMA_URL", "postgres://real/shop", "postgres://app:pw@127.0.0.1:5999/temp"),
    ("SUPABASE_KEY", "abc", None), ("DB_CHECKS_BASE", "main", "main"), ("DEBUG", "1", "1"), ("PATH", "/bin", "/bin")])
def test_換掉資料庫設定_開頭照舊_別的設定不動(name, value, wanted):
    assert db_checks.replaced({name: value}, "postgresql://app:pw@127.0.0.1:5999/temp").get(name) == wanted


def test_從_env_檔只拿資料庫的設定_別的金鑰不碰(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / ".env.local", "LINE_TOKEN=abc\nSHOP=postgres://real/shop\n# DB_HOST=x\nDB_PORT = 5432\n")
    assert db_checks.dotenv_names() == {"SHOP": "postgres://real/shop", "DB_PORT": "5432"}


def test_檢查用的副本_有還沒提交的檔案_沒有git忽略和已經刪掉的(project, tmp_path, tmp_path_factory):
    folder, _ = project
    _write(tmp_path / ".gitignore", "設定.toml\n")
    _write(tmp_path / "設定.toml", "host = 'real'\n")
    _write(tmp_path / "app/新的.py", "x = 1\n")
    (folder / "0002_方案.sql").unlink()
    copy = tmp_path_factory.mktemp("copy")
    db_checks.copy_project(copy)
    found = {p.relative_to(copy).as_posix() for p in copy.rglob("*.*")}
    assert found == {".gitignore", "app/新的.py", "db/migrations/0001_工單.sql"}


def test_不是git專案_停下來說明(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(db_checks.Stop, match="不是 git 專案"):
        db_checks.copy_project(tmp_path / "copy")


def test_沒有設定時_也會告訴程式臨時的資料庫在哪裡():
    safe = db_checks.replaced({}, "postgresql://app:pw@127.0.0.1:5999/temp")
    assert safe == {"DATABASE_URL": "postgresql://app:pw@127.0.0.1:5999/temp", "PGHOSTADDR": "127.0.0.1"}


@pytest.mark.parametrize("address, home", [
    (("127.0.0.1", 1), True), (("::1", 1, 0, 0), True), (("localhost", 1), True), ("/tmp/a.sock", True),
    (("203.0.113.1", 5432), False), (("real.example.com", 5432), False)])
def test_只能連到這台電腦(address, home):
    if home:
        db_checks.stay_home("socket.connect", (None, address))
    else:
        with pytest.raises(ConnectionRefusedError):
            db_checks.stay_home("socket.connect", (None, address))


@pytest.mark.parametrize("text, wanted", [
    ("customer_id", ("customer_id", None, None)), ("ticket_id -> tickets", ("ticket_id", "tickets", "id")),
    ("code->shop.orders(number)", ("code", "shop.orders", "number"))])
def test_看得懂跟著別張表分客戶的寫法(text, wanted):
    assert db_checks.link(text) == wanted


HAS = {"a": ["id", "customer_id"], "b": ["id", "a_id"], "c": ["id", "b_id"]}


@pytest.mark.parametrize("links, wanted", [
    ({"a": "customer_id", "b": "a_id -> a", "c": "b_id -> b"}, None),
    ({"a": "customer_id", "c": "b_id -> b"}, "b_id -> b"),                     # 中間那張沒有列成分開
    ({"b": "a_id -> c", "c": "b_id -> b"}, "b_id -> b"),                        # 繞一圈，找不到客戶
    ({"a": "company", "c": "b_id -> a"}, "a.company"),
    ({"a": "customer_id", "c": "b_id -> a(code)"}, "b_id -> a(code)")])
def test_一路找上去_找不到客戶就說是哪裡寫錯(links, wanted):
    assert db_checks.broken_link(links, HAS, "c") == wanted


def test_小表只有部分資料_列出來不擋():
    found = _judge({"tickets": GOOD, "tickets_a": {**GOOD, "part_of": "tickets", "partly": True}})
    assert found["problems"] == [] and found["notes"][0]["where"] == "tickets_a"


def test_每一張表的提醒都列出來():
    found = _judge({"tickets": {**GOOD, "unsure": ["update"]},
                    "tickets_a": {**GOOD, "part_of": "tickets", "loose": ["a"]},
                    "tickets_b": {**GOOD, "part_of": "tickets"}})
    assert [n["where"] for n in found["notes"]] == ["tickets", "tickets_a"]


def test_表的名稱不會變成排版符號_也不會多出一行():
    assert _judge({"tickets": GOOD, "a`\nb": {"columns": []}})["problems"][0]["where"] == "a' b"


@pytest.mark.parametrize("names, fine", [
    (("0001.sql", "0002.sql"), True), (("09_a.sql", "10_b.sql"), True), (("9_a.sql", "10_b.sql"), False),
    (("schema.sql",), True)])
def test_檔名的數字沒補零_順序會錯_停下來(tmp_path, monkeypatch, names, fine):
    monkeypatch.chdir(tmp_path)
    for name in names:
        _write(tmp_path / "db/migrations" / name, "SELECT 1;\n")
    if fine:
        assert len(db_checks.migration_files()) == len(names)
    else:
        with pytest.raises(db_checks.Stop, match="補零"):
            db_checks.migration_files()


@pytest.mark.parametrize("text, wanted", [
    ("REVOKE TRUNCATE ON a FROM b;", []), ("GRANT SELECT, TRUNCATE ON a TO b;", []), ("TRUNCATE a;", ["TRUNCATE"]),
    ("ALTER TABLE a DROP b;", ["DROP COLUMN"]), ("ALTER TABLE a DROP CONSTRAINT b;", []),
    ("ALTER TABLE a ALTER b DROP NOT NULL;", []), ("DROP POLICY p ON a;", []), ("drop table a;", ["DROP TABLE"])])
def test_哪些寫法會刪掉資料(project, text, wanted):
    folder, _ = project
    _write(folder / "0003.sql", text)
    assert [what for _, what in db_checks.compare("main")["destroys"]] == wanted


def test_客戶代號寫成數字也可以_另外的設定要兩個值(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    text = 'app_role = "a"\nsetting = "s"\ntenants = [1, 2]\n[tenant_tables]\nt = "id"\n'
    _write(tmp_path / "tools/db_checks.toml", text)
    assert db_checks.read_config()["tenants"] == ["1", "2"]
    _write(tmp_path / "tools/db_checks.toml", text + '[extra_settings]\n"app.user_id" = ["1"]\n')
    with pytest.raises(db_checks.Stop, match="兩個值"):
        db_checks.read_config()


@pytest.mark.parametrize("name, fine", [("pgvector", True), ("postgis-3", True), ("a; rm -rf x", False), ("-y", False)])
def test_要另外安裝的功能_只接受套件名稱(tmp_path, monkeypatch, capsys, name, fine):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(db_checks, "find_programs", lambda: Path("/usr/lib/postgresql/16/bin"))
    _write(tmp_path / "tools/db_checks.toml", f'extensions = ["{name}"]\n')
    if fine:
        assert db_checks.packages() == 0 and capsys.readouterr().out == f"postgresql-16-{name}\n"
    else:
        with pytest.raises(db_checks.Stop):
            db_checks.packages()


@pytest.mark.parametrize("data", ["null", "[]", "{}", '{"version": "16", "tables": "三"}',
                                  '{"version": "16", "tables": 1, "separated": 0, "features": 0, "scenarios": 0, '
                                  '"problems": [3]}'])
def test_結果看不懂_算沒跑完(tmp_path, data):
    (tmp_path / "d.json").write_text(data, encoding="utf-8")
    rows, _, status = report.db_checks(str(tmp_path / "d.json"))
    assert status == "failed" and "沒有跑完" in rows[0]


def test_資料庫規格是空的_不可以算通過(tmp_path):
    found = db_checks.judge({"tables": {"tickets": GOOD}}, CONFIG, {"specs/資料庫.feature": {}}, [])
    (tmp_path / "d.json").write_text(json.dumps(found), encoding="utf-8")
    assert report.db_checks(str(tmp_path / "d.json"))[2] == "failed"
