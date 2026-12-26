"""Trang đăng nhập chạy trên chính máy người dùng (127.0.0.1), mở được bằng mọi trình duyệt.

Dùng khi trình duyệt mặc định không cho tool mở cửa sổ riêng (Firefox, Safari, Arc, Dia...): người dùng dán cookie
vào trang này thay vì vào chat. Địa chỉ có một mã ngẫu nhiên, nên web khác hay chương trình khác không gửi bậy vào được."""
import secrets
import sys
import threading
from collections.abc import Callable
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer
from urllib.parse import parse_qs

import requests

from vnoi_mcp import session as vnoi_session
from vnoi_mcp.session import VnoiError

MAX_BODY = 4096                               # dài hơn thì chắc chắn không phải sessionid
MAX_READ = 1 << 20
HEADERS = {
    "Content-Type": "text/html; charset=utf-8",
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'",
}
STYLE = """
:root { color-scheme: light dark }
body { font: 16px/1.6 system-ui, sans-serif; max-width: 38rem; margin: 3rem auto; padding: 0 1.25rem }
h1 { font-size: 1.5rem; line-height: 1.3 }
li { margin: .5rem 0 }
code, kbd { font-family: ui-monospace, monospace; font-size: .9em }
label { display: block; font-weight: 600; margin-top: 1.5rem }
input { font: inherit; width: 100%; box-sizing: border-box; padding: .6rem; margin: .4rem 0 .8rem; -webkit-text-security: disc }
button { font: inherit; padding: .55rem 1rem; cursor: pointer }
.error { border-left: 4px solid #d33; padding: .4rem .8rem }
.other { margin-top: 2.5rem; padding-top: 1rem; border-top: 1px solid #8886 }
"""


def _page(title: str, body: str) -> str:
    return (f'<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f"<title>{title}</title><style>{STYLE}</style><h1>{title}</h1>{body}</html>")


def _form(window: str | None, error: str = "") -> str:
    keys = "<kbd>Cmd</kbd> + <kbd>Option</kbd> + <kbd>I</kbd>" if sys.platform == "darwin" else "<kbd>F12</kbd>"
    # Ô nhập là type=text được che bằng CSS: type=password sẽ khiến trình duyệt hỏi lưu mật khẩu
    body = f"""
{f'<p class="error" role="alert">{escape(error)}</p>' if error else ""}
<ol>
<li>Mở <a href="{vnoi_session.BASE_URL}/user" target="_blank" rel="noreferrer">VNOI</a> và đăng nhập nếu chưa.</li>
<li>Ở tab VNOI đó, nhấn {keys} rồi chọn <b>Application</b> (Firefox, Safari: <b>Storage</b>) → <b>Cookies</b>
→ <code>{vnoi_session.BASE_URL}</code>.</li>
<li>Copy giá trị của <code>sessionid</code> và dán vào đây.</li>
</ol>
<form method="post">
<label for="sessionid">sessionid</label>
<input id="sessionid" name="sessionid" type="text" autocomplete="off" spellcheck="false" autofocus required>
<button>Đăng nhập</button>
</form>
<p>Cookie này có giá trị như mật khẩu. Nó chỉ được lưu trên máy bạn, không gửi cho AI.
Nếu sau này bạn đăng xuất VNOI ở trình duyệt này thì vnoi-mcp cũng mất đăng nhập.</p>"""
    if window:
        body += f"""
<form method="post" class="other">
<p>Không muốn copy? Có thể đăng nhập trong một cửa sổ {escape(window)} riêng.</p>
<button name="window" value="1">Mở cửa sổ {escape(window)}</button>
</form>"""
    return _page("Đăng nhập VNOI cho vnoi-mcp", body)


class LocalServer(ThreadingHTTPServer):
    request_queue_size = 128                  # mặc định là 5, trình duyệt mở nhiều kết nối cùng lúc có thể bị từ chối

    def server_bind(self):
        """Bỏ bước tra tên miền ngược của HTTPServer: máy có DNS chậm sẽ phải chờ vài chục giây"""
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class LoginPage:
    """check: nhận chuỗi người dùng dán, trả về (cookie, username) hoặc báo VnoiError. Trang không tự lưu cookie.
    window: tên trình duyệt có thể mở cửa sổ riêng, None nếu không có."""

    def __init__(self, check: Callable[[str], tuple[str, str]], window: str | None = None):
        self.login: tuple[str, str] | None = None         # vẫn là None khi xong nghĩa là người dùng chọn mở cửa sổ riêng
        self._first, self._done, page = threading.Lock(), threading.Event(), self
        path = f"/{secrets.token_urlsafe(24)}"

        class Handler(BaseHTTPRequestHandler):
            timeout = 30

            def _expected(self) -> bool:
                """Đúng địa chỉ bí mật, và đúng Host để tên miền lạ trỏ về 127.0.0.1 không đọc được trang"""
                ok = self.path == path and self.headers.get("Host") == page.host
                if not ok:
                    self._send(404, "")
                return ok

            def _send(self, status: int, text: str) -> None:
                self.send_response(status)
                for name, value in HEADERS.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(text.encode())

            def _finish(self, title: str, login: tuple[str, str] | None = None) -> None:
                """Chỉ người đến trước được tính: mở hai tab với hai tài khoản thì tab sau không đè lên tab trước"""
                if not page._first.acquire(blocking=False):
                    self._send(200, _page("Lần đăng nhập này đã kết thúc", "<p>Bạn có thể đóng tab này.</p>"))
                    return
                page.login = login
                try:
                    self._send(200, _page(title, "<p>Bạn có thể đóng tab này.</p>"))
                except OSError:               # người dùng đóng tab trước khi nhận xong: việc vẫn tính là đã xong
                    pass
                page._done.set()

            def do_GET(self):
                if self._expected():
                    self._send(200, _form(window))

            def do_POST(self):
                length = self.headers.get("Content-Length", "")
                # Đọc hết rồi mới trả lời, nếu không hệ điều hành có thể cắt kết nối và người dùng không thấy lỗi
                body = self.rfile.read(min(int(length), MAX_READ)) if length.isdigit() else b""
                if not self._expected():
                    return
                if not length.isdigit() or int(length) > MAX_BODY:
                    self._send(400, _form(window, "Nội dung vừa dán không giống sessionid"))
                    return
                data = parse_qs(body.decode("utf-8", "replace"))
                if window and "window" in data:
                    self._finish("Đang mở cửa sổ đăng nhập…")
                    return
                try:
                    login = check(data.get("sessionid", [""])[0])
                except VnoiError as e:
                    self._send(200, _form(window, str(e)))
                except requests.RequestException:
                    self._send(200, _form(window, "Không kết nối được tới VNOI, hãy thử lại"))
                else:
                    self._finish(f"Đã đăng nhập: {escape(login[1])}", login)

            def log_message(self, *args):
                pass

        self._server = LocalServer(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self._server.server_port}"
        self.url = f"http://{self.host}{path}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def wait(self, timeout: float) -> bool:
        """False nếu hết giờ mà người dùng chưa làm gì xong. Sau đó trang không nhận thêm ai nữa."""
        return self._done.wait(timeout) or (not self._first.acquire(blocking=False) and self._done.wait(10))

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
