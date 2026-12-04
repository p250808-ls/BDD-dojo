"""第 4 階段：用 Playwright 測這個學習網站本身。

site_url：在背景開一個靜態網站伺服器（隨機埠），測試結束自動關掉。
"""
import functools
import os
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[2] / "site"


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="session")
def site_url():
    handler = functools.partial(_QuietHandler, directory=str(SITE))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    """電腦上已經有 Chromium 時，可以設 PW_CHROMIUM_PATH 指過去，不必再下載。"""
    path = os.environ.get("PW_CHROMIUM_PATH")
    return {**browser_type_launch_args, "executable_path": path} if path else browser_type_launch_args
