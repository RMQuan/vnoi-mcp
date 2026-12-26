import time

import pytest
import requests

from vnoi_mcp import server
from vnoi_mcp.filters import has_next_page
from vnoi_mcp.session import VnoiError
from vnoi_mcp.submissions.history import (
    language_key, local_time, my_submissions, parse_submission_list, problem_submissions, raw_source,
)
from vnoi_mcp.submissions.submit import find_lost_submission


USER = {"/user": '<a href="/submissions/user/me/">View</a>'}


def test_submission_list(html):
    rows = parse_submission_list(html("submissions.html"))
    assert [r["status"] for r in rows] == ["G", "AC", "WA"]
    assert rows[2] == {"id": "14271691", "user": "user3", "status": "WA", "score": "3/18", "language": "C++17", "problem": "ndccard",
                       "time": "2026-12-24T17:30:16.175785+00:00", "runtime": "0.07s", "memory": "892.00 KB"}


def test_my_submissions_of_one_problem(html, fake):
    rows, has_next = my_submissions(fake({**USER, "/problem/abc/submissions/me/": html("submissions.html")}), "abc")
    assert len(rows) == 3 and not has_next


def test_problem_submissions_need_no_login(html, fake, monkeypatch):
    s = fake({"/problem/abc/submissions/": html("submissions.html")})
    assert [r["user"] for r in problem_submissions(s, "abc")[0]] == ["user1", "user2", "user3"]
    monkeypatch.setattr(server, "make_session", lambda login=True: s if not login else pytest.fail("không cần cookie"))
    assert "14271692 | user2 | AC" in server.vnoi_problem_submissions("abc")


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="Windows không đổi múi giờ theo biến TZ được")
def test_time_is_shown_like_the_result_page(monkeypatch):
    monkeypatch.setenv("TZ", "Asia/Ho_Chi_Minh")
    time.tzset()
    try:
        assert local_time("2026-12-24T17:30:16.175785+00:00") == "2026-12-25 00:30:16"
    finally:
        monkeypatch.undo()
        time.tzset()


def test_filters_and_paging(html, fake):
    listing = html("submissions.html") + html("submissions_filter.html")
    s = fake({**USER, "/submissions/user/me/": listing, "/submissions/user/me/2": listing})
    rows, has_next = my_submissions(s, status="wa", language="C++17", page=2)
    assert len(rows) == 3 and has_next
    assert s.gets[-1] == "/submissions/user/me/2" and s.params[-1] == {"status": "WA", "language": "CPP17"}
    with pytest.raises(VnoiError, match="Không có verdict 'SAI'.*PAC"):
        my_submissions(s, status="SAI")


@pytest.mark.parametrize("name, key", [("cpp17", "CPP17"), ("c++20", "CPP20"), ("python3", "PY3"), ("PY3", "PY3"),
                                       ("pypy", "PYPY3"), ("java", "JAVA"), ("c", "C"), ("rust", "RUST")])
def test_language_key(html, name, key):
    assert language_key(html("submissions_filter.html"), name) == key


def test_language_key_unknown(html):
    with pytest.raises(VnoiError, match="Pascal"):
        language_key(html("submissions_filter.html"), "brainf")


def test_last_page():
    assert not has_next_page('<ul class="pagination"><li><a href="1">1</a></li><li class="disabled-page"><span>»</span></li></ul>')
    assert not has_next_page("<p>ít bài, không có thanh phân trang</p>")


def test_my_submissions_tool_says_when_there_is_more(html, fake, monkeypatch):
    s = fake({**USER, "/submissions/user/me/": html("submissions.html") + html("submissions_filter.html")})
    monkeypatch.setattr(server, "make_session", lambda **kw: s)
    assert "còn 2 bài nữa" in server.vnoi_my_submissions(limit=1)
    assert "page=2" in server.vnoi_my_submissions()


class RawSession:
    """Trả về Response thật của requests, header giống VNOJ: text/plain, không ghi bảng mã"""
    def __init__(self, source, others=None):
        self.source, self.others = source, others

    def get(self, url, **kwargs):
        if not url.endswith("/raw"):
            return self.others.get(url, **kwargs)
        r = requests.Response()
        r.status_code, r.url, r._content = 200, url, self.source.encode()
        r.headers["Content-Type"] = "text/plain"
        r.encoding = requests.utils.get_encoding_from_headers(r.headers)
        return r


VIETNAMESE = "// lời giải tham lam\nint main(){}\n"


def test_vietnamese_source():
    assert raw_source(RawSession(VIETNAMESE), "1") == VIETNAMESE


def test_lost_submission_with_vietnamese_comment_is_found(fake):
    row = ('<select id="language"><option value="CPP17">C++17</option></select>'
           '<div class="submission-row" id="777"><span data-iso="2026-12-24T17:30:16+00:00"></span></div>')
    s = RawSession(VIETNAMESE, fake({**USER, "/problem/abc/submissions/me/": row}))
    assert find_lost_submission(s, "abc", VIETNAMESE, "C++17", since=0) == "777"


def test_source_errors(fake):
    with pytest.raises(VnoiError, match="không được xem code"):
        raw_source(fake({"/src/5/raw": (404, "")}), "5")
    with pytest.raises(VnoiError, match="HTTP 500"):
        raw_source(fake({"/src/5/raw": (500, "")}), "5")
    with pytest.raises(VnoiError, match="phải là số"):
        raw_source(fake(), "5/../6")
