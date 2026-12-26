"""Đăng nhập VNOI bằng trình duyệt mặc định của máy, rồi lưu lại sessionid.

- Trình duyệt mặc định thuộc nhân Chromium quen thuộc: mở một cửa sổ riêng, người dùng đăng nhập, tool tự lấy cookie.
- Trình duyệt mặc định khác (Firefox, Safari, Arc, Dia...): mở trang của login_page.py để người dùng dán cookie.
- Người dùng tự gõ mật khẩu trên trang của VNOI, tool không thấy mật khẩu.
- Cửa sổ riêng chạy với hồ sơ tạm: không đụng tới cookie, tab hay tài khoản khác, và bị xóa khi xong.
- Tool điều khiển trình duyệt qua pipe (--remote-debugging-pipe) thay vì cổng mạng,
  để chương trình khác trên máy không nối vào lấy cookie được.
- Giá trị cookie không bao giờ được in ra hay trả về cho model."""
import contextlib
import getpass
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

from vnoi_mcp import session as vnoi_session
from vnoi_mcp.login_page import LoginPage
from vnoi_mcp.session import VnoiError, current_user, make_session, save_session, session_with

LOGIN_TIMEOUT = 600                           # cho người dùng 10 phút để đăng nhập
COOKIE = re.compile(r"[A-Za-z0-9]{16,128}")
VERIFY_EVERY = 3                              # số giây giữa hai lần hỏi VNOI "đã đăng nhập chưa"
MAX_FAILURES = 5                              # VNOI lỗi liên tiếp chừng này lần (khoảng 1,5 phút) thì thôi
TOO_SLOW = "Hết 10 phút mà chưa đăng nhập xong. Hãy thử lại."
PASTE_HINT = "Có thể chạy `vnoi-mcp login --paste` trong terminal để dán cookie thủ công."

# Chỉ gồm các trình duyệt chắc chắn nhận hồ sơ tạm. Trình duyệt lạ có thể lờ --user-data-dir đi và mở hồ sơ thật.
MAC_BROWSERS = ("Google Chrome", "Brave Browser", "Microsoft Edge", "Chromium", "Vivaldi")
LINUX_BROWSERS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                  "brave-browser", "microsoft-edge", "microsoft-edge-stable", "vivaldi", "vivaldi-stable")
WINDOWS_BROWSERS = (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe",
                    r"CocCoc\Browser\Application\browser.exe", r"BraveSoftware\Brave-Browser\Application\brave.exe",
                    r"Vivaldi\Application\vivaldi.exe", r"Chromium\Application\chrome.exe")


# Gán fd 3, 4 rồi biến thành trình duyệt. Không dùng sh vì dash (Ubuntu, Debian) không nhận số fd từ 10 trở lên.
SET_FDS = """
import os, sys
for source, target in zip(map(int, sys.argv[1:3]), (3, 4)):
    os.dup2(source, target)
    os.close(source)
os.execv(sys.argv[3], sys.argv[3:])
"""


class _Closed(Exception):
    """Trình duyệt đã bị đóng"""


def _output(*command: str) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _mac_browsers() -> tuple[list[str], list[str]]:
    default = _output("osascript", "-l", "JavaScript", "-e", 'ObjC.import("AppKit"); $.NSWorkspace.sharedWorkspace'
                      f'.URLForApplicationToOpenURL($.NSURL.URLWithString("{vnoi_session.BASE_URL}")).path.js')
    apps = [folder / f"{name}.app" for folder in (Path("/Applications"), Path.home() / "Applications")
            for name in MAC_BROWSERS]

    def programs(apps):
        return [str(app / "Contents" / "MacOS" / app.stem) for app in apps if app.stem in MAC_BROWSERS]
    return programs([Path(default)]), programs(apps)


def _linux_browsers() -> tuple[list[str], list[str]]:
    default = _output("xdg-settings", "get", "default-web-browser").removesuffix(".desktop")

    def programs(names):
        return [path for name in names if name in LINUX_BROWSERS and (path := shutil.which(name))]
    return programs([default]), programs(LINUX_BROWSERS)


