"""試跑選配的資料庫檢查：真的開一個臨時的 PostgreSQL，不用假的結果。

用法（在任何資料夾都可以，不會動到這個 repo；電腦要先裝 PostgreSQL，不能用 root 執行）：
    uv run --no-project python starter/optional/database/try_kit.py

做法：在暫存資料夾做一個新專案（起手包＋選配），先確認全部通過；再一次弄壞一個地方，
確認報表真的擋下，而且寫出是哪一種問題；最後試幾種正常的用法，確認不會誤擋。
有一種不對，就以結束碼 1 結束。
"""
import os
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
STARTER = HERE.parents[1] / "project"
OK = "這一關全部通過"
FIRST, NEXT = "db/migrations/0001_客服工單.sql", "db/migrations/0002.sql"
LIST, PREPARE = "tools/db_checks.toml", "tests/db/prepare.py"
SPEC, STEPS = "specs/資料庫.feature", "tests/db/test_規格_資料庫.py"
SCENE = "\n  場景: 多一個\n    假設 「甲公司」有工單「登入失敗」\n    那麼 天氣很好\n"
MINE = "customer_id = nullif(current_setting('app.tenant_id', true), '')::uuid"
SEPARATE = f"ALTER TABLE %s ENABLE ROW LEVEL SECURITY;\nCREATE POLICY mine ON %s USING ({MINE});\n"
VIEW = ("CREATE VIEW open_tickets %sAS SELECT * FROM tickets WHERE owner IS NULL;\n"
        "GRANT SELECT ON open_tickets TO app_user;\n")
# 依日期切成小表的大表
PARTS = ("CREATE TABLE logs (customer_id uuid NOT NULL, day date NOT NULL) PARTITION BY RANGE (day);\n"
         "CREATE TABLE logs_2027 PARTITION OF logs FOR VALUES FROM ('2027-01-01') TO ('2028-01-01');\n"
         + SEPARATE % ("logs", "logs") + "GRANT SELECT, INSERT ON logs TO app_user;\n")
LOGS = "APPEND        db.execute(\"INSERT INTO logs VALUES (%s, '2027-01-02')\", [tenant])\n"
# 各種欄位和限制都有的表，只能新增、不能改
EVENTS = ("CREATE SCHEMA audit;\nGRANT USAGE ON SCHEMA audit TO app_user;\n"
          "CREATE TABLE audit.events (\n    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,\n"
          "    customer_id uuid NOT NULL REFERENCES customers (id), code text NOT NULL, detail jsonb, file bytea,\n"
          "    size integer GENERATED ALWAYS AS (length(code)) STORED, UNIQUE (customer_id, code));\n"
          + SEPARATE % ("audit.events", "audit.events") +
          "ALTER TABLE audit.events FORCE ROW LEVEL SECURITY;\nGRANT INSERT ON audit.events TO app_user;\n"
          "CREATE FUNCTION audit.keep() RETURNS trigger LANGUAGE plpgsql AS "
          "$$ BEGIN RAISE EXCEPTION '不可以改'; END $$;\n"
          "CREATE TRIGGER keep BEFORE UPDATE OR DELETE ON audit.events EXECUTE FUNCTION audit.keep();\n")
EVENT = ("APPEND        db.execute(\"INSERT INTO audit.events (customer_id, code, detail, file) "
         "VALUES (%s, 'a', '{\\\"a\\\": 1}', '\\\\x01')\", [tenant])\n")
# 每個客戶一張小表，另外有沒寫客戶的內建資料
RULES = ("CREATE TABLE rules (customer_id uuid, name text) PARTITION BY LIST (customer_id);\n"
         "CREATE TABLE rules_other PARTITION OF rules DEFAULT;\n"
         "CREATE TABLE rules_a PARTITION OF rules FOR VALUES IN ('aaaaaaaa-0000-4000-8000-000000000001');\n"
         "INSERT INTO rules VALUES (NULL, '內建');\n"
         "ALTER TABLE rules ENABLE ROW LEVEL SECURITY;\n"
         f"CREATE POLICY look ON rules FOR SELECT USING (customer_id IS NULL OR {MINE});\n"
         f"CREATE POLICY edit ON rules USING ({MINE});\n"
         "GRANT SELECT, INSERT, UPDATE, DELETE ON rules TO app_user;\n")
