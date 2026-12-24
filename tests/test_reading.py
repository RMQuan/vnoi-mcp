from types import SimpleNamespace

import pytest
import requests
from bs4 import BeautifulSoup

import server
import vnoi_session
from vnoi_read_problem import list_problems, search_problems
from pages import contest_page
from vnoi_read_statement import get_editorial, get_problem, get_samples, get_time_limit, parse_problem, parse_samples
from vnoi_session import LOGIN_ERROR, VnoiError, current_user, fetch, make_session, session_with, url_for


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


REPLY = SimpleNamespace(headers={})
REAL_SEND = requests.Session.send


def test_every_request_has_timeout(monkeypatch):
    seen = {}
    monkeypatch.setattr("requests.sessions.Session.request", lambda self, m, u, **kw: seen.update(kw) or REPLY)
    make_session(login=False).get("https://oj.vnoi.info/")
    assert seen["timeout"] == vnoi_session.TIMEOUT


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


# ---- đề PDF

PDF = ('<div class="problem-title"><h2>T</h2></div><div class="problem-info-entry"><span class="pi-name">Time limit:</span>'
       '<span class="pi-value">2.0s</span></div><div class="content-description screen"><iframe></iframe>'
       '<p>Tải đề <a href="/x.pdf">ở đây</a></p><object data="/x.pdf" type="application/pdf"></object>'
       '<p>Đọc từ stdin.</p><hr><a class="button clarify" href="/problem/x/tickets/new">Request clarification</a>'
       '<div class="clarifications-area">Thông báo</div></div>')


def test_pdf_statement(fake):
    md = parse_problem(PDF, "x")
    assert "**Đề ở dạng PDF:** https://oj.vnoi.info/x.pdf" in md and "Đọc từ stdin." in md
    assert "Request clarification" not in md and "Thông báo" in md
    assert get_time_limit(fake({"/problem/x": PDF}), "x") == 2.0
    with pytest.raises(VnoiError, match="dạng PDF"):
        get_samples(fake({"/problem/x": PDF}), "x")
    with pytest.raises(VnoiError, match="Không đọc được đề bài"):
        parse_problem('<div class="problem-title"><h2>T</h2></div><div class="content-description"><hr></div>', "x")


# ---- ví dụ

def samples(body):
    return parse_samples(BeautifulSoup(f"<div>{body}</div>", "html.parser").div)


def test_samples_both_layouts():
    flat = ("<h4>Input</h4><pre>n a b</pre><h4>Sample Input 1</h4><pre><code>1 2 \n\n3\n</code></pre>"
            "<h4>Sample Output 1</h4><pre>6\n</pre><h4>Notes</h4><pre>1+2</pre>"
            "<h4>Sample Input 2</h4><pre>4<br>5</pre><h4>Sample Output 2</h4><pre>9</pre>")
    assert samples(flat) == ([{"input": "1 2 \n\n3\n", "output": "6\n"}, {"input": "4\n5", "output": "9"}], False)
    nested = ("<h4>Ví dụ</h4><h5>Input</h5><pre>1</pre><h5>Output</h5><pre>2</pre><h5>Giải thích</h5><pre>x</pre>")
    assert samples(nested) == ([{"input": "1", "output": "2"}], False)
    assert samples("<h4>Input</h4><pre>n</pre>") == ([], False)


@pytest.mark.parametrize("body", [
    "<h4>Sample Input</h4><pre>1</pre>",
    "<h4>Sample Output</h4><pre>1</pre>",
    "<h4>Sample Input</h4><pre>1</pre><pre>2</pre><h4>Sample Output</h4><pre>3</pre>"])
def test_samples_that_do_not_pair_up_are_flagged(body):
    assert samples(body)[1]


def test_get_samples_saves_exact_files(fake, html, tmp_path):
    s = fake({"/problem/voi23_sdev": html("problem.html")})
    out = get_samples(s, "voi23_sdev")
    assert out.startswith("1 ví dụ của bài voi23_sdev. Bài đọc từ SDEV.INP") and "```\n2 10\n1 2 3 4\n2 1 4 3\n```" in out
    for _ in range(2):                        # gọi lại thì không sao vì nội dung y hệt
        assert str(tmp_path / "voi23_sdev_1.in") in get_samples(s, "voi23_sdev", str(tmp_path))
    assert (tmp_path / "voi23_sdev_1.in").read_bytes() == b"2 10\n1 2 3 4\n2 1 4 3\n"
    assert (tmp_path / "voi23_sdev_1.out").read_bytes() == b"6\n"
    (tmp_path / "voi23_sdev_1.out").write_text("cua toi")
    with pytest.raises(VnoiError, match="không ghi đè"):
        get_samples(s, "voi23_sdev", str(tmp_path))
    assert (tmp_path / "voi23_sdev_1.out").read_text() == "cua toi"
    with pytest.raises(VnoiError, match="save_dir"):
        get_samples(s, "voi23_sdev", "tuong/doi")
