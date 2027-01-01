"""用真的 PostgreSQL 檢查資料庫，結果存進 db-results/，再交給中文報表。

用法（電腦上要先裝 PostgreSQL；本機和 CI 是同一個指令）：
    uv run --group dev --group db python tools/db_checks.py

做法：自己在暫存資料夾開一個全新的 PostgreSQL，只有這台電腦連得到，檢查完就刪掉。
不接受外面給的連線網址。環境和 .env 裡的資料庫設定，檢查時會換成臨時的資料庫。
專案的程式在一份副本裡執行，副本沒有 .env，所以「以 .env 為準」的程式也讀不到原本的設定。

1. 照檔名順序執行 db/migrations/ 的 .sql，建立資料表。
2. 照 tools/db_checks.toml，看每張表有沒有分類、客戶之間有沒有隔開。
   兩個客戶的假資料由 tests/db/prepare.py 的 prepare(db, tenants) 放進去。
3. 照 specs/資料庫*.feature 執行 tests/db/ 的步驟。

中途出錯時，結果檔只寫原因，等於沒跑完，會被擋下。電腦上沒有裝 PostgreSQL 時，由 GitHub 檢查。
每次執行會先清空 db-results/，不要把自己的檔案放在裡面。
"""
import glob
import importlib.util
import ipaddress
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

from clean_error import clean, one_line

CONFIG = Path("tools/db_checks.toml")
MIGRATIONS = "db/migrations"
OUT = Path("db-results")
PREFIX = "db-checks-"                # 臨時資料庫的資料夾名稱開頭
CLEAN = "db_checks_clean"            # 表都建好、還沒放假資料的那一份
RESULT = OUT / "db.json"
ROLE_TEXT = {
    "superuser": "是資料庫的管理員，客戶隔離對它沒有作用",
    "bypassrls": "可以跳過客戶隔離（BYPASSRLS）",
    "owner": "是資料表的主人，可以自己關掉客戶隔離",
}
CROSS_TEXT = {
    "read": "看得到別的客戶的資料",
    "update": "改得到別的客戶的資料",
    "delete": "刪得掉別的客戶的資料",
    "insert": "可以用別的客戶的名義新增資料",
    "give": "可以把自己的資料改成別的客戶的",
    "builtin": "改得到或刪得掉沒有寫是哪個客戶的資料（例如系統內建的），其他客戶也會受影響",
}
OPEN = "沒有打開客戶隔離"
UNSURE_TEXT = {"update": "改", "delete": "刪", "insert": "新增"}
DESTROYS = {
    "DROP TABLE": r"\bdrop\s+table\b",
    "DROP SCHEMA": r"\bdrop\s+schema\b",
    "DROP COLUMN": r"\balter\s+table\b[^;]*?\bdrop\s+"
                   r"(column\b|(?!constraint\b|not\b|default\b|identity\b|expression\b)[\w\"])",
    "TRUNCATE": r"(?<!revoke )(?<!grant )\btruncate\s+(?!on\b|,)[\w\"]",
    "DELETE FROM": r"\bdelete\s+from\b",
}
# 看名稱或內容，認出環境裡的資料庫設定
DB_NAME = re.compile(r"^PG[A-Z]+$|DATABASE|POSTGRES|(^|_)(DB|DSN|PG|SQL|SUPABASE|NEON|RDS)(_|$)", re.IGNORECASE)
DB_VALUE = re.compile(r"^postgres(ql)?(\+\w+)?://|\bhost=.*\bdbname=|\bdbname=.*\bhost=", re.IGNORECASE)


# ── 判斷（不用資料庫，specs 直接檢查這一段） ──

def quote(text: str) -> str:
    """用程式碼的樣子顯示：不會變成排版符號，也不會通知到別人（@）。"""
    return "`" + " ".join(text.split()).replace("`", "'") + "`"


def message(text: str) -> str:
    """錯誤原文：先遮住金鑰、拿掉電腦上的資料夾位置，再顯示。"""
    return quote(one_line(text)) if text.strip() else "（沒有說明）"


def table_problems(table: dict) -> list[str]:
    """一張「每個客戶分開」的表，要擋下的事。"""
    if table.get("no_column"):
        return [f"沒有 {quote(table['column'])} 這個欄位，分不出是哪個客戶的。跟著別張表分客戶的，"
                "在 tools/db_checks.toml 寫成「自己的欄位 -> 那張表」，例如 ticket_id -> tickets；不要改列成大家共用"]
    bad = []
    if table.get("rls") is False:
        bad.append(OPEN + "（ROW LEVEL SECURITY），每個客戶都看得到全部的資料")
    elif table.get("empty"):
        bad.append("沒有放兩個客戶的假資料，等於沒檢查到。請在 tests/db/prepare.py 替兩個客戶各放一筆")
    else:
        if table.get("blind"):
            bad.append("連自己的資料都看不到，等於沒檢查到。隔離的規則或 tools/db_checks.toml 的 setting 可能寫錯")
        bad += [CROSS_TEXT[what] for what in CROSS_TEXT if what in table.get("cross", [])]
        if table.get("unset"):
            bad.append("沒有說是哪個客戶時，還看得到客戶的資料")
    if table.get("truncate"):
        bad.append("程式用的帳號可以一次清空整張表（TRUNCATE），隔離擋不住。請收回這個權限")
    return bad


def link(text: str) -> tuple[str, str | None, str | None]:
    """清單的寫法：「customer_id」是自己有客戶欄位；「ticket_id -> tickets」是跟著那張表分客戶（對到它的 id）。"""
    column, arrow, parent = (part.strip() for part in text.partition("->"))
    if not arrow:
        return column, None, None
    name, _, key = parent.partition("(")
    return column, name.strip(), key.strip(" )") or "id"