# 同一條規則又管內建的、又管自己的：每個客戶都改得到內建的
LOOSE_RULES = RULES.replace("FOR SELECT USING", "USING")
RULE = "APPEND        db.execute(\"INSERT INTO rules VALUES (%s, '自己的')\", [tenant])\n"
ONLY_SHARED = 'app_role = "app_user"\nshared_tables = ["plans", "customers", "tickets", "comments"]\n'


class Other(socketserver.BaseRequestHandler):
    """假裝是正式的資料庫：檢查時不可以連到這裡，連到就記下來。"""
    visits: list[int] = []

    def handle(self):
        self.visits.append(1)


OTHER = socketserver.TCPServer(("127.0.0.1", 0), Other)


# 只給某幾欄的權限，規則又有洞
COLUMNS = ("CREATE TABLE files (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, customer_id uuid NOT NULL,\n"
           "    name text NOT NULL);\n" + SEPARATE % ("files", "files") +
           "GRANT SELECT, UPDATE (name), INSERT (customer_id, name) ON files TO app_user;\n")
FILE = "APPEND        db.execute(\"INSERT INTO files (customer_id, name) VALUES (%s, 'a')\", [tenant])\n"
# 除了客戶，還要設定是哪個使用者
TWO = ("CREATE TABLE drafts (customer_id uuid NOT NULL, writer text NOT NULL);\n"
       "ALTER TABLE drafts ENABLE ROW LEVEL SECURITY;\n"
       f"CREATE POLICY mine ON drafts USING ({MINE} AND writer = current_setting('app.user_id', true));\n"
       "GRANT SELECT, INSERT, UPDATE, DELETE ON drafts TO app_user;\n")
DRAFT = "APPEND        db.execute(\"INSERT INTO drafts VALUES (%s, %s)\", [tenant, str(tenants.index(tenant))])\n"
# 不能和別的寫法放在同一次執行的
ALONE = ("CREATE EXTENSION pg_trgm;\nCREATE TYPE level AS ENUM ('低');\nALTER TABLE tickets ADD COLUMN urgent level;\n"
         "ALTER TYPE level ADD VALUE '高';\nUPDATE tickets SET urgent = '高';\n"
         "CREATE INDEX CONCURRENTLY ON tickets (customer_id);\n")
# 專案的程式自己讀連線設定（.env 裡寫的是正式的資料庫）
APP = ("import os\n\nimport psycopg\n\n\ndef connect():\n    return psycopg.connect(host=os.environ[\"SHOP_DB_HOST\"], "
       "port=os.environ[\"SHOP_DB_PORT\"],\n                           user=os.environ[\"SHOP_DB_USER\"], "
       "password=os.environ[\"SHOP_DB_PASSWORD\"],\n                           dbname=os.environ[\"SHOP_DB_NAME\"])\n")
# 專案的程式以 .env 為準：不管環境裡的設定，都換成 .env 寫的
STUBBORN = ("from pathlib import Path\n" + APP.replace("def connect():\n", "def connect():\n"
            "    file = Path(__file__).parents[1] / \".env\"\n"
            "    for line in file.read_text(encoding=\"utf-8\").splitlines() if file.is_file() else []:\n"
            "        name, _, value = line.partition(\"=\")\n        os.environ[name] = value\n"))
USE_APP = ('"""檢查客戶', 'from app.store import connect\n\nconnect().close()\n"""檢查客戶')
# 沒有客戶欄位的檢視表，跟著工單分客戶
WORDS = ("CREATE VIEW words %sAS SELECT ticket_id, words FROM comments;\nGRANT SELECT ON words TO app_user;\n")
MEMBERS = ("CREATE TABLE members (email text PRIMARY KEY, customer_id uuid NOT NULL REFERENCES customers (id));\n"
           "GRANT SELECT ON members TO app_user;\n")
