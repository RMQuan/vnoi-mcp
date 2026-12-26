import stat
import sys
from types import SimpleNamespace

import pytest
import requests

from vnoi_mcp import server, session
from vnoi_mcp.session import (
    LOGIN_ERROR, VnoiError, current_user, fetch, forget_session, make_session, save_session, session_cookie,
    session_with, url_for,
)


def test_fetch_reports_login_and_missing_page(html, fake):
    with pytest.raises(VnoiError, match="cookie hết hạn"):
        fetch(fake({"/submission/1": "LOGIN"}), url_for("submission", "1"))
    with pytest.raises(VnoiError, match="404.*No such problem|404.*Could not find.*CHƯA đăng nhập"):
        fetch(fake({"/problem/x": (404, html("missing.html"))}), url_for("problem", "x"))
    with pytest.raises(VnoiError, match=LOGIN_ERROR[:20]):
        current_user(fake({"/user": "LOGIN"}))


def test_url_is_escaped():
    assert url_for("problem", "../user") == "https://oj.vnoi.info/problem/..%2Fuser"
    for bad in ("", "..", " "):
        with pytest.raises(VnoiError):
            url_for("problem", bad)


def test_cookie_is_reread_from_env_file():
    with pytest.raises(VnoiError):
        make_session()
    assert make_session(login=False).cookies.get("sessionid") is None
    for value in ("one", "two"):              # đổi .env khi server đang chạy
        session.ENV_FILE.write_text(f"VNOI_SESSION={value}\n")
        assert make_session().cookies.get("sessionid") == value


REPLY = SimpleNamespace(headers={}, url="https://oj.vnoi.info/")
REAL_SEND = requests.Session.send


def test_every_request_has_timeout(monkeypatch):
    seen = {}
    monkeypatch.setattr("requests.sessions.Session.request", lambda self, m, u, **kw: seen.update(kw) or REPLY)
    make_session(login=False).get("https://oj.vnoi.info/")
    assert seen["timeout"] == session.TIMEOUT


# ---- cookie không được lọt ra ngoài

def test_bad_cookie_is_never_shown(monkeypatch):
    for value in ("SECRETSECRET\nx", "SECRETSECRET x", "SECRETSECRETé"):
        monkeypatch.setenv("VNOI_SESSION", value)
        out = server.vnoi_check_login()
        assert "ký tự lạ" in out and "SECRET" not in out


def test_unexpected_errors_hide_the_cookie(monkeypatch):
    monkeypatch.setenv("VNOI_SESSION", "SECRETSECRET")

    def fail(error):
        def run():
            raise error
        return server._safe(run)
    assert fail(ValueError("sessionid=SECRETSECRET hỏng")) == "Lỗi: ValueError: sessionid=*** hỏng"
    assert "không trả lời kịp" in fail(requests.ReadTimeout("x")) and "Không kết nối" in fail(requests.ConnectionError("x"))


@pytest.mark.parametrize("target, followed", [
    ("/problem/abc", True), ("https://oj.vnoi.info/problem/abc", True), ("http://oj.vnoi.info/x", False),
    ("https://sub.oj.vnoi.info/x", False), ("https://oj.vnoi.info.evil.example/x", False), ("//evil.example/x", False)])
def test_redirects_never_carry_the_cookie_elsewhere(monkeypatch, target, followed):
    sent = []

    def send(self, request, **kwargs):
        sent.append(request.url)
        r = requests.Response()
        r.url, r.request, r.raw, r._content = request.url, request, SimpleNamespace(), b"ok"
        r.status_code = 302 if len(sent) == 1 else 200
        if len(sent) == 1:
            r.headers["Location"] = target
        return r
    monkeypatch.setattr("requests.sessions.Session.send", REAL_SEND)
    monkeypatch.setattr("requests.adapters.HTTPAdapter.send", send)
    monkeypatch.setattr("requests.cookies.extract_cookies_to_jar", lambda *args: None)
    monkeypatch.setattr("requests.sessions.extract_cookies_to_jar", lambda *args: None)
    s = session_with("SECRETSECRET")
    if followed:
        assert fetch(s, "https://oj.vnoi.info/a") == "ok" and len(sent) == 2
    else:
        with pytest.raises(VnoiError, match="chuyển hướng sang một trang ngoài"):
            fetch(s, "https://oj.vnoi.info/a")
        assert len(sent) == 1


def test_saved_file_is_private():
    save_session("a")
    save_session("b")
    if sys.platform != "win32":               # Windows bảo vệ bằng quyền của thư mục người dùng
        assert stat.S_IMODE(session.SESSION_FILE.stat().st_mode) == 0o600
    assert session_cookie() == "b" and len(list(session.SESSION_FILE.parent.iterdir())) == 1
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
    session.SESSION_FILE.parent.mkdir(parents=True)
    session.SESSION_FILE.write_text("[1]")
    assert session_cookie() == ""