def followers(name: str, separated: list[str], tenant: dict) -> list[str]:
    """哪些表是跟著這張表分客戶的（包含再跟下去的）。"""
    found = [name]
    for one in found:
        found += [n for n in separated if n not in found and link(tenant.get(n, ""))[1] == one]
    return found[1:]


def judge(facts: dict, config: dict, expected: dict, ran: list[dict]) -> dict:
    """整理成報表要的內容。

    facts：從資料庫看到的事；expected：{規格檔: {場景: 應該跑幾次}}；ran：實際跑過的場景和結果。
    """
    problems, notes = [], []
    tables, tenant, shared = facts["tables"], config.get("tenant_tables", {}), config.get("shared_tables", [])
    listed = {*tenant, *shared}

    def add(where: list, name: str, text: str) -> None:
        where.append({"where": " ".join(name.split()).replace("`", "'"), "text": text})

    for name in sorted(set(tables) - listed):
        if not tables[name].get("part_of"):
            add(problems, name, "沒有分類。請在 tools/db_checks.toml 寫清楚，它是每個客戶分開，還是大家共用")
    for name in sorted(listed - set(tables)):
        add(problems, name, "tools/db_checks.toml 有寫，資料庫裡卻沒有這張表")
    for name in sorted(set(tenant) & set(shared)):
        add(problems, name, "在 tools/db_checks.toml 同時寫成「每個客戶分開」和「大家共用」，只能選一種")
    separated = [n for n in tables if (tables[n].get("part_of") or n) in tenant]
    for name in separated:
        after = "、".join(map(quote, followers(name, separated, tenant)))
        for text in table_problems(tables[name]):
            add(problems, name, text + (f"。跟著它分客戶的 {after} 也會一起受影響，請先修這一張"
                                        if after and text.startswith(OPEN) else ""))
        if tables[name].get("nobody"):
            add(notes, name, "有些資料沒有寫是哪個客戶的，每個客戶都看得到。請確認是故意的（例如系統內建的資料）")
        for what in tables[name].get("unsure", []):
            add(notes, name, f"沒辦法確認能不能{UNSURE_TEXT[what]}別的客戶的資料（試的時候出錯），請 AI 說明")
        if tables[name].get("partly"):
            add(notes, name, "大表切成的小表，裡面沒有兩個客戶的假資料，只檢查了看不看得到，沒有檢查改、刪、新增")
        if tables[name].get("view_writes"):
            add(notes, name, "程式可以從這張檢視表新增或修改資料，這一部分沒有檢查")
        for other in tables[name].get("loose", []):
            add(notes, name, f"可以接到別的客戶的 {quote(other)}（外鍵不看客戶隔離）。建議外鍵一起帶客戶欄位")
    if separated:
        for why in facts.get("role", []):
            add(problems, config["app_role"], f"程式用的帳號{ROLE_TEXT[why]}")
    own = {link(text)[0] for text in tenant.values()} - {"id"}
    reasons = config.get("shared_reasons", {})
    for name in sorted(set(shared) & set(tables)):
        why = [f"有分客戶的欄位 {quote(c)}" for c in tables[name].get("columns", []) if c in own]
        why += [f"接到每個客戶分開的 {quote(other)}" for other in tables[name].get("refs", []) if other in tenant]
        if why and reasons.get(name):
            add(notes, name, f"列成「大家共用」，{'、'.join(why)}。你同意的原因：{reasons[name]}")
        elif why:
            add(problems, name, f"列成「大家共用」，卻{'、'.join(why)}，沒有檢查隔離。"
                "請改列成「每個客戶分開」；真的要共用，問過使用者，再把原因寫進 [shared_reasons]")
    for name in facts.get("functions", []) if separated else []:
        add(notes, name, "這個函式用主人的身分執行（SECURITY DEFINER），會跳過客戶隔離。請確認它自己有檢查是哪個客戶")
    for name in facts.get("changed", []):
        add(problems, name, "已經合併過的建表檔案又被改或刪掉。正式的資料庫不會再執行一次，要改請新增一個檔案")
    for name, what in facts.get("destroys", []):
        add(notes, name, f"會刪掉資料（{quote(what)}）。請確認正式的資料已經不需要，或有備份")
    if not facts.get("compared", True) and not facts.get("first"):
        add(notes, MIGRATIONS, "找不到 main 的版本，沒辦法比對合併過的建表檔案有沒有被改")

    scenes, total = [], 0
    for feature, names in expected.items():
        for name, times in names.items():
            total += times
            mine = [r for r in ran if r["feature"] == feature and r["scenario"] == name]
            for result in mine:
                if result["outcome"] == "skipped":
                    scenes.append({"where": name, "text": "被跳過，沒有真的檢查"})
                elif result["outcome"] != "passed":
                    step = result.get("step", "")
                    scenes.append({"where": name, "text": f"沒通過：{f'卡在 {message(step)}，原因是 ' if step else ''}"
                                                          f"{message(result.get('error', ''))}"})
            if len(mine) < times:
                scenes.append({"where": name, "text": f"沒有執行（應該 {times} 次，實際 {len(mine)} 次）。"
                               "同一份規格裡有兩個場景同名時，也會這樣，請改成不同的名稱"})
    problems.sort(key=lambda p: not p["text"].startswith(OPEN))      # 真正的原因先寫，被連累的在後面
    return {"version": facts.get("version", ""), "first": bool(facts.get("first")),
            "tables": len(tables), "separated": len(separated),
            "problems": problems, "notes": notes,
            "features": len(expected), "scenarios": total, "scenario_problems": scenes}


