"""畫面規格的共用設定（由 AI 維護）。只有 tools/web_checks.py 執行時才會收集這個資料夾的測試。"""
import os

import pytest

if not os.environ.get("SITE_URL"):         # 平常跑全部測試時不開瀏覽器
    collect_ignore_glob = ["*"]


@pytest.fixture(scope="session")
def base_url():
    """網站的網址，例如 page.goto("/orders") 會打開這個網站的訂單頁。"""
    return os.environ["SITE_URL"]


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    """只連得到這次打開的網站，其他的路都指到一個不存在的地方。外部服務要用假的代替。

    和 tools/web_checks.py 的 only() 是同樣的設定，要一起改。
    """
    site = os.environ["SITE_URL"].removeprefix("http://")
    return {**browser_type_launch_args, "proxy": {"server": "http://127.0.0.1:9", "bypass": "127.0.0.1"},
            "args": [*browser_type_launch_args.get("args", []), f"--proxy-bypass-list=<-loopback>;{site}"]}


@pytest.fixture(autouse=True)
def _wait_at_most(context):
    context.set_default_timeout(10_000)