def _windows_default() -> str:
    """Đường dẫn .exe của trình duyệt mặc định, đọc từ registry"""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations"
                                                      r"\UrlAssociations\https\UserChoice") as key:
            program = winreg.QueryValueEx(key, "ProgId")[0]
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"{program}\shell\open\command") as key:
            command = winreg.QueryValueEx(key, None)[0]     # "C:\...\chrome.exe" --single-argument %1
    except OSError:
        return ""
    return command.split('"')[1] if command.startswith('"') else re.split(r"(?<=\.exe) ", command, flags=re.I)[0]


def _windows_browsers() -> tuple[list[str], list[str]]:
    default = _windows_default()
    known = default.lower().endswith(tuple("\\" + b.lower() for b in WINDOWS_BROWSERS))
    roots = [os.environ[v] for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA") if os.environ.get(v)]
    return [default] * known, [f"{root}\\{browser}" for browser in WINDOWS_BROWSERS for root in roots]


def has_screen() -> bool:
    return sys.platform in ("darwin", "win32") or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def find_browsers() -> tuple[str | None, str | None]:
    """(trình duyệt mặc định, trình duyệt khác) mở được cửa sổ riêng. None nếu không có."""
    chosen = vnoi_session.setting("VNOI_BROWSER")
    if chosen:
        if not Path(chosen).is_file():
            raise VnoiError(f"Không tìm thấy trình duyệt VNOI_BROWSER={chosen}")
        return chosen, None
    groups = {"darwin": _mac_browsers, "win32": _windows_browsers}.get(sys.platform, _linux_browsers)()
    default, others = ([path for path in group if Path(path).is_file()] for group in groups)
    return next(iter(default), None), next((path for path in others if path not in default), None)


def browser_name(program: str) -> str:
    """Tên dễ đọc, vì trên Windows file chạy tên là msedge.exe, browser.exe (Cốc Cốc)..."""
    stem = Path(program).stem
    names = {"edge": "Edge", "chromium": "Chromium", "chrome": "Chrome", "brave": "Brave", "vivaldi": "Vivaldi"}
    return "Cốc Cốc" if stem == "browser" else next((n for word, n in names.items() if word in stem.lower()), stem)


def open_default(url: str) -> None:
    """Mở url trong trình duyệt mặc định, với đúng hồ sơ người dùng dùng hằng ngày.
    Không dùng webbrowser.open vì trên Linux nó để trình duyệt ghi vào stdout, tức là vào kênh MCP."""
    try:
        if sys.platform == "win32":
            os.startfile(url)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", url], start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        raise VnoiError(f"Không mở được trình duyệt mặc định. {PASTE_HINT}") from None


def _spawn(command: list[str], child_in: int, child_out: int) -> subprocess.Popen:
    """Chạy trình duyệt (url đứng cuối `command`), trao cho nó hai đầu pipe và không trao gì khác"""
    # stdout của tiến trình này là kênh MCP, không được để trình duyệt ghi vào
    quiet = {name: subprocess.DEVNULL for name in ("stdin", "stdout", "stderr")}
    if sys.platform == "win32":               # Windows không có fd kế thừa, phải báo số handle cho trình duyệt
        import msvcrt
        handles = [msvcrt.get_osfhandle(fd) for fd in (child_in, child_out)]
        for handle in handles:
            os.set_handle_inheritable(handle, True)
        *command, url = command
        return subprocess.Popen([*command, f"--remote-debugging-io-pipes={handles[0]},{handles[1]}", url], **quiet,
                                startupinfo=subprocess.STARTUPINFO(lpAttributeList={"handle_list": handles}))
    import fcntl
    # Trình duyệt đọc lệnh ở fd 3 và trả lời ở fd 4. Dời lên số cao để hai phép gán không đè nhau.
    high = [fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 20) for fd in (child_in, child_out)]
    try:
        return subprocess.Popen([sys.executable, "-I", "-c", SET_FDS, *map(str, high), *command],
                                pass_fds=high, start_new_session=True, **quiet)
    finally:
        for fd in high:
            os.close(fd)