# ── 臨時的 PostgreSQL ──

class Stop(Exception):
    """沒辦法檢查：訊息直接給使用者看。"""


class NoPostgres(Stop):
    """電腦上沒有裝 PostgreSQL。"""


def find_programs() -> Path:
    """找電腦上的 PostgreSQL 程式，有好幾版時用最新的。"""
    places = ["/usr/lib/postgresql/*/bin", "/opt/homebrew/opt/postgresql@*/bin", "/usr/local/opt/postgresql@*/bin",
              "C:/Program Files/PostgreSQL/*/bin"]
    found = [Path(p) for place in places for p in glob.glob(place) if list(Path(p).glob("initdb*"))]
    if found:
        return max(found, key=lambda p: [int(n) for n in re.findall(r"\d+", p.parent.name)])
    if program := shutil.which("initdb"):
        return Path(program).resolve().parent
    raise NoPostgres("這台電腦沒有裝 PostgreSQL，沒辦法在本機檢查。GitHub 上會自動檢查，以那邊的結果為準")


def about_database(name: str, value: str) -> bool:
    return not name.startswith("DB_CHECKS_") and bool(DB_NAME.search(name) or DB_VALUE.search(value))


def dotenv_names() -> dict:
    """專案的 .env 檔裡寫了哪些資料庫設定。程式自己讀 .env 時，已經有的設定不會被蓋掉，所以要先換好。"""
    found = {}
    for file in Path().glob(".env*"):
        if file.is_file():
            for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
                if m := re.match(r"\s*(?:export\s+)?([A-Za-z_]\w*)\s*=\s*[\"']?(.*?)[\"']?\s*$", line):
                    found[m[1]] = m[2]
    return {name: value for name, value in found.items() if about_database(name, value)}      # 其他設定不用碰


def replaced(settings: dict, url: str) -> dict:
    """資料庫的設定全部換成臨時的這一個，其他設定照舊。認不出用途的，直接拿掉。"""
    to = urlsplit(url)
    safe = {}
    for name, value in settings.items():
        if not about_database(name, value):
            safe[name] = value
        elif re.search(r"(URL|URI|DSN)$", name, re.IGNORECASE) or "://" in value:
            # 保留 postgresql+asyncpg:// 這種開頭，程式才認得
            start = value.split("://")[0] if re.match(r"postgres(ql)?(\+\w+)?://", value) else "postgresql"
            safe[name] = url.replace("postgresql", start, 1)
        elif re.search(r"HOST(ADDR|NAME)?$|SERVER$", name, re.IGNORECASE):
            safe[name] = "127.0.0.1"
        elif re.search(r"PORT$", name, re.IGNORECASE):
            safe[name] = str(to.port)
        elif re.search(r"USER(NAME)?$", name, re.IGNORECASE):
            safe[name] = to.username
        elif re.search(r"PASS(WORD|WD)?$|PWD$", name, re.IGNORECASE):
            safe[name] = to.password
        elif re.search(r"(NAME|DATABASE|DB)$", name, re.IGNORECASE):
            safe[name] = to.path[1:]
    # 就算程式裡寫死了別的主機，PostgreSQL 的連線程式也只會連回這台電腦
    return safe | {"DATABASE_URL": safe.get("DATABASE_URL", url), "PGHOSTADDR": "127.0.0.1"}


def isolate(url: str) -> None:
    settings = replaced({**dotenv_names(), **os.environ}, url)
    os.environ.clear()
    os.environ.update(settings)


def copy_project(to: Path) -> None:
    """把專案複製一份來執行，不帶 .env 和 git 忽略的檔案：程式自己讀 .env 時，才不會換回原本的資料庫。"""
    names = git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if names is None:
        raise Stop("這個資料夾不是 git 專案，沒辦法準備檢查用的副本")
    for name in filter(None, names.split("\0")):
        file = Path(name)
        secret = file.name.startswith(".env") or file.name.endswith(".env")
        if file.is_file() and (not secret or file.name == ".env.example"):
            (to / file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, to / file)


def stay_home(event: str, args: tuple) -> None:
    """不可以連到這台電腦以外的地方。"""
    if event == "socket.connect" and isinstance(args[1], tuple):
        host = args[1][0]
        try:
            home = host == "localhost" or ipaddress.ip_address(host).is_loopback
        except ValueError:
            home = False
        if not home:
            raise ConnectionRefusedError("資料庫檢查時，不可以連到這台電腦以外的地方")


class Server:
    """在暫存資料夾開一個全新的 PostgreSQL，只有這台電腦連得到，用完整個刪掉。"""

    def __init__(self):
        self.programs = find_programs()
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            raise Stop("PostgreSQL 不能用系統管理員（root）執行，請換一般的帳號")
        self.folder = Path(tempfile.mkdtemp(prefix=PREFIX))
        self.password = secrets.token_urlsafe(24)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]

    def run(self, program: str, *args: str) -> None:
        # Windows 上資料庫會一直佔著輸出，所以寫進檔案，不用接的
        with (self.folder / "start.log").open("ab") as log:
            code = subprocess.run([str(self.programs / program), *args], stdin=subprocess.DEVNULL, stdout=log,
                                  stderr=subprocess.STDOUT, timeout=120).returncode
        if code:
            text = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in self.folder.glob("*.log"))
            raise RuntimeError(f"臨時的資料庫打不開：{clean(text)[-1500:]}")

    def start(self) -> None:
        secret = self.folder / "password"
        secret.write_text(self.password, encoding="utf-8")
        data = str(self.folder / "data")
        self.run("initdb", "-D", data, "-U", "postgres", "-A", "scram-sha-256", f"--pwfile={secret}",
                 "-E", "UTF8", "--no-locale", "--no-sync")
        options = f"-p {self.port} -c listen_addresses=127.0.0.1 -c fsync=off"
        if os.name != "nt":
            options += " -c unix_socket_directories=''"
        self.run("pg_ctl", "start", "-w", "-D", data, "-l", str(self.folder / "server.log"), "-o", options)

    def close(self) -> None:
        if (self.folder / "data/postmaster.pid").is_file():
            self.run("pg_ctl", "stop", "-w", "-m", "immediate", "-D", str(self.folder / "data"))
        shutil.rmtree(self.folder, ignore_errors=True)

    def url(self, database: str, user: str = "postgres") -> str:
        return f"postgresql://{user}:{self.password}@127.0.0.1:{self.port}/{database}"