BILLS = ("CREATE TABLE bills (customer_id uuid NOT NULL, ticket_id bigint REFERENCES tickets (id));\n"
            + SEPARATE % ("bills", "bills") + "GRANT SELECT, INSERT, UPDATE, DELETE ON bills TO app_user;\n")
BILL = "APPEND        db.execute(\"INSERT INTO bills VALUES (%s, NULL)\", [tenant])\n"
COMMENTS = 'comments = "ticket_id -> tickets"\n'


def more(line: str) -> tuple[str, str]:
    """在清單的「每個客戶分開」多寫一張表。"""
    return '[tenant_tables]\n', '[tenant_tables]\n' + line + "\n"


SHARE_COMMENTS = ONLY_SHARED.replace('"customers", "tickets", ', "") + """setting = "app.tenant_id"
tenants = ["aaaaaaaa-0000-4000-8000-000000000001", "bbbbbbbb-0000-4000-8000-000000000002"]
[tenant_tables]
customers = "id"
tickets = "customer_id"
"""
WHOLE = SHARE_COMMENTS.replace(', "comments"]', "]") + COMMENTS
TWO_LIST_ALL = WHOLE + 'drafts = "customer_id"\n[extra_settings]\n"app.user_id" = ["0", "1"]\n'
REASON = (WHOLE.replace('["plans"]', '["plans", "members"]') + '[shared_reasons]\nmembers = "登入時要先用信箱找人"\n')

