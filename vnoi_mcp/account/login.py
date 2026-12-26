"""Đăng nhập VNOI bằng trình duyệt mặc định của máy, rồi lưu lại sessionid.

- Trình duyệt mặc định thuộc nhân Chromium quen thuộc: mở một cửa sổ riêng (window.py), tool tự lấy cookie.
- Trình duyệt mặc định khác (Firefox, Safari, Arc, Dia...): mở trang của paste_page.py để người dùng dán cookie.
- Người dùng tự gõ mật khẩu trên trang của VNOI, tool không thấy mật khẩu.
- Giá trị cookie không bao giờ được in ra hay trả về cho model."""
import contextlib
import getpass
import re
import threading
import time

import requests

from vnoi_mcp import session
from vnoi_mcp.account.browsers import PASTE_HINT, browser_name, find_browsers, has_screen, open_default
from vnoi_mcp.account.paste_page import LoginPage
from vnoi_mcp.account.window import Browser, Closed
from vnoi_mcp.session import VnoiError, current_user, make_session, save_session, session_with

LOGIN_TIMEOUT = 600                           # cho người dùng 10 phút để đăng nhập
COOKIE = re.compile(r"[A-Za-z0-9]{16,128}")
VERIFY_EVERY = 3                              # số giây giữa hai lần hỏi VNOI "đã đăng nhập chưa"
MAX_FAILURES = 5                              # VNOI lỗi liên tiếp chừng này lần (khoảng 1,5 phút) thì thôi
TOO_SLOW = "Hết 10 phút mà chưa đăng nhập xong. Hãy thử lại."


def _username(cookie: str) -> tuple[str | None, str]:
    """(tên tài khoản, sự cố). Cả hai trống nghĩa là chưa đăng nhập xong, kể cả đang chờ mã 2 bước."""
    try:
        return current_user(session_with(cookie)), ""
    except VnoiError as e:
        return None, str(e) if e.status else ""
    except requests.RequestException:
        return None, "không kết nối được tới VNOI"


def _check_pasted(pasted: str) -> tuple[str, str]:
    """Kiểm tra chuỗi người dùng dán, trả về (cookie, username)"""
    cookie = pasted.strip().removeprefix("sessionid=").strip("; ")
    if not COOKIE.fullmatch(cookie):
        raise VnoiError("Giá trị vừa dán không giống sessionid (chỉ gồm chữ và số)")
    try:
        user = current_user(session_with(cookie))
    except VnoiError as e:
        if e.status:                          # VNOI đang lỗi, không phải do cookie
            raise
        raise VnoiError("VNOI không nhận cookie này: có thể copy thiếu, hoặc nó đã hết hạn. Hãy copy lại.") from None
    return cookie, user


def login_in_window(program: str) -> str | None:
    """Mở cửa sổ riêng, chờ người dùng đăng nhập, lưu cookie. Trả về username, None nếu trình duyệt không chạy được."""
    try:
        browser = Browser([program], f"{session.BASE_URL}{session.LOGIN_PATH}/?next=/user")
    except OSError:
        return None
    started = False
    try:
        browser.call("Browser.getVersion")
        started = True
        deadline, opened, next_check, failures = time.monotonic() + LOGIN_TIMEOUT, False, 0.0, 0
        while time.monotonic() < deadline:
            if browser.window_open():
                opened = True
            elif opened:                      # macOS: đóng hết cửa sổ mà trình duyệt vẫn còn chạy
                raise Closed
            # Chưa đăng nhập cũng có thể có sessionid (ví dụ đang ở bước Google), nên phải hỏi VNOI
            cookie = browser.session_cookie()
            if cookie and time.monotonic() >= next_check:
                user, problem = _username(cookie)
                if user:
                    save_session(cookie)
                    return user
                failures = failures + 1 if problem else 0
                if failures == MAX_FAILURES:
                    raise VnoiError(f"Không kiểm tra được đăng nhập vì VNOI đang có sự cố: {problem}. Hãy thử lại sau.")
                next_check = time.monotonic() + VERIFY_EVERY * 2 ** failures        # VNOI đang lỗi thì hỏi thưa dần
            time.sleep(0.5)
        raise VnoiError(TOO_SLOW)
    except Closed:
        if not started:
            return None
        raise VnoiError(f"Cửa sổ đăng nhập đã đóng trước khi đăng nhập xong. {PASTE_HINT}") from None
    finally:
        browser.close()