def sweep() -> None:
    """上次執行到一半被強制關掉的話，臨時的資料庫可能還開著：超過 6 小時的，關掉並刪掉。"""
    import psycopg

    for folder in Path(tempfile.gettempdir()).glob(PREFIX + "*"):
        try:
            secret, running = folder / "password", folder / "data/postmaster.pid"
            if not secret.is_file() or time.time() - secret.stat().st_mtime < 6 * 3600:
                continue
            if running.is_file():
                old = object.__new__(Server)
                old.programs, old.folder = find_programs(), folder
                old.password, old.port = secret.read_text(encoding="utf-8"), int(running.read_text().splitlines()[3])
                try:       # 用當時的密碼連得進去，才確定是自己開的；連不進去代表早就關了，只刪資料夾
                    with psycopg.connect(old.url("postgres"), connect_timeout=5):
                        pass
                except psycopg.Error:
                    pass
                else:
                    old.run("pg_ctl", "stop", "-w", "-m", "immediate", "-D", str(folder / "data"))
            shutil.rmtree(folder, ignore_errors=True)
            print(f"收掉上次沒有關好的臨時資料庫：{folder.name}")
        except (OSError, ValueError, IndexError, RuntimeError, subprocess.SubprocessError):
            # 收不掉不影響這次的檢查
            continue


# ── 建表 ──

def without_comments(text: str) -> str:
    return re.sub(r"--[^\n]*|/\*.*?\*/", " ", text, flags=re.DOTALL)


def migration_files() -> list[Path]:
    files = sorted(Path(MIGRATIONS).glob("*.sql"), key=lambda p: p.name)
    if not files:
        raise Stop(f"{MIGRATIONS}/ 裡沒有 .sql 檔，不知道要建立哪些表")
    numbers = [int(m[0]) for f in files if (m := re.match(r"\d+", f.name))]
    if numbers != sorted(numbers):
        raise Stop(f"{MIGRATIONS}/ 的檔名數字要補零（例如 09_、10_），不然執行的順序會錯")
    return files


def build(server: Server, role: str) -> None:
    """照順序建立資料表。程式用的帳號，建表檔案裡沒有建立的話，先替它建一個沒有特別權限的。"""
    import psycopg
    from psycopg import sql

    files = migration_files()
    texts = {f: f.read_text(encoding="utf-8") for f in files}
    with psycopg.connect(server.url("postgres"), autocommit=True) as db:
        db.execute("CREATE DATABASE base")
        made = re.compile(rf'create\s+(role|user)\s+"?{re.escape(role)}"?(?![\w$])', re.IGNORECASE)
        if not any(made.search(without_comments(t)) for t in texts.values()):
            db.execute(sql.SQL("CREATE ROLE {}").format(sql.Identifier(role)))
    for file in files:
        # 用 PostgreSQL 自己的 psql 一句一句執行：有些寫法不能和別的放在一起（例如 CREATE INDEX CONCURRENTLY）
        done = subprocess.run([str(server.programs / "psql"), "-X", "-q", "-v", "ON_ERROR_STOP=1", "-d",
                               server.url("base"), "-f", "-"], input=texts[file].encode("utf-8"),
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=600,
                              env=dict(os.environ, PGCLIENTENCODING="UTF8", LC_ALL="C"))
        if done.returncode:
            said = done.stderr.decode("utf-8", errors="replace")
            line = next((s.split("ERROR:", 1)[1] for s in said.splitlines() if "ERROR:" in s), said)
            raise Stop(f"建表檔案 {file.name} 執行失敗：{one_line(line)}")
    with psycopg.connect(server.url("base"), autocommit=True) as db:
        found = db.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [role]).fetchone()
        if not found:
            raise Stop(f"建表以後找不到程式用的帳號 {role}，請確認 tools/db_checks.toml 的 app_role")
        # 只有這個臨時的資料庫用這組密碼
        db.execute(sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(role),
                                                                    sql.Literal(server.password)))
    with psycopg.connect(server.url("postgres"), autocommit=True) as db:
        db.execute(f"CREATE DATABASE {CLEAN} TEMPLATE base")          # 資料庫規格的每個場景，都從這一份乾淨的開始


def fill(server: Server, tenants: list[str]) -> None:
    """放兩個客戶的假資料。"""
    import psycopg

    file = Path("tests/db/prepare.py")
    if not file.is_file():
        raise Stop("沒有 tests/db/prepare.py，不知道要放什麼假資料")
    spec = importlib.util.spec_from_file_location("prepare", file)
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.getcwd())            # 可以使用 app/ 裡的程式
    sys.addaudithook(stay_home)
    spec.loader.exec_module(module)
    with psycopg.connect(server.url("base")) as db:
        module.prepare(db, tenants)


# ── 看資料庫裡有什麼 ──

