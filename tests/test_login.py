import contextlib
import http.client
import json
import queue
import re
import stat
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlencode, urlsplit

import pytest
import requests

from vnoi_mcp import server
from vnoi_mcp import login as vnoi_login
from vnoi_mcp import login_page as vnoi_login_page
from vnoi_mcp import session as vnoi_session
from vnoi_mcp.session import VnoiError, forget_session, make_session, save_session, session_cookie


FAKE = [sys.executable, str(Path(__file__).parent / "fake_browser.py")]
RealBrowser = vnoi_login._Browser


@pytest.fixture
def browser(monkeypatch, tmp_path):
    """Chạy kịch bản trên trình duyệt giả. Chỉ cookie "real" là đã đăng nhập."""
    log = tmp_path / "log"
    log.touch()
    monkeypatch.setenv("VNOI_TEST_LOG", str(log))
    monkeypatch.setattr(vnoi_login, "has_screen", lambda: True)
    monkeypatch.setattr(vnoi_login, "find_browsers", lambda: ("fake", None))
    monkeypatch.setattr(vnoi_login, "_Browser", lambda command, url: RealBrowser(FAKE, url))
    monkeypatch.setattr(vnoi_login, "VERIFY_EVERY", 0)
    monkeypatch.setattr(vnoi_login, "_job", None)

    def current_user(s):
        if s.cookies.get("sessionid") != "real":
            raise VnoiError("chưa đăng nhập")
        return "me"
    monkeypatch.setattr(vnoi_login, "current_user", current_user)

    def play(script):
        monkeypatch.setenv("VNOI_TEST_SCRIPT", script)
        return lambda: [json.loads(line) for line in log.read_text().splitlines()]
    return play


def profile_of(args):
    return Path(next(a for a in args if a.startswith("--user-data-dir=")).split("=", 1)[1])


def test_login_saves_only_the_verified_vnoi_cookie(browser):
    launches = browser("none,anon,anon,real")
    assert vnoi_login.login(wait=20) == "Đã đăng nhập VNOI với tài khoản me"
    assert session_cookie() == "real" and make_session().cookies.get("sessionid") == "real"
    args = launches()[0]
    assert "--remote-debugging-pipe" in args and not any("remote-debugging-port" in a for a in args)
    assert args[-1] == "https://oj.vnoi.info/accounts/login/?next=/user"
    assert not profile_of(args).exists()      # hồ sơ tạm có chứa cookie nên phải được xóa


@pytest.mark.parametrize("script", ["none,none,closed", "none,quit", "quit"])
def test_closing_the_window(browser, script):
    launches = browser(script)
    with pytest.raises(VnoiError, match="đã đóng trước khi đăng nhập xong"):
        vnoi_login.login(wait=20)
    assert session_cookie() == "" and not profile_of(launches()[0]).exists()


def test_calling_again_follows_the_same_window(browser):
    launches = browser("none," * 6 + "real")
    assert vnoi_login.login(wait=0).startswith("ĐANG CHỜ")
    assert vnoi_login.login(wait=20) == "Đã đăng nhập VNOI với tài khoản me"
    assert len(launches()) == 1


def test_working_session_does_not_open_a_window(browser):
    launches = browser("real")
    save_session("real")
    assert vnoi_login.login(wait=20) == "Đã đăng nhập sẵn với tài khoản me" and not launches()
    assert vnoi_login.login(wait=20, switch_account=True) == "Đã đăng nhập VNOI với tài khoản me"
    assert len(launches()) == 1


def test_gives_up_after_the_time_limit(browser, monkeypatch):
    browser("anon")
    monkeypatch.setattr(vnoi_login, "LOGIN_TIMEOUT", 0.3)
    with pytest.raises(VnoiError, match="chưa đăng nhập xong"):
        vnoi_login.login(wait=20)


