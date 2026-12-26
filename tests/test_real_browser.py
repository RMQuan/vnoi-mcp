"""Đăng nhập bằng trình duyệt thật (chạy ẩn) vào một VNOI giả ngay trong máy, không ra mạng.
Chạy: VNOI_TEST_REAL_BROWSER=1 uv run pytest tests/test_real_browser.py"""
import os
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import pytest
import requests

from vnoi_mcp import login as vnoi_login
from vnoi_mcp import session as vnoi_session
from vnoi_mcp.login_page import LocalServer

pytestmark = pytest.mark.skipif(not os.environ.get("VNOI_TEST_REAL_BROWSER"), reason="cần VNOI_TEST_REAL_BROWSER=1")
real_sleep, real_send = time.sleep, requests.Session.send
real_browser = os.environ.get("VNOI_BROWSER")


class FakeVnoi(BaseHTTPRequestHandler):
    """Vào trang đăng nhập thì được cookie ẩn danh, 2 giây sau trang tự "đăng nhập" và đổi cookie"""

    def do_GET(self):
        if self.path.startswith("/accounts/login"):
            self.reply(200, "<script>setTimeout(() => location = '/signed-in', 2000)</script>", cookie="anonymous")
        elif self.path == "/signed-in":
            self.reply(302, location="/user", cookie="signedin")
        elif self.path == "/user" and "sessionid=signedin" in self.headers.get("Cookie", ""):
            self.reply(200, '<a href="/submissions/user/tester/">View submissions</a>')
        elif self.path == "/user":
            self.reply(302, location="/accounts/login/?next=/user")
        else:
            self.reply(404)

    def reply(self, status, body="", location=None, cookie=None):
        self.send_response(status)
        if location:
            self.send_header("Location", location)
        if cookie:
            self.send_header("Set-Cookie", f"sessionid={cookie}; HttpOnly; Path=/; Max-Age=3600")
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *args):
        pass


def test_real_browser(monkeypatch):
    server = LocalServer(("127.0.0.1", 0), FakeVnoi)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(time, "sleep", real_sleep)
    monkeypatch.setattr("requests.sessions.Session.send", real_send)
    monkeypatch.setattr(vnoi_session, "BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setattr(vnoi_session, "DOMAIN", "127.0.0.1")
    monkeypatch.setattr(vnoi_login, "_job", None)
    monkeypatch.setattr(vnoi_login, "has_screen", lambda: True)         # chạy ẩn nên không cần màn hình thật
    if real_browser:
        monkeypatch.setenv("VNOI_BROWSER", real_browser)
    default, other = vnoi_login.find_browsers()
    print(f"default: {default}\nother: {other}")         # không dấu: Windows trên CI in bằng cp1252
    monkeypatch.setattr(vnoi_login, "find_browsers", lambda: (default or other, None))
    browser = vnoi_login._Browser
    monkeypatch.setattr(vnoi_login, "_Browser", lambda command, url: browser([*command, "--headless=new"], url))
    before = set(Path(tempfile.gettempdir()).glob("vnoi-login-*"))
    try:
        assert vnoi_login.login(wait=90, switch_account=True) == "Đã đăng nhập VNOI với tài khoản tester"
        assert vnoi_session.session_cookie() == "signedin"
        assert set(Path(tempfile.gettempdir()).glob("vnoi-login-*")) == before
    finally:
        server.shutdown()