RELATIONS = """
SELECT c.oid, n.nspname, c.relname, c.relkind, c.relrowsecurity,
       CASE WHEN c.relispartition THEN pg_partition_root(c.oid)::oid END,
       ARRAY(SELECT a.attname::text FROM pg_attribute a
             WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped)
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f') AND n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
  AND NOT EXISTS (SELECT 1 FROM pg_depend d        -- 擴充套件自己帶的，不是專案的
                  WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.deptype = 'e')
ORDER BY 2, 3
"""
ROLE = """
SELECT bool_or(r.rolsuper), bool_or(r.rolbypassrls),
       bool_or(EXISTS (SELECT 1 FROM pg_class c WHERE c.relowner = r.oid AND c.oid = ANY(%(tables)s)))
FROM pg_roles r WHERE pg_has_role(%(role)s, r.oid, 'MEMBER')
"""
FUNCTIONS = """
SELECT n.nspname, p.proname FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE p.prosecdef AND n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
  AND has_function_privilege(%(role)s, p.oid, 'EXECUTE')
  AND NOT EXISTS (SELECT 1 FROM pg_depend d
                  WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid AND d.deptype = 'e')
ORDER BY 1, 2
"""


KEYS = """
SELECT c.conrelid, c.confrelid,
       ARRAY(SELECT a.attname::text FROM pg_attribute a WHERE a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey)),
       ARRAY(SELECT a.attname::text FROM pg_attribute a WHERE a.attrelid = c.confrelid AND a.attnum = ANY(c.confkey))
FROM pg_constraint c WHERE c.contype = 'f'
"""
COLUMNS = """
SELECT a.attname::text, has_column_privilege(%(role)s, a.attrelid, a.attnum, 'UPDATE') AND a.attidentity <> 'a',
       has_column_privilege(%(role)s, a.attrelid, a.attnum, 'INSERT')
FROM pg_attribute a
WHERE a.attrelid = %(table)s::regclass AND a.attnum > 0 AND NOT a.attisdropped AND a.attgenerated = ''
ORDER BY a.attnum
"""


def called(schema: str, name: str) -> str:
    return name if schema == "public" else f"{schema}.{name}"


def table_id(name: str):
    from psycopg import sql

    schema, _, short = name.rpartition(".")
    return sql.Identifier(schema or "public", short)


class Try:
    """試一件事的結果：看到哪些資料、別人的資料少了什麼或多了什麼、有沒有出錯。"""

    def __init__(self, rows=(), before=None, after=None, error=""):
        before, after = before or {}, after or {}
        self.rows, self.error = list(rows), error
        self.lost = {before[i] for i in before.keys() - after.keys()}
        self.gained = {after[i] for i in after.keys() - before.keys()}