def test_unexpected_error_does_not_leak_details(browser, monkeypatch):
    def broken():
        raise RuntimeError("sessionid=bi-mat")
    monkeypatch.setattr(vnoi_login, "find_browsers", broken)
    assert "bi-mat" not in server.vnoi_login() and "RuntimeError" in server.vnoi_login()


def send(url, data=None, host=None):
    """Gửi như trình duyệt tới trang trên máy, trả về (mã HTTP, nội dung)"""
    parts = urlsplit(url)
    connection = http.client.HTTPConnection(parts.netloc, timeout=10)
    connection.request("POST" if data is not None else "GET", parts.path, urlencode(data or {}),
                       {"Host": host or parts.netloc, "Content-Type": "application/x-www-form-urlencoded"})
    reply = connection.getresponse()
    return reply.status, reply.read().decode()


@pytest.fixture
def page(browser, monkeypatch):
    """Trình duyệt mặc định không mở được cửa sổ riêng (như Dia, Firefox). Gọi page(script) để lấy địa chỉ trang."""
    def play(script="real", browsers=(None, "Brave Browser")):
        launches = browser(script)
        opened = queue.SimpleQueue()
        monkeypatch.setattr(vnoi_login, "find_browsers", lambda: browsers)
        monkeypatch.setattr(vnoi_login, "open_default", opened.put)
        vnoi_login.login(wait=0)
        url = opened.get(timeout=20)
        message = vnoi_login.login(wait=0)
        assert message.startswith("ĐANG CHỜ") and url in message            # lỡ đóng tab thì mở lại được
        return url, launches
    monkeypatch.setattr(vnoi_login, "COOKIE", re.compile("real|anon"))
    return play


def test_other_default_browsers_get_a_page_for_pasting(page):
    url, launches = page()
    assert url.startswith("http://127.0.0.1:")
    status, text = send(url)
    assert status == 200 and "sessionid" in text and "Mở cửa sổ Brave Browser" not in text and "Mở cửa sổ Brave" in text
    for wrong, message in (("<b>x", "không giống sessionid"), ("anon", "VNOI không nhận cookie này")):
        status, text = send(url, {"sessionid": wrong})
        assert status == 200 and message in text and "<b>x" not in text and session_cookie() == ""
    status, text = send(url, {"sessionid": " sessionid=real; "})
    assert "Đã đăng nhập: me" in text
    assert vnoi_login.login(wait=20) == "Đã đăng nhập VNOI với tài khoản me"
    assert session_cookie() == "real" and not launches()                   # không tự mở trình duyệt khác
    with pytest.raises(OSError):
        send(url)                                                          # xong việc thì trang không còn chạy


def test_closing_the_tab_right_after_sending_still_counts(page, monkeypatch):
    url, _ = page()
    real_page = vnoi_login_page._page

    def tab_closed(title, body):
        if title.startswith("Đã đăng nhập"):
            raise BrokenPipeError
        return real_page(title, body)
    monkeypatch.setattr(vnoi_login_page, "_page", tab_closed)
    with pytest.raises((OSError, http.client.HTTPException)):
        send(url, {"sessionid": "real"})
    assert vnoi_login.login(wait=20) == "Đã đăng nhập VNOI với tài khoản me"


def test_only_the_first_tab_counts():
    slow, checking = threading.Event(), threading.Event()

    def check(pasted):
        if pasted == "alice":
            checking.set()
            slow.wait(20)
        return pasted, pasted
    page, late = vnoi_login_page.LoginPage(check), []
    tab = threading.Thread(target=lambda: late.append(send(page.url, {"sessionid": "alice"})[1]))
    tab.start()
    checking.wait(20)
    assert "Đã đăng nhập: bob" in send(page.url, {"sessionid": "bob"})[1]
    assert page.wait(0)
    slow.set()
    tab.join(20)
    page.close()
    assert "đã kết thúc" in late[0] and page.login == ("bob", "bob")