class _Browser:
    """Trình duyệt chạy với hồ sơ tạm, nhận lệnh DevTools dạng JSON kết thúc bằng byte 0"""

    def __init__(self, command: list[str], url: str):
        self._profile = tempfile.TemporaryDirectory(prefix="vnoi-login-", ignore_cleanup_errors=True)
        child_in, self._out = os.pipe()
        self._in, child_out = os.pipe()
        try:
            self._process = _spawn([*command, f"--user-data-dir={self._profile.name}", "--remote-debugging-pipe",
                                    "--no-first-run", "--no-default-browser-check", "--window-size=1000,800", url],
                                   child_in, child_out)
        except BaseException:
            os.close(self._in)
            os.close(self._out)
            self._profile.cleanup()
            raise
        finally:
            os.close(child_in)
            os.close(child_out)
        self._id, self._replies = 0, queue.SimpleQueue()
        # Đọc bằng luồng riêng vì Windows không có select cho pipe
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        buffer = b""
        try:
            while chunk := os.read(self._in, 1 << 16):
                *messages, buffer = (buffer + chunk).split(b"\0")
                for message in messages:
                    self._replies.put(json.loads(message))
        except (OSError, ValueError):
            pass
        self._replies.put(None)               # hết pipe: trình duyệt đã tắt

    def call(self, method: str, timeout: float = 20) -> dict:
        self._id += 1
        try:
            os.write(self._out, json.dumps({"id": self._id, "method": method}).encode() + b"\0")
        except OSError as e:
            raise _Closed from e
        deadline = time.monotonic() + timeout
        while True:
            try:
                reply = self._replies.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                raise _Closed from None
            if reply is None:
                self._replies.put(None)       # để lần gọi sau cũng biết là đã tắt
                raise _Closed
            if reply.get("id") == self._id:   # bỏ qua các sự kiện và trả lời cũ
                return reply.get("result", {})

    def window_open(self) -> bool:
        return any(t.get("type") == "page" for t in self.call("Target.getTargets").get("targetInfos", []))

    def session_cookie(self) -> str | None:
        host = urlparse(vnoi_session.BASE_URL).hostname
        for c in self.call("Storage.getCookies").get("cookies", []):
            if c.get("name") == "sessionid" and c.get("domain", "").lstrip(".") == host:
                return c.get("value")
        return None

    def close(self) -> None:
        try:
            self.call("Browser.close", timeout=3)
        except _Closed:
            pass
        os.close(self._out)
        try:
            self._process.wait(5)
        except subprocess.TimeoutExpired:
            self._process.terminate()
            try:
                self._process.wait(5)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
        self._reader.join(5)
        if not self._reader.is_alive():       # đóng pipe khi luồng kia còn đang đọc sẽ bị treo trên Windows
            os.close(self._in)
        for _ in range(20):                   # hồ sơ tạm có chứa cookie; Windows nhả khóa file chậm nên phải thử lại
            self._profile.cleanup()
            if not os.path.exists(self._profile.name):
                break
            time.sleep(0.25)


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
        browser = _Browser([program], f"{vnoi_session.BASE_URL}{vnoi_session.LOGIN_PATH}/?next=/user")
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
                raise _Closed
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
    except _Closed:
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
            open_default(f"{vnoi_session.BASE_URL}/user")
    print("Đăng nhập oj.vnoi.info trên trình duyệt, mở DevTools → Application → Cookies, copy giá trị sessionid.")
    cookie, user = _check_pasted(getpass.getpass("sessionid (không hiện khi dán): "))
    save_session(cookie)
    return f"Đã đăng nhập VNOI với tài khoản {user}"