class Tenants:
    """用程式的帳號、分別用兩個客戶的身分，試著碰對方的資料。每次試完都復原。"""

    def __init__(self, server: Server, config: dict):
        self.server, self.role, self.links = server, config["app_role"], config["tenant_tables"]
        self.tenants = [str(t) for t in config["tenants"]]
        # 設定：{名稱: [甲客戶的值, 乙客戶的值]}
        self.settings = {config["setting"]: self.tenants} | config.get("extra_settings", {})

    def owner(self, name: str, alias: str = "t", depth: int = 0):
        """算出一筆資料是哪個客戶的：自己的欄位，或跟著別張表一路找上去。"""
        from psycopg import sql

        column, parent, key = link(self.links[name])
        here = sql.Identifier(alias, column)
        if parent is None:
            return sql.SQL("{}::text").format(here)
        up = f"p{depth}"
        return sql.SQL("(SELECT {} FROM {} {} WHERE {} = {})").format(
            self.owner(parent, up, depth + 1), table_id(parent), sql.Identifier(up), sql.Identifier(up, key), here)

    def attempt(self, tenant: int | None, command, values=(), owners=None, blank=False) -> Try:
        """用程式的帳號做一件事。tenant：第幾個客戶，None 是沒有說；blank：設定過又清掉。"""
        import psycopg
        from psycopg import sql

        with psycopg.connect(self.server.url("base")) as db:
            before = dict(db.execute(owners).fetchall()) if owners else {}
            # 先不管「還有別的資料用到它」：刪不掉要是因為隔離，不是因為剛好被用到
            db.execute("SET LOCAL session_replication_role = replica")
            for name, pair in self.settings.items():
                if tenant is not None or blank:
                    db.execute("SELECT set_config(%s, %s, true)", [name, "" if blank else str(pair[tenant])])
            db.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(self.role)))
            try:
                with db.transaction():
                    done = db.execute(command, values)
                    rows = done.fetchall() if done.description else []
            except psycopg.Error as e:
                return Try(error=e.sqlstate or "?")
            db.execute("RESET ROLE")
            after = dict(db.execute(owners).fetchall()) if owners else {}
            db.rollback()
        return Try(rows, before, after)

    def look(self, name: str, root: str, view: bool) -> dict:
        import psycopg
        from psycopg import sql

        table, owner = table_id(name), self.owner(root)
        # 檢視表的資料沒有固定位置，改用分客戶的那一欄來認
        place = (sql.SQL("{}::text").format(sql.Identifier("t", link(self.links[root])[0])) if view
                 else sql.SQL("t.tableoid::text || t.ctid::text"))
        owners = sql.SQL("SELECT {}, {} FROM {} t").format(place, owner, table)
        with psycopg.connect(self.server.url("base")) as db:
            everyone = dict(db.execute(owners).fetchall())
            sample = sql.SQL("SELECT to_jsonb(t)::text FROM {} t WHERE {} = %s LIMIT 1").format(table, owner)
            rows = [(db.execute(sample, [t]).fetchone() or [None])[0] for t in self.tenants]
            columns = db.execute(COLUMNS, {"role": self.role, "table": table.as_string(db)}).fetchall()
            writes = db.execute("SELECT has_table_privilege(%s, %s::regclass, 'INSERT, UPDATE, DELETE')",
                                [self.role, table.as_string(db)]).fetchone()[0]
        found = {"cross": set(), "unsure": set(), "blind": False, "unset": False, "nobody": False}
        part = None in rows
        if part and name == root:
            return {"empty": True}
        for me in (0, 1):
            self.read(found, me, table, place, everyone, view)
            if not view and not part:
                self.write(found, me, table, root, owners, everyone, rows, columns)
        for blank in (False, True):
            seen = self.visible(None, table, place, everyone, view, blank)
            found["unset"] |= seen is not None and bool(seen - {None})
        if part:             # 照客戶切開的小表，本來就只有一個客戶的資料
            found |= {"blind": False, "partly": True}
        if view and writes:
            found["view_writes"] = True
        return found | {"cross": sorted(found["cross"]), "unsure": sorted(found["unsure"])}

    def visible(self, me, table, place, everyone, view, blank=False) -> set | None:
        """看得到哪些客戶的資料；None 是這個帳號本來就不能看這張表。

        是哪個客戶的，一律照管理員事先算好的 everyone：用程式的帳號算，別的客戶的會算不出來，看起來像沒有寫客戶。
        """
        from psycopg import sql

        done = self.attempt(me, sql.SQL("SELECT {} FROM {} t").format(place, table), blank=blank)
        if done.error == "42501" and view:
            return None
        if done.error == "42501":          # 只能看某幾欄的帳號：改用筆數判斷
            done = self.attempt(me, sql.SQL("SELECT count(*) FROM {} t").format(table), blank=blank)
            if done.error == "42501":
                return None
            count = done.rows[0][0] if done.rows else 0
            mine = self.tenants[me] if me is not None else None
            fine = sum(who in (mine, None) for who in everyone.values())
            return set(everyone.values()) if count > fine else {mine} if count else set()
        return {everyone.get(r[0]) for r in done.rows}

    def read(self, found, me, table, place, everyone, view) -> None:
        seen = self.visible(me, table, place, everyone, view)
        if seen is None:
            return
        found["blind"] |= self.tenants[me] not in seen
        found["nobody"] |= None in seen
        if seen - {None, self.tenants[me]}:
            found["cross"].add("read")

    def note(self, found, me, what: str, done: Try) -> None:
        """改或刪以後，別人的資料有沒有少。"""
        if done.lost - {None, self.tenants[me]}:
            found["cross"].add(what)
        if None in done.lost:
            found["cross"].add("builtin")

    def write(self, found, me, table, root, owners, everyone, rows, columns) -> None:
        from psycopg import sql

        mine, other = rows[me], rows[1 - me]
        alone = sum(who == self.tenants[me] for who in everyone.values()) == 1
        column = link(self.links[root])[0]
        # 改和刪都不寫條件：一寫條件，資料庫會順便用「看」的規則擋，就看不出「改」和「刪」的規則有洞
        change = sql.SQL("UPDATE {} SET {} = (SELECT r.{} FROM jsonb_populate_record(NULL::{}, %s::jsonb) r)")
        can = sorted((c for c, update, _ in columns if update), key=lambda c: c == column)
        errors = []
        for name in can:                   # 有的欄位不能重複，換一欄試；改成功一次就看得出規則有沒有洞
            field = sql.Identifier(name)
            done = self.attempt(me, change.format(table, field, field, table), [mine], owners)
            if done.error.startswith("23") and alone:       # 自己只有一筆，還會「重複」，代表已經動到別人的
                found["cross"].add("update")
            elif done.error:
                errors.append(done.error)
                continue
            self.note(found, me, "update", done)
            break
        else:
            if set(errors) - {"42501"}:
                found["unsure"].add("update")
        done = self.attempt(me, sql.SQL("DELETE FROM {}").format(table), owners=owners)
        self.note(found, me, "delete", done)
        if done.error not in ("", "42501"):
            found["unsure"].add("delete")
        names = [c for c, _, insert in columns if insert]
        if column in names:
            fields = sql.SQL(", ").join(map(sql.Identifier, names))
            add = sql.SQL("INSERT INTO {} ({}) OVERRIDING SYSTEM VALUE SELECT {} FROM jsonb_populate_record(NULL::{}, "
                          "%s::jsonb)").format(table, fields, fields, table)
            done = self.attempt(me, add, [other], owners)
            # 客戶隔離比「資料重複」先檢查：看到重複，就是沒被隔離擋下
            if self.tenants[1 - me] in done.gained or done.error.startswith("23"):
                found["cross"].add("insert")
            elif done.error not in ("", "42501"):
                found["unsure"].add("insert")
        if column in can:
            field = sql.Identifier(column)
            done = self.attempt(me, change.format(table, field, field, table), [other], owners)
            if self.tenants[1 - me] in done.gained or done.error.startswith("23"):
                found["cross"].add("give")