# 弄壞哪裡：（說明, {檔案: 改法}, 報表一定要寫到的字）。
# 改法是字串時整個檔案換掉（APPEND 開頭是加在後面），是一對時把前面的字換成後面的，None 是刪掉
BREAKS = [
    ("建表檔案寫錯", {NEXT: "CREATE TABEL x ();\n"}, "資料庫檢查沒有跑完"),
    ("新增一張表沒有分類", {NEXT: "CREATE TABLE invoices (id int);\n"}, "`invoices`：沒有分類"),
    ("新增一張檢視表沒有分類", {NEXT: VIEW % ""}, "`open_tickets`：沒有分類"),
    ("關掉隔離", {NEXT: "ALTER TABLE tickets DISABLE ROW LEVEL SECURITY;\n"},
     "跟著它分客戶的 `comments` 也會一起受影響"),
    ("每個人都看得到",
     {NEXT: "CREATE POLICY a ON tickets FOR SELECT USING (true);\n"}, "`tickets`：看得到別的客戶的資料"),
    ("每個人都改得到",
     {NEXT: "CREATE POLICY a ON tickets FOR UPDATE USING (true);\n"}, "`tickets`：改得到別的客戶的資料"),
    ("每個人都刪得掉",
     {NEXT: "CREATE POLICY a ON tickets FOR DELETE USING (true);\n"}, "`tickets`：刪得掉別的客戶的資料"),
    ("可以冒名新增",
     {NEXT: "CREATE POLICY a ON tickets FOR INSERT WITH CHECK (true);\n"}, "`tickets`：可以用別的客戶的名義新增"),
    ("可以把資料改給別的客戶",
     {NEXT: f"CREATE POLICY a ON tickets FOR UPDATE USING ({MINE}) WITH CHECK (true);\n"},
     "`tickets`：可以把自己的資料改成別的客戶的"),
    ("沒有設定客戶時看得到全部",
     {NEXT: "CREATE POLICY a ON tickets FOR SELECT "
            "USING (coalesce(current_setting('app.tenant_id', true), '') = '');\n"},
     "`tickets`：沒有說是哪個客戶時，還看得到"),
    ("程式的帳號是資料表的主人", {NEXT: "ALTER TABLE tickets OWNER TO app_user;\n"}, "程式用的帳號是資料表的主人"),
    ("程式的帳號可以跳過隔離", {NEXT: "ALTER ROLE app_user BYPASSRLS;\n"}, "程式用的帳號可以跳過客戶隔離"),
    ("程式的帳號是管理員", {NEXT: "ALTER ROLE app_user SUPERUSER;\n"}, "程式用的帳號是資料庫的管理員"),
    ("程式的帳號可以換成權限大的帳號",
     {NEXT: "CREATE ROLE boss BYPASSRLS;\nGRANT boss TO app_user;\n"}, "可以跳過客戶隔離"),
    ("程式的帳號可以清空整張表", {NEXT: "GRANT TRUNCATE ON tickets TO app_user;\n"}, "一次清空整張表"),
    ("留言（跟著工單分客戶）沒有隔離", {NEXT: "ALTER TABLE comments DISABLE ROW LEVEL SECURITY;\n"},
     "`comments`：沒有打開客戶隔離"),
    ("每個人都看得到留言",
     {NEXT: "CREATE POLICY a ON comments FOR SELECT USING (true);\n"}, "`comments`：看得到別的客戶的資料"),
    ("每個人都改得到留言",
     {NEXT: "CREATE POLICY a ON comments FOR UPDATE USING (true);\n"}, "`comments`：改得到別的客戶的資料"),
    ("每個人都刪得掉留言",
     {NEXT: "CREATE POLICY a ON comments FOR DELETE USING (true);\n"}, "`comments`：刪得掉別的客戶的資料"),
    ("可以在別的客戶的工單留言", {NEXT: "CREATE POLICY a ON comments FOR INSERT WITH CHECK (true);\n"},
     "`comments`：可以用別的客戶的名義新增"),
    ("把留言改列成大家共用", {LIST: (COMMENTS, ""), NEXT: "ALTER TABLE comments DISABLE ROW LEVEL SECURITY;\n"},
     "`comments`：沒有分類"),
    ("留言列成大家共用，也關掉隔離", {LIST: SHARE_COMMENTS, NEXT: "ALTER TABLE comments DISABLE ROW LEVEL SECURITY;\n"},
     "卻接到每個客戶分開的 `tickets`"),
    ("有客戶欄位的表列成大家共用", {NEXT: MEMBERS, LIST: ('["plans"]', '["plans", "members"]')},
     "卻有分客戶的欄位 `customer_id`"),
    ("跟著的那張表寫錯", {LIST: ("-> tickets", "-> orders")}, "沒有 `ticket_id -> orders` 這個欄位"),
    ("只給某幾欄的權限，每個人都改得到",
     {NEXT: COLUMNS + "CREATE POLICY a ON files FOR UPDATE USING (true);\n", LIST: more('files = "customer_id"'),
      PREPARE: FILE}, "`files`：改得到別的客戶的資料"),
    ("只給某幾欄的權限，可以冒名新增",
     {NEXT: COLUMNS + "CREATE POLICY a ON files FOR INSERT WITH CHECK (true);\n", LIST: more('files = "customer_id"'),
      PREPARE: FILE}, "`files`：可以用別的客戶的名義新增"),
    ("每個客戶都改得到系統內建的資料", {NEXT: LOOSE_RULES, LIST: more('rules = "customer_id"'), PREPARE: RULE},
     "`rules`：改得到或刪得掉沒有寫是哪個客戶的資料"),
    ("檔名的數字沒有補零", {"db/migrations/9_a.sql": "SELECT 1;\n", "db/migrations/10_b.sql": "SELECT 1;\n"},
     "資料庫檢查沒有跑完"),
    ("步驟想連到外面",
     {STEPS: ("    world[\"seen\"] = ", "    __import__('socket').create_connection(('203.0.113.1', 5432), 3)\n"
                                                   "    world[\"seen\"] = ")}, "不可以連到這台電腦以外的地方"),
    ("檢視表跳過隔離",
     {NEXT: VIEW % "", LIST: more('open_tickets = "customer_id"')}, "`open_tickets`：看得到別的客戶的資料"),
    ("檢視表跟著工單分客戶，卻跳過隔離",
     {NEXT: WORDS % "", LIST: more('words = "ticket_id -> tickets"')}, "`words`：看得到別的客戶的資料"),
    ("檢視表跳過隔離，程式又不能直接看工單",
     {NEXT: WORDS % "" + "REVOKE ALL ON tickets FROM app_user;\n", LIST: more('words = "ticket_id -> tickets"'),
      SPEC: None, STEPS: None}, "`words`：看得到別的客戶的資料"),
    ("大表切成的小表沒有隔離，程式又碰得到",
     {NEXT: PARTS + "GRANT SELECT ON logs_2027 TO app_user;\n", LIST: more('logs = "customer_id"'), PREPARE: LOGS},
     "`logs_2027`：沒有打開客戶隔離"),
    ("照客戶切開的小表，別的客戶看得到",
     {NEXT: RULES + "ALTER TABLE rules_a ENABLE ROW LEVEL SECURITY;\nCREATE POLICY a ON rules_a USING (true);\n"
      "GRANT SELECT ON rules_a TO app_user;\n", LIST: more('rules = "customer_id"'), PREPARE: RULE},
     "`rules_a`：看得到別的客戶的資料"),
    ("只放了一個客戶的假資料",
     {PREPARE: ("for tenant in tenants:", "for tenant in tenants[:1]:")}, "沒有放兩個客戶的假資料"),
    ("設定的名稱寫錯", {LIST: ('setting = "app.tenant_id"', 'setting = "app.tenant"')}, "連自己的資料都看不到"),
    ("打開隔離，卻沒有寫規則", {NEXT: "DROP POLICY only_mine ON tickets;\n"}, "`tickets`：連自己的資料都看不到"),
    ("清單寫了不存在的表", {LIST: ('["plans"]', '["plans", "invoices"]')}, "資料庫裡卻沒有這張表"),
    ("分客戶的欄位寫錯", {LIST: ('tickets = "customer_id"', 'tickets = "company"')}, "沒有 `company` 這個欄位"),
    ("改了合併過的建表檔案", {FIRST: ("('專業', 50)", "('專業', 60)")}, "已經合併過的建表檔案又被改或刪掉"),
    ("兩個人同時接，兩個都成功",
     {STEPS: (" AND owner IS NULL", "")}, "只有一個人成功：沒通過：卡在 `那麼 接到的有「1」人`"),
    ("規格有一句沒接上", {SPEC: "APPEND" + SCENE}, "多一個：沒通過"),
    ("步驟自己跳過", {STEPS: ("    world[\"seen\"] = ", "    pytest.skip()\n    world[\"seen\"] = ")}, "被跳過"),
    ("規格沒有接上任何測試", {STEPS: ('scenarios("../../specs/資料庫.feature")', "")}, "沒有執行"),
    ("沒有準備假資料", {PREPARE: None}, "資料庫檢查沒有跑完"),
    ("清單格式寫錯", {LIST: "app_role = [\n"}, "資料庫檢查沒有跑完"),
]
# 正常使用的情況：不可以誤擋
NORMAL = [
    ("檢視表照使用者的身分讀",
     {NEXT: VIEW % "WITH (security_invoker = true) ", LIST: more('open_tickets = "customer_id"')}, ""),
    ("檢視表跟著工單分客戶，照使用者的身分讀",
     {NEXT: WORDS % "WITH (security_invoker = true) ", LIST: more('words = "ticket_id -> tickets"')}, "沒有問題"),
    ("大表切成小表，程式只碰大表", {NEXT: PARTS, LIST: more('logs = "customer_id"'), PREPARE: LOGS}, "檢查了 6 張表"),
    ("只能新增、不能改的紀錄，放在別的分類（schema）裡",
     {NEXT: EVENTS, LIST: more('"audit.events" = "customer_id"'), PREPARE: EVENT}, "檢查了 5 張表"),
    ("建表檔案自己建立程式用的帳號", {"db/migrations/0000_帳號.sql": "CREATE ROLE app_user LOGIN;\n"}, ""),
    ("沒有分客戶的專案", {LIST: ONLY_SHARED, NEXT: "ALTER TABLE tickets DISABLE ROW LEVEL SECURITY;\n"
                  "ALTER TABLE customers DISABLE ROW LEVEL SECURITY;\n"
                  "ALTER TABLE comments DISABLE ROW LEVEL SECURITY;\n"
                  "GRANT ALL ON ALL TABLES IN SCHEMA public TO app_user;\n",
                  SPEC: None, STEPS: None}, "0 張每個客戶分開"),
    ("照客戶切成小表，又有系統內建、每個客戶都看得到的資料",
     {NEXT: RULES, LIST: more('rules = "customer_id"'), PREPARE: RULE}, "沒有寫是哪個客戶的"),
    ("刪掉不用的欄位", {NEXT: "ALTER TABLE customers DROP COLUMN plan;\n", SPEC: None, STEPS: None,
                 PREPARE: (", plan) VALUES (%s, '假公司', '基本')", ") VALUES (%s, '假公司')")}, "`DROP COLUMN`"),
    ("隔離規則要設定客戶和使用者兩個值", {NEXT: TWO, LIST: TWO_LIST_ALL, PREPARE: DRAFT}, ""),
    ("有不能和別的寫法一起執行的建表檔案", {NEXT: ALONE}, ""),
    ("使用者同意共用的會員表", {NEXT: MEMBERS, LIST: REASON}, "登入時要先用信箱找人"),
    ("程式可以直接看照客戶切開的小表",
     {NEXT: RULES + SEPARATE % ("rules_a", "rules_a") + "GRANT SELECT ON rules_a TO app_user;\n",
      LIST: more('rules = "customer_id"'), PREPARE: RULE}, "大表切成的小表"),
    ("外鍵沒有一起帶客戶",
     {NEXT: BILLS, LIST: more('bills = "customer_id"'), PREPARE: BILL}, "可以接到別的客戶的 `tickets`"),
    ("只給某幾欄的權限", {NEXT: COLUMNS, LIST: more('files = "customer_id"'), PREPARE: FILE}, ""),
    ("假資料用專案自己的程式放，程式自己讀連線設定",
     {"app/store.py": APP, PREPARE: USE_APP}, ""),
    ("程式以 .env 為準，會蓋過環境裡的設定", {"app/store.py": STUBBORN, PREPARE: USE_APP}, ""),
    ("還沒有資料庫規格", {SPEC: None, STEPS: None}, "還沒有資料庫規格"),
]


