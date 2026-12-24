import pytest

import vnoi_session
from vnoi_read_problem import list_problems, search_problems
from pages import contest_page
from vnoi_read_statement import get_editorial, get_problem, get_time_limit, parse_problem
from vnoi_session import LOGIN_ERROR, VnoiError, current_user, fetch, make_session, url_for


def statement(body):
    return parse_problem('<div class="problem-title"><h2>T</h2></div>'
                         f'<div class="content-description"><div>{body}</div></div>', "x")


def test_statement_keeps_every_heading_image_and_math(html):
    md = parse_problem(html("problem.html"), "voi23_sdev")
    assert "- Time limit: 2.5s" in md and "- Input: SDEV.INP" in md
    for heading in ("#### Dữ liệu", "##### Input", "##### Output", "##### Giải thích"):
        assert heading in md
    assert "![](https://oj.vnoi.info/martor/59c8cb48" in md
    assert r"~(L_i < R_i \le 5 \times 10^7; B_i < T_i \le 5 \times 10^7)~" in md
    assert "```\n2 10\n1 2 3 4\n2 1 4 3\n```" in md


def test_statement_sample_inside_table_keeps_line_breaks():
    md = statement("<table><tr><th>In</th><th>Out</th></tr>"
                   "<tr><td><pre>1<br>2<br>3</pre></td><td><pre>4\n5\n</pre></td></tr></table>")
    assert "| 1<br>2<br>3 | 4<br>5 |" in md


def test_statement_nested_list_and_pdf():
    assert "- a\n  - b" in statement("<ul><li>a<ul><li>b</li></ul></li></ul>")
    assert "https://oj.vnoi.info/pdf/x.pdf" in statement('<object data="/pdf/x.pdf" type="application/pdf"></object>')


def test_statement_warns_only_while_competing(html, fake, monkeypatch):
    def read(status):
        page = html("problem.html") + '<div id="contest-info"><a href="/contest/cup">C</a></div>'
        return get_problem(fake({"/problem/x": page, "/contest/cup": contest_page(status)}), "x")
    assert read("You have 1:00 remaining.").startswith("⚠ Tài khoản đang thi trong contest cup")
    assert read("Spectating, contest ends in 1:00.").startswith("# VOI 23")
    monkeypatch.setenv("VNOI_ALLOW_CONTEST", "cup")
    assert read("You have 1:00 remaining.").startswith("# VOI 23")


def test_editorial(html, fake):
    text = get_editorial(fake({"/problem/x/editorial": html("editorial.html")}), "x")
    assert "KHÔNG nộp code chép từ đây" in text and "Remember to use" not in text
    assert "duyệt tất cả các xâu con độ dài ~3~" in text and "using namespace std;" in text


def test_time_limit(html, fake):
    assert get_time_limit(fake({"/problem/x": html("problem.html")}), "x") == 2.5


def test_contest_problems(html, fake):
    problems = list_problems(fake({"/contest/c": html("contest.html")}), "c")
    assert problems[0] == {"code": "vnoicup25_r1_a", "name": "Upin and Ipin", "time_limit": "1.0",
                           "memory_limit": "256M", "points": "500"}
    assert problems[2]["time_limit"] == "1.5"


def test_contest_problems_logged_in_icpc(fake):
    """Đăng nhập: thêm cột ✓ có link submissions. ICPC: không có cột Points."""
    page = """<div class="contest-problems"><table><thead><tr><th>#</th><th><i></i></th><th>Problem</th>
      <th>Time limit</th><th>Memory limit</th></tr></thead><tbody><tr><td>A</td>
      <td><a href="/problem/aa/submissions/me/"><i></i></a></td><td><a href="/problem/aa">Bài A</a></td>
      <td>2.0</td><td>512M</td></tr></tbody></table></div>"""
    assert list_problems(fake({"/contest/c": page}), "c") == [
        {"code": "aa", "name": "Bài A", "time_limit": "2.0", "memory_limit": "512M", "points": "?"}]


def test_search(html, fake):
    found = search_problems(fake({"/problems/": html("search.html")}), "lis")
    assert found[0] == {"code": "vr_counting_double_lis", "name": "Dãy Tăng Kép", "category": "Chưa phân loại",
                        "points": "0.01", "ac_rate": "29.5%", "solved": "29"}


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
        vnoi_session.ENV_FILE.write_text(f"VNOI_SESSION={value}\n")
        assert make_session().cookies.get("sessionid") == value


def test_every_request_has_timeout(monkeypatch):
    seen = {}
    monkeypatch.setattr("requests.sessions.Session.request", lambda self, m, u, **kw: seen.update(kw))
    make_session(login=False).get("https://oj.vnoi.info/")
    assert seen["timeout"] == vnoi_session.TIMEOUT
