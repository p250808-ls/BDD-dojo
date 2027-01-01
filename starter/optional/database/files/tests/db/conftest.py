"""資料庫規格的共用設定（由 AI 維護）。只有 tools/db_checks.py 執行時才會收集這個資料夾的測試。

環境和 .env 裡的資料庫設定，執行時都換成臨時的資料庫。這裡只會連到 tools/db_checks.py 這次開的那一個。
不可以連正式或共用的資料庫，也不可以放真的客戶資料。
"""
import os
import uuid

import pytest

if not os.environ.get("DB_CHECKS_ADMIN"):         # 平常跑全部測試時不連資料庫
    collect_ignore_glob = ["*"]


class Database:
    """一個場景用一個全新的資料庫：表都建好了，裡面只有建表檔案放的資料。"""

    def __init__(self, name):
        self.name, self.open = name, []

    def _connect(self, url):
        import psycopg

        self.open.append(psycopg.connect(url.replace("{name}", self.name), autocommit=True))
        return self.open[-1]

    def admin(self):
        """準備資料用：看得到全部。"""
        return self._connect(os.environ["DB_CHECKS_ADMIN"])

    @property
    def url(self):
        """和程式一樣的帳號，交給專案的程式自己連線。"""
        return os.environ["DB_CHECKS_APP"].replace("{name}", self.name)

    def app(self):
        """和程式一樣的帳號，還沒說是哪個客戶：由程式自己設定，才檢查得到程式忘了設定。要模擬很多人同時用，就多開幾條。"""
        return self._connect(self.url)


@pytest.fixture
def db(monkeypatch):
    import psycopg
    from psycopg import sql

    found = Database(f"scene_{uuid.uuid4().hex}")
    name = sql.Identifier(found.name)
    with psycopg.connect(os.environ["DB_CHECKS_ADMIN"].replace("{name}", "postgres"), autocommit=True) as server:
        server.execute(sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
            name, sql.Identifier(os.environ["DB_CHECKS_CLEAN"])))
        # 程式自己讀環境裡的設定時，讀到的是這個場景的資料庫
        for setting, value in list(os.environ.items()):
            if setting != "DB_CHECKS_CLEAN" and os.environ["DB_CHECKS_CLEAN"] in value:
                monkeypatch.setenv(setting, value.replace(os.environ["DB_CHECKS_CLEAN"], found.name))
        yield found
        for connection in found.open:
            connection.close()
        server.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(name))