def look_all(server: Server, config: dict) -> dict:
    import psycopg

    tenant, role = config.get("tenant_tables", {}), config["app_role"]
    facts = {"tables": {}, "role": [], "functions": []}
    with psycopg.connect(server.url("base")) as db:
        facts["version"] = db.execute("SHOW server_version").fetchone()[0].split()[0]
        found = db.execute(RELATIONS).fetchall()
        names = {oid: called(schema, name) for oid, schema, name, *_ in found}
        watched = [r for r in found if names.get(r[5] or r[0]) in tenant]
        flags = db.execute(ROLE, {"role": role, "tables": [r[0] for r in watched]}).fetchone()
        facts["role"] = [why for why, yes in zip(("superuser", "bypassrls", "owner"), flags, strict=True) if yes]
        facts["role"] = ["superuser"] if flags[0] else facts["role"]        # 管理員什麼都可以，不用每種都列
        facts["functions"] = [called(*r) for r in db.execute(FUNCTIONS, {"role": role})]
        can = {(r[0], what) for r in watched for what in ("TRUNCATE", "SELECT, INSERT, UPDATE, DELETE, TRUNCATE")
               if db.execute("SELECT has_table_privilege(%s, %s::oid, %s)", [role, r[0], what]).fetchone()[0]}
        keys = [k for k in db.execute(KEYS).fetchall() if k[0] in names and k[1] in names]
    has = {names[r[0]]: r[6] for r in found}
    people = Tenants(server, config) if watched else None
    for oid, _schema, _name, kind, rls, root, columns in found:
        name = names[oid]
        top = names[root] if root else name
        table = facts["tables"][name] = {"columns": columns, "refs": sorted({names[k[1]] for k in keys if k[0] == oid})}
        if root:
            table["part_of"] = top
        # 大表切成的小表：程式的帳號不能直接碰的話，就不用另外檢查
        if top not in tenant or (root and (oid, "SELECT, INSERT, UPDATE, DELETE, TRUNCATE") not in can):
            continue
        table["column"] = link(tenant[top])[0]
        if broken := broken_link(tenant, has, top):
            table["no_column"] = True
            table["column"] = broken
            continue
        table["loose"] = sorted({names[to] for at, to, mine, theirs in keys
                                 if at == oid and names[to] in tenant and table["column"] not in mine
                                 and link(tenant[names[to]])[0] not in theirs})
        if kind in "rp":
            table["rls"], table["truncate"] = rls, (oid, "TRUNCATE") in can
        if kind not in "rp" or rls:
            table.update(people.look(name, top, kind not in "rp"))
    return facts


def broken_link(tenant: dict, has: dict, name: str) -> str | None:
    """清單寫的欄位、跟著的那張表，是不是真的有；有問題就回傳是哪一個。"""
    passed = []
    while True:
        column, parent, key = link(tenant[name])
        if column not in has.get(name, []):
            return column if not passed else f"{name}.{column}"
        if parent is None:
            return None
        passed.append(name)
        if parent not in tenant or key not in has.get(parent, []) or parent in passed:
            return tenant[passed[0]]
        name = parent


# ── 合併過的建表檔案有沒有被改 ──

def git(*args: str) -> str | None:
    done = subprocess.run(["git", "-c", "core.quotepath=false", *args], capture_output=True, encoding="utf-8",
                          errors="replace")
    return done.stdout if done.returncode == 0 else None


def compare(base: str) -> dict:
    """和 main 比：合併過的檔案要保持原樣；這次新增的檔案，列出會刪掉資料的寫法。"""
    start = (git("merge-base", base, "HEAD") or "").strip() if base.strip("0") else ""
    old = (git("ls-tree", "-r", "--name-only", start, "--", MIGRATIONS + "/") or "").splitlines() if start else []
    changed = (git("diff", "--name-only", "--no-renames", start, "--", *old) or "").splitlines() if old else []
    destroys = []
    for file in migration_files():
        if file.as_posix() not in old:
            text = re.sub(r"\s+", " ", without_comments(file.read_text(encoding="utf-8")))
            destroys += [(file.as_posix(), word) for word, pattern in DESTROYS.items()
                         if re.search(pattern, text, re.IGNORECASE)]
    # 第一次推送時 GitHub 給的是一串 0；還沒有任何提交也一樣，本來就沒有舊版
    first = bool(base) and not base.strip("0") or git("rev-parse", "--verify", "HEAD") is None
    return {"changed": changed, "destroys": destroys, "compared": bool(start), "first": first}


# ── 照資料庫規格執行 ──

# 自己記錄每個場景的結果，也擋下連到外面的動作：一般的結果檔（cucumber.json）會把「沒接上的句子」和「被跳過」寫成通過
RECORDER = '''import json, os, sys
from db_checks import stay_home
import pytest
from pytest_bdd.scenario import scenario_wrapper_template_registry as registry

sys.addaudithook(stay_home)
found, steps = [], {}


def pytest_bdd_step_error(request, step):
    steps[request.node.nodeid] = f"{step.keyword} {step.name}"


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    report = (yield).get_result()
    template = registry.get(getattr(item, "obj", None))
    if template is None:
        return
    if report.when == "call" or report.outcome != "passed":
        if report.when != "call" and any(f["id"] == item.nodeid and f["outcome"] != "passed" for f in found):
            return
        found[:] = [f for f in found if f["id"] != item.nodeid]
        error = str(call.excinfo.value).strip().splitlines() if call.excinfo else []
        outcome = "skipped" if hasattr(report, "wasxfail") else report.outcome
        found.append({"id": item.nodeid, "feature": template.feature.filename, "scenario": template.name,
                      "outcome": outcome, "error": error[0][:20000] if error else "",
                      "step": steps.get(item.nodeid, "")})


def pytest_sessionfinish(session):
    with open(os.environ["DB_CHECKS_RECORD"], "w", encoding="utf-8") as out:
        json.dump(found, out)
'''


def expected_scenarios() -> dict:
    """specs/資料庫*.feature 裡每個場景應該跑幾次（場景大綱照例子的列數）。"""
    from gherkin.parser import Parser

    result = {}
    for file in sorted(Path("specs").glob("資料庫*.feature")):
        document = Parser().parse(file.read_text(encoding="utf-8"))
        names: dict[str, int] = {}
        children = (document.get("feature") or {}).get("children", [])
        children = [c for child in children for c in (child["rule"]["children"] if "rule" in child else [child])]
        for scenario in [c["scenario"] for c in children if "scenario" in c]:
            tables = scenario.get("examples", [])
            times = sum(len(t.get("tableBody", [])) for t in tables) if tables else 1
            names[scenario["name"]] = names.get(scenario["name"], 0) + times
        result[file.as_posix()] = names
    return result


