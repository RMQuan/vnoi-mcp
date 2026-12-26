from pathlib import Path
from types import SimpleNamespace

import pytest

from vnoi_mcp import result as vnoi_result
from vnoi_mcp import session as vnoi_session
from vnoi_mcp import submit as vnoi_submit
from vnoi_mcp.session import BASE_URL

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def html():
    return lambda name: (FIXTURES / name).read_text(encoding="utf-8")


class FakeSession:
    """Thay requests.Session: trả về trang đã định sẵn, không bao giờ ra mạng.
    routes: đường dẫn → HTML, (status, HTML), exception, hoặc list các giá trị đó (dùng lần lượt)."""

    def __init__(self, routes=None, post=None):
        self.routes, self.post_reply = routes or {}, post
        self.posts, self.gets, self.params, self.clock_skew = [], [], [], 0.0

    def get(self, url, **kwargs):
        path = url.removeprefix(BASE_URL)
        self.gets.append(path)
        self.params.append(kwargs.get("params"))
        reply = self.routes[path]
        if isinstance(reply, list):
            reply = reply.pop(0) if len(reply) > 1 else reply[0]
        if isinstance(reply, Exception):
            raise reply
        if reply == "LOGIN":
            return SimpleNamespace(url=f"{BASE_URL}/accounts/login/?next={path}", status_code=200, text="")
        status, text = reply if isinstance(reply, tuple) else (200, reply)
        return SimpleNamespace(url=url, status_code=status, text=text)

    def post(self, url, **kwargs):
        self.posts.append((url, kwargs))
        if isinstance(self.post_reply, Exception):
            raise self.post_reply
        status, headers, text = self.post_reply
        return SimpleNamespace(status_code=status, headers=headers, text=text)


@pytest.fixture
def fake():
    return FakeSession


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """Không test nào được đọc .env thật, ngủ thật, hay ra mạng thật"""
    monkeypatch.setattr(vnoi_session, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(vnoi_session, "SESSION_FILE", tmp_path / "config" / "session.json")
    for name in ("VNOI_SESSION", "VNOI_ALLOW_CONTEST", "VNOI_SUBMIT_DIR", "VNOI_BROWSER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(vnoi_submit.time, "sleep", lambda _: None)
    monkeypatch.setattr(vnoi_result.time, "sleep", lambda _: None)

    def no_network(*args, **kwargs):
        raise AssertionError("Test không được ra mạng")
    monkeypatch.setattr("requests.sessions.Session.send", no_network)
    monkeypatch.setattr("vnoi_mcp.login.open_default", no_network)
