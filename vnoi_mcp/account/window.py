"""Cửa sổ trình duyệt riêng để đăng nhập, điều khiển bằng DevTools.

- Cửa sổ chạy với hồ sơ tạm: không đụng tới cookie, tab hay tài khoản khác, và bị xóa khi xong.
- Tool nói chuyện với trình duyệt qua pipe (--remote-debugging-pipe) thay vì cổng mạng,
  để chương trình khác trên máy không nối vào lấy cookie được."""
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlparse

from vnoi_mcp import session

PROFILE_PREFIX = "vnoi-login-"
LEFTOVER_AGE = 3600                           # một lần đăng nhập kéo dài tối đa 10 phút, nên cũ hơn mức này là không ai dùng nữa
# Gán fd 3, 4 rồi biến thành trình duyệt. Không dùng sh vì dash (Ubuntu, Debian) không nhận số fd từ 10 trở lên.
SET_FDS = """
import os, sys
for source, target in zip(map(int, sys.argv[1:3]), (3, 4)):
    os.dup2(source, target)
    os.close(source)
os.execv(sys.argv[3], sys.argv[3:])
"""


class Closed(Exception):
    """Trình duyệt đã bị đóng"""


def remove_leftovers() -> None:
    """Xóa hồ sơ tạm còn sót từ lần trước, khi tool bị tắt cưỡng bức lúc cửa sổ đăng nhập đang mở: trong đó có thể có cookie.
    Chỉ xóa hồ sơ đã cũ, vì một vnoi-mcp khác trên máy có thể đang mở cửa sổ đăng nhập."""
    for path in Path(tempfile.gettempdir()).glob(f"{PROFILE_PREFIX}*"):
        with suppress(OSError):
            if time.time() - path.lstat().st_mtime > LEFTOVER_AGE:
                shutil.rmtree(path, ignore_errors=True)         # link tượng trưng thì rmtree tự từ chối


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


class Browser:
    """Trình duyệt chạy với hồ sơ tạm, nhận lệnh DevTools dạng JSON kết thúc bằng byte 0"""

    def __init__(self, command: list[str], url: str):
        self._profile = tempfile.TemporaryDirectory(prefix=PROFILE_PREFIX, ignore_cleanup_errors=True)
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
            raise Closed from e
        deadline = time.monotonic() + timeout
        while True:
            try:
                reply = self._replies.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                raise Closed from None
            if reply is None:
                self._replies.put(None)       # để lần gọi sau cũng biết là đã tắt
                raise Closed
            if reply.get("id") == self._id:   # bỏ qua các sự kiện và trả lời cũ
                return reply.get("result", {})

    def window_open(self) -> bool:
        return any(t.get("type") == "page" for t in self.call("Target.getTargets").get("targetInfos", []))

    def session_cookie(self) -> str | None:
        host = urlparse(session.BASE_URL).hostname
        for c in self.call("Storage.getCookies").get("cookies", []):
            if c.get("name") == "sessionid" and c.get("domain", "").lstrip(".") == host:
                return c.get("value")
        return None

    def close(self) -> None:
        try:
            self.call("Browser.close", timeout=3)
        except Closed:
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