class _Job(threading.Thread):
    """Một lần đăng nhập chạy nền, vì nhiều client MCP ngắt lệnh gọi dài quá 60 giây"""

    def __init__(self):
        super().__init__(daemon=True)
        self.user, self.error, self.reported = None, None, False
        self.where = "Trình duyệt mặc định đang được mở trên máy người dùng."

    def run(self):
        try:
            self.user = self._sign_in()
        except VnoiError as e:
            self.error = e
        except Exception as e:                # chỉ ghi loại lỗi, phòng khi nội dung lỗi có dính cookie
            self.error = VnoiError(f"Không mở được trình duyệt để đăng nhập ({type(e).__name__}). {PASTE_HINT}")

    def _window(self, program: str) -> str | None:
        self.where = f"Một cửa sổ {browser_name(program)} riêng đang mở trang đăng nhập VNOI trên máy người dùng."
        return login_in_window(program)

    def _sign_in(self) -> str:
        """Luôn dùng trình duyệt mặc định: mở cửa sổ riêng nếu nó hỗ trợ, không thì mở trang để dán cookie"""
        if not has_screen():
            raise VnoiError(f"Máy này không có màn hình để mở trình duyệt. {PASTE_HINT}")
        default, other = find_browsers()
        user = self._window(default) if default else None
        if user:
            return user
        page = LoginPage(_check_pasted, browser_name(other) if other else None)
        try:
            self.where = (f"Trang hướng dẫn đăng nhập đang mở trong trình duyệt mặc định của người dùng. "
                          f"Nếu họ lỡ đóng tab, có thể mở lại {page.url}")
            open_default(page.url)
            if not page.wait(LOGIN_TIMEOUT):
                raise VnoiError(TOO_SLOW)
        finally:
            page.close()
        if page.login:
            cookie, user = page.login
            save_session(cookie)
            return user
        user = self._window(other)
        if not user:
            raise VnoiError(f"Không mở được cửa sổ {browser_name(other)}. {PASTE_HINT}")
        return user


_job: _Job | None = None
_lock = threading.Lock()


def login(wait: float | None = 45, switch_account: bool = False) -> str:
    """Mở trình duyệt để đăng nhập (hoặc theo dõi tiếp lần đang mở) và chờ tối đa `wait` giây (None = tới khi xong)"""
    global _job
    with _lock:
        if _job is None or _job.reported:
            if not switch_account:
                try:
                    return f"Đã đăng nhập sẵn với tài khoản {current_user(make_session())}"
                except VnoiError as e:
                    if e.status:              # VNOI đang lỗi, không phải do cookie
                        raise
            _job = _Job()
            _job.start()
        job = _job
    job.join(wait)
    if job.is_alive():
        return f"ĐANG CHỜ: {job.where} Hãy nhờ họ đăng nhập ở đó, rồi gọi lại vnoi_login để lấy kết quả."
    job.reported = True
    if job.error:
        raise job.error
    return f"Đã đăng nhập VNOI với tài khoản {job.user}"


def login_by_paste() -> str:
    """Dán cookie trong terminal, chữ gõ vào không hiện ra màn hình. Dùng được cả khi máy không có trình duyệt."""
    if has_screen():
        with contextlib.suppress(VnoiError):  # không mở được thì người dùng tự mở
            open_default(f"{session.BASE_URL}/user")
    print("Đăng nhập oj.vnoi.info trên trình duyệt, mở DevTools → Application → Cookies, copy giá trị sessionid.")
    cookie, user = _check_pasted(getpass.getpass("sessionid (không hiện khi dán): "))
    save_session(cookie)
    return f"Đã đăng nhập VNOI với tài khoản {user}"