def shell(folder: Path, *command: str) -> tuple[int, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_STEP_SUMMARY", "VIRTUAL_ENV")}
    done = subprocess.run([shutil.which(command[0]) or command[0], *command[1:]], cwd=folder, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    return done.returncode, done.stdout


def must(folder: Path, *command: str) -> str:
    code, text = shell(folder, *command)
    if code:
        sys.exit(f"❌ 準備時出錯：{' '.join(command)}\n{text}")
    return text


def checks(folder: Path) -> tuple[str, str]:
    """跑資料庫檢查，回傳（報表, 檢查時印出的字）。"""
    must(folder, "git", "add", "-A")
    printed = shell(folder, "uv", "run", "--group", "dev", "--group", "db", "python", "tools/db_checks.py")[1]
    return shell(folder, "uv", "run", "--no-project", "python", "tools/report.py", "report.json",
                 "--junit", "report.xml", "--db", "db-results/db.json")[1], printed


def change(file: Path, how: str | tuple[str, str] | None) -> bytes | None:
    """改一個檔案，回傳原本的內容（原本沒有就是 None）。"""
    before = file.read_bytes() if file.is_file() else None
    text = "" if before is None else before.decode("utf-8")
    if how is None:
        file.unlink()
        return before
    if isinstance(how, tuple):
        after = text.replace(*how)
    else:
        after = text + how.removeprefix("APPEND") if how.startswith("APPEND") else how
    assert after != text, f"沒有真的改到 {file.name}"
    file.write_text(after, encoding="utf-8", newline="\n")
    return before


def attempt(project: Path, changes: dict) -> tuple[str, str]:
    before = {name: change(project / name, how) for name, how in changes.items()}
    result = checks(project)
    for name, content in before.items():
        if content is None:
            (project / name).unlink()
        else:
            (project / name).write_bytes(content)
    return result


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    missed = blocked = 0
    threading.Thread(target=OTHER.serve_forever, daemon=True).start()
    # ignore_cleanup_errors：Windows 上剛用完的檔案有時還被佔用
    with tempfile.TemporaryDirectory(prefix="db-kit-", ignore_cleanup_errors=True) as temp:
        project = Path(temp) / "project"
        shutil.copytree(STARTER, project, ignore=shutil.ignore_patterns(
            ".venv", "node_modules", "mutants", "spec-mutants", ".git", "db-results", "__pycache__"))
        shutil.copytree(HERE / "files", project, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("db-results", "__pycache__"))
        must(project, "git", "init", "-q", "-b", "main")
        # 平常的全部測試不連資料庫，也不可以因為裝了選配就出錯
        must(project, "uv", "run", "--group", "dev", "pytest", "--cov", "--cucumberjson=report.json",
             "--junitxml=report.xml")
        # 起手包自己的寫法和資安檢查，也不可以被選配帶進來的程式擋下
        must(project, "uv", "run", "--group", "dev", "ruff", "check", ".")
        must(project, "uv", "run", "--only-group", "security", "bandit", "-q", "-ll", "-r", "tools", "tests")
        # 示範的建表檔案當成已經合併過，接下來都在新的分支上改
        must(project, "git", "add", "-A")
        # 只在這個暫存資料夾：不用電腦上的名字、簽章和提交前檢查
        must(project, "git", "-c", "user.name=kit", "-c", "user.email=kit@example.com", "-c", "commit.gpgsign=false",
             "-c", "core.hooksPath=", "commit", "-q", "-m", "first")
        must(project, "git", "switch", "-q", "-c", "feat")
        # 環境或 .env 裡有正式資料庫的設定時，也不可以連過去
        port = str(OTHER.server_address[1])
        os.environ |= {"DATABASE_URL": f"postgresql://amy@127.0.0.1:{port}/shop", "PGHOST": "127.0.0.1", "PGPORT": port,
                       "PGSSLMODE": "require"}
        (project / ".env").write_text(f"SHOP_DB_HOST=127.0.0.1\nSHOP_DB_PORT={port}\nSHOP_DB_USER=amy\n"
                                      "SHOP_DB_PASSWORD=real\nSHOP_DB_NAME=shop\n", encoding="utf-8")
        text, printed = checks(project)
        print(f"{'✅' if OK in text else '❌'} 什麼都沒弄壞：應該全部通過", flush=True)
        if OK not in text:
            print(text, printed)
            return 1
        for title, changes, wanted in BREAKS:
            text, printed = attempt(project, changes)
            caught = OK not in text and wanted in text.replace("**", "")
            missed += not caught
            details = "" if caught else f"\n{text}\n{printed}"
            print(f"{'✅ 有擋下' if caught else '❌ 沒擋下'}：{title}{details}", flush=True)
        print(f"弄壞 {len(BREAKS)} 種，擋下 {len(BREAKS) - missed} 種", flush=True)
        for title, changes, wanted in NORMAL:
            text, printed = attempt(project, changes)
            fine = OK in text and wanted in text
            blocked += not fine
            details = "" if fine else f"\n{text}\n{printed}"
            print(f"{'✅ 沒有誤擋' if fine else '❌ 誤擋'}：{title}{details}", flush=True)
        print(f"正常使用 {len(NORMAL)} 種，誤擋 {blocked} 種")
        print(f"{'❌' if Other.visits else '✅'} 環境裡設定的正式資料庫被連到 {len(Other.visits)} 次（應該 0 次）")
    return 1 if missed or blocked or Other.visits else 0


if __name__ == "__main__":
    sys.exit(main())