def test_nobody_gets_in_after_the_time_is_up():
    page = vnoi_login_page.LoginPage(lambda pasted: (pasted, pasted))
    assert not page.wait(0)
    assert "đã kết thúc" in send(page.url, {"sessionid": "bob"})[1] and page.login is None
    page.close()


def test_vnoi_being_down_ends_the_wait_with_the_real_reason(browser, monkeypatch):
    launches = browser("real")

    def down(s):
        raise VnoiError("VNOI trả về HTTP 502: Bad gateway", 502)
    monkeypatch.setattr(vnoi_login, "current_user", down)
    with pytest.raises(VnoiError, match="VNOI đang có sự cố: VNOI trả về HTTP 502"):
        vnoi_login.login(wait=20, switch_account=True)
    assert session_cookie() == "" and not profile_of(launches()[0]).exists()


def test_logins_at_the_same_time_do_not_break_each_other():
    errors = []

    def save(name):
        try:
            for _ in range(30):
                save_session(name)
        except OSError as e:
            errors.append(e)
    threads = [threading.Thread(target=save, args=(name,)) for name in ("a", "b", "c")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors or sys.platform == "win32"      # Windows có thể từ chối thay file đang được thay
    assert session_cookie() in ("a", "b", "c") and len(list(vnoi_session.SESSION_FILE.parent.iterdir())) == 1


def test_page_opens_without_a_name_lookup(page, monkeypatch):
    monkeypatch.setattr("socket.getfqdn", lambda *args: pytest.fail("máy có DNS chậm sẽ bị treo ở đây"))
    url, _ = page()
    send(url, {"sessionid": "real"})
    vnoi_login.login(wait=20)


def test_page_can_switch_to_a_window(page):
    url, launches = page()
    assert "Đang mở cửa sổ" in send(url, {"window": "1"})[1]
    assert vnoi_login.login(wait=20) == "Đã đăng nhập VNOI với tài khoản me" and len(launches()) == 1


def test_page_when_that_window_does_not_start(page):
    url, _ = page("broken")
    send(url, {"window": "1"})
    with pytest.raises(VnoiError, match="Không mở được cửa sổ Brave"):
        vnoi_login.login(wait=20)


def test_page_without_another_browser(page):
    url, _ = page(browsers=(None, None))
    assert "Mở cửa sổ" not in send(url)[1]
    send(url, {"window": "1"})                                             # nút không có thì gửi lên cũng vô ích
    assert vnoi_login.login(wait=0).startswith("ĐANG CHỜ")
    send(url, {"sessionid": "real"})
    vnoi_login.login(wait=20)


def test_page_refuses_strangers(page):
    url, _ = page()
    root = url.rsplit("/", 1)[0]
    assert send(root + "/")[0] == 404 and send(root + "/x", {"sessionid": "real"})[0] == 404
    assert send(url, host="evil.example")[0] == 404 and send(url, {"sessionid": "real"}, host="evil.example")[0] == 404
    assert send(url, {"sessionid": "a" * 5000})[0] == 400 and session_cookie() == ""
    send(url, {"sessionid": "real"})
    vnoi_login.login(wait=20)


def test_default_browser_that_does_not_start_gets_the_page(page):
    url, launches = page("broken", browsers=("fake", None))
    assert not profile_of(launches()[0]).exists()
    send(url, {"sessionid": "real"})
    assert vnoi_login.login(wait=20) == "Đã đăng nhập VNOI với tài khoản me"


def test_no_screen(browser, monkeypatch):
    browser("real")
    monkeypatch.setattr(vnoi_login, "has_screen", lambda: False)
    with pytest.raises(VnoiError, match="không có màn hình.*--paste"):
        vnoi_login.login(wait=20)


def make_files(*paths):
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(mode=0o755)


@pytest.mark.skipif(sys.platform == "win32", reason="đường dẫn kiểu macOS")
@pytest.mark.parametrize("default, expected", [
    ("Two", ("Two", "One")), ("One", ("One", "Two")), ("Dia", (None, "One")), ("", (None, "One"))])
def test_default_browser_on_macos(monkeypatch, tmp_path, default, expected):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(vnoi_login.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(vnoi_login, "MAC_BROWSERS", ("One", "Two"))
    apps = {name: tmp_path / "Applications" / f"{name}.app" for name in ("One", "Two", "Dia")}
    make_files(*(app / "Contents" / "MacOS" / name for name, app in apps.items()))
    monkeypatch.setattr(vnoi_login, "_output", lambda *command: str(apps.get(default, "")))
    assert tuple(path and Path(path).name for path in vnoi_login.find_browsers()) == expected


@pytest.mark.skipif(sys.platform == "win32", reason="file chạy kiểu Linux")
def test_default_browser_on_linux(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(vnoi_login, "_output", lambda *command: "microsoft-edge.desktop")
    assert vnoi_login.find_browsers() == (None, None)
    make_files(tmp_path / "google-chrome", tmp_path / "microsoft-edge")
    assert vnoi_login.find_browsers() == (str(tmp_path / "microsoft-edge"), str(tmp_path / "google-chrome"))
    monkeypatch.setattr(vnoi_login, "_output", lambda *command: "firefox.desktop")
    assert vnoi_login.find_browsers() == (None, str(tmp_path / "google-chrome"))
    for name in ("DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)
    assert not vnoi_login.has_screen()


@pytest.mark.parametrize("command, expected", [
    (r'"C:\X\CocCoc\Browser\Application\browser.exe" --single-argument %1', [r"C:\X\CocCoc\Browser\Application\browser.exe"]),
    (r"C:\X\Google\Chrome\Application\chrome.exe %1", [r"C:\X\Google\Chrome\Application\chrome.exe"]),
    (r'"C:\X\Mozilla Firefox\firefox.exe" -osint -url "%1"', []), (None, [])])
def test_default_browser_on_windows(monkeypatch, command, expected):
    keys = {r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice": {"ProgId": "MyBrowser"},
            r"MyBrowser\shell\open\command": {None: command}}

    def open_key(root, name):
        if command is None:
            raise FileNotFoundError
        return contextlib.nullcontext(keys[name])
    monkeypatch.setitem(sys.modules, "winreg", SimpleNamespace(
        HKEY_CURRENT_USER=1, HKEY_CLASSES_ROOT=2, OpenKey=open_key, QueryValueEx=lambda key, name: (key[name], 1)))
    monkeypatch.setenv("ProgramFiles", r"C:\PF")
    default, others = vnoi_login._windows_browsers()
    assert default == expected and r"C:\PF\Microsoft\Edge\Application\msedge.exe" in others


@pytest.mark.parametrize("program, name", [("msedge.exe", "Edge"), ("browser.exe", "Cốc Cốc"), ("chrome.exe", "Chrome"),
                                           ("Brave Browser", "Brave"), ("chromium", "Chromium"), ("mine", "mine")])
def test_browser_name(program, name):
    assert vnoi_login.browser_name(program) == name


def test_chosen_browser_wins(monkeypatch, tmp_path):
    monkeypatch.setenv("VNOI_BROWSER", str(tmp_path / "mine"))
    with pytest.raises(VnoiError, match="Không tìm thấy trình duyệt VNOI_BROWSER"):
        vnoi_login.find_browsers()
    make_files(tmp_path / "mine")
    assert vnoi_login.find_browsers() == (str(tmp_path / "mine"), None)


def test_saved_file_is_private():
    save_session("a")
    save_session("b")
    if sys.platform != "win32":               # Windows bảo vệ bằng quyền của thư mục người dùng
        assert stat.S_IMODE(vnoi_session.SESSION_FILE.stat().st_mode) == 0o600
    assert session_cookie() == "b" and len(list(vnoi_session.SESSION_FILE.parent.iterdir())) == 1
    assert forget_session() and session_cookie() == "" and not forget_session()


def test_login_replaces_an_old_configured_cookie_until_it_changes(monkeypatch):
    monkeypatch.setenv("VNOI_SESSION", "het-han")
    assert session_cookie() == "het-han"
    save_session("moi")
    assert session_cookie() == "moi"          # vừa đăng nhập lại: dùng phiên mới
    monkeypatch.setenv("VNOI_SESSION", "tu-doi")
    assert session_cookie() == "tu-doi"       # người dùng tự đổi cấu hình sau đó: nghe theo họ


def test_login_survives_removing_the_old_configured_cookie(monkeypatch):
    monkeypatch.setenv("VNOI_SESSION", "het-han")
    save_session("moi")
    monkeypatch.delenv("VNOI_SESSION")
    assert session_cookie() == "moi"


def test_damaged_file_is_ignored():
    vnoi_session.SESSION_FILE.parent.mkdir(parents=True)
    vnoi_session.SESSION_FILE.write_text("[1]")
    assert session_cookie() == ""


@pytest.mark.parametrize("pasted, ok", [("a" * 32, True), (f" sessionid={'a' * 32}; ", True), ("a b", False), ("", False)])
def test_paste(monkeypatch, capsys, pasted, ok):
    monkeypatch.setattr(vnoi_login.getpass, "getpass", lambda prompt: pasted)
    monkeypatch.setattr(vnoi_login, "current_user", lambda s: "me")
    opened = []
    monkeypatch.setattr(vnoi_login, "open_default", opened.append)
    monkeypatch.setattr(vnoi_login, "has_screen", lambda: True)
    if ok:
        assert vnoi_login.login_by_paste().endswith("me") and session_cookie() == "a" * 32
    else:
        with pytest.raises(VnoiError, match="không giống sessionid"):
            vnoi_login.login_by_paste()
    assert "a" * 32 not in capsys.readouterr().out and opened == ["https://oj.vnoi.info/user"]


def test_paste_works_when_no_browser_opens(monkeypatch):
    def broken(url):
        raise VnoiError("không mở được")
    monkeypatch.setattr(vnoi_login, "open_default", broken)
    monkeypatch.setattr(vnoi_login, "has_screen", lambda: True)
    monkeypatch.setattr(vnoi_login.getpass, "getpass", lambda prompt: "a" * 32)
    monkeypatch.setattr(vnoi_login, "current_user", lambda s: "me")
    assert vnoi_login.login_by_paste().endswith("me")


def test_vnoi_being_down_is_not_blamed_on_the_cookie(monkeypatch):
    def down(s):
        raise VnoiError("VNOI trả về HTTP 502", 502)
    monkeypatch.setattr(vnoi_login, "current_user", down)
    with pytest.raises(VnoiError, match="502"):
        vnoi_login._check_pasted("a" * 32)


def test_paste_is_checked_before_saving(monkeypatch):
    def offline(s):
        raise requests.ConnectionError
    monkeypatch.setattr(vnoi_login.getpass, "getpass", lambda prompt: "a" * 32)
    monkeypatch.setattr(vnoi_login, "current_user", offline)
    monkeypatch.setattr(vnoi_login, "open_default", lambda url: None)
    with pytest.raises(requests.ConnectionError):
        vnoi_login.login_by_paste()
    assert session_cookie() == ""


def test_command_line(monkeypatch, capsys):
    save_session("x")
    monkeypatch.setattr(sys, "argv", ["vnoi-mcp", "logout"])
    server.main()
    assert "Đã xóa" in capsys.readouterr().out
    ran = []
    monkeypatch.setattr(server.mcp, "run", lambda: ran.append(True))
    monkeypatch.setattr(sys, "argv", ["vnoi-mcp"])
    server.main()
    assert ran and capsys.readouterr().out == ""      # stdout là kênh MCP, không được in gì thêm