def run_scenarios(server: Server, config: dict) -> list[dict]:
    with tempfile.TemporaryDirectory() as temp:
        (Path(temp) / "_db_checks_recorder.py").write_text(RECORDER, encoding="utf-8")
        record = Path(temp) / "record.json"
        env = replaced(dict(os.environ), server.url(CLEAN, config["app_role"]))
        env["PYTHONPATH"] = os.pathsep.join(
            p for p in (temp, str(Path(__file__).resolve().parent), env.get("PYTHONPATH", "")) if p)
        env |= {"DB_CHECKS_RECORD": str(record), "DB_CHECKS_CLEAN": CLEAN, "DB_CHECKS_ADMIN": server.url("{name}"),
                "DB_CHECKS_APP": server.url("{name}", config["app_role"])}
        code = subprocess.run([sys.executable, "-m", "pytest", "tests/db", "-p", "_db_checks_recorder",
                               "-p", "no:cacheprovider"], env=env).returncode
        if code not in (0, 1, 5) or not record.is_file():        # 5：沒有收集到測試，由「沒有執行」列出來
            raise RuntimeError(f"資料庫規格沒有執行成功（pytest 結束碼 {code}）")
        ran = json.loads(record.read_text(encoding="utf-8"))
    root = Path.cwd().resolve()
    for one in ran:
        one["feature"] = Path(os.path.relpath(Path(one["feature"]).resolve(), root)).as_posix()
    # 不屬於資料庫規格的測試沒過，也不可以當成沒事
    if code == 1 and all(r["outcome"] == "passed" for r in ran):
        raise RuntimeError("tests/db/ 裡有測試沒通過，但不是資料庫規格的場景")
    return ran


def read_config() -> dict:
    config = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
    if not config.get("app_role"):
        raise Stop("tools/db_checks.toml 沒有寫 app_role（程式用的帳號）")
    config["tenants"] = tenants = [str(t) for t in config.get("tenants", [])]
    if config.get("tenant_tables"):
        if len(tenants) != 2 or tenants[0] == tenants[1] or not config.get("setting"):
            raise Stop("tools/db_checks.toml 要寫 setting，和兩個不一樣的客戶代號 tenants")
        if any(not isinstance(pair, list) or len(pair) != 2 for pair in config.get("extra_settings", {}).values()):
            raise Stop("tools/db_checks.toml 的 [extra_settings]，每一個要寫兩個值，分別給兩個客戶")
    return config


def packages() -> int:
    """印出要另外安裝的 PostgreSQL 功能的套件名稱，給 CI 安裝（例如 postgresql-16-pgvector）。"""
    version = re.findall(r"\d+", find_programs().parent.name)[0]
    for name in tomllib.loads(CONFIG.read_text(encoding="utf-8")).get("extensions", []):
        if not re.fullmatch(r"[a-z0-9][a-z0-9.+-]*", name):
            raise Stop(f"tools/db_checks.toml 的 extensions 看不懂：{name}")
        print(f"postgresql-{version}-{name}")
    return 0


def stop(*_) -> None:
    """被要求停下來時，也要先關掉臨時的資料庫；收拾到一半不可以再被打斷。"""
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    sys.exit(2)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):     # Windows 導出輸出時預設不是 UTF-8
        sys.stdout.reconfigure(encoding="utf-8")
    signal.signal(signal.SIGTERM, stop)
    shutil.rmtree(OUT, ignore_errors=True)
    RESULT.unlink(missing_ok=True)             # 資料夾刪不掉時，至少不可以留下舊的結果
    OUT.mkdir(exist_ok=True)
    try:
        config = read_config()
        expected = expected_scenarios()
        facts = compare(os.environ.get("DB_CHECKS_BASE") or "main")
        server, home = Server(), Path.cwd()
        isolate(server.url("base", config["app_role"]))
        sweep()
        try:
            copy_project(server.folder / "project")
            os.chdir(server.folder / "project")
            server.start()
            build(server, config["app_role"])
            if config.get("tenant_tables"):
                fill(server, config["tenants"])
            facts |= look_all(server, config)
            ran = run_scenarios(server, config) if expected else []
        finally:
            os.chdir(home)             # 還待在副本裡的話，Windows 刪不掉它
            server.close()
        result = judge(facts, config, expected, ran)
    except Exception as e:  # noqa: BLE001 — 任何原因沒跑完，結果檔只寫原因，由報表擋下
        why = str(e) if isinstance(e, Stop) else f"{type(e).__name__}：{e}"
        print(f"❌ 資料庫檢查沒有跑完：{clean(why)}")
        stopped = {"stopped": one_line(why), "no_postgres": isinstance(e, NoPostgres)}
        RESULT.write_text(json.dumps(stopped, ensure_ascii=False), encoding="utf-8", newline="\n")
        return 2
    RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    bad = result["problems"] + result["scenario_problems"]
    for one in bad:
        print(f"❌ {one['where']}：{one['text']}")
    print(f"PostgreSQL {result['version']}：檢查了 {result['tables']} 張表、{result['scenarios']} 個資料庫場景，"
          f"有 {len(bad)} 個問題。")
    return 1 if bad or not result["tables"] else 0


if __name__ == "__main__":
    sys.exit(packages() if sys.argv[1:] == ["packages"] else main())
