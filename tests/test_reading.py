from types import SimpleNamespace

import pytest
import requests
from bs4 import BeautifulSoup

from vnoi_mcp import server
from vnoi_mcp import session as vnoi_session
from vnoi_mcp.read_problem import list_contests, list_problems, search_problems
from pages import contest_page
from vnoi_mcp.read_statement import get_editorial, get_problem, get_samples, get_time_limits, parse_problem, parse_samples
from vnoi_mcp.session import LOGIN_ERROR, VnoiError, current_user, fetch, make_session, session_with, url_for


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
    page = html("problem.html")
    assert get_time_limits(fake({"/problem/x": page}), "x") == {"": 2.5}
    # Chữ trong thân đề do người khác viết, không được lẫn vào giới hạn thật
    fake_limit = page.replace('<div class="content-description', '<p>- Time limit: 99s</p><div class="content-description')
    assert fake_limit != page and get_time_limits(fake({"/problem/x": fake_limit}), "x") == {"": 2.5}


def test_language_limits_and_attempts_left(html):
    def limits(cls, value):
        return (f'<div class="problem-lang-limits"><div class="lang-limit"><span class="lang-name">Python 3</span> '
                f'<span class="{cls}">{value}</span></div></div>')
    page = html("problem.html").replace("2.5s</span>\n</div>", "2.5s</span>\n</div>" + limits("lang-tl", "10.0s"))
    page = page.replace("512M</span>\n</div>", "512M</span>\n</div>" + limits("lang-ml", "1G"))
    page = page.replace("<body>", '<body><div class="submissions-left">\n 3 submissions left\n</div>')
    text = parse_problem(page, "x")
    assert "- Time limit: 2.5s\n- Time limit (Python 3): 10.0s\n- Memory limit: 512M\n- Memory limit (Python 3): 1G\n" in text
    assert "- Contest: 3 submissions left" in text and "submissions left" not in parse_problem(html("problem.html"), "x")


def test_contest_problems(html, fake):
    problems, notices = list_problems(fake({"/contest/c": html("contest.html")}), "c")
    assert problems[0] == {"label": "1", "code": "vnoicup25_r1_a", "name": "Upin and Ipin", "time_limit": "1.0",
                           "memory_limit": "256M", "points": "500", "progress": None, "editorial": True}
    assert notices == []
    assert problems[2]["time_limit"] == "1.5"


def test_contest_problems_logged_in_icpc(fake):
    """Đăng nhập: thêm cột ✓ có link submissions. ICPC: không có cột Points."""
    assert list_problems(fake({"/contest/c": ICPC}), "c")[0][0] == {
        "label": "A", "code": "aa", "name": "Bài aa", "time_limit": "2.0", "memory_limit": "512M", "points": None,
        "progress": "đã AC", "editorial": False}


def _row(label, code, icon):
    return (f'<tr><td>{label}</td><td><a href="/problem/{code}/submissions/me/"><i class="{icon}"></i></a></td>'
            f'<td><a href="/problem/{code}">Bài {code}</a></td><td>2.0</td><td>512M</td></tr>')


# Dựng theo templates/contest/contest.html của VNOJ
ICPC = ('<div class="contest-problems"><table><thead><tr><th>#</th><th><i class="fa fa-check"></i></th><th>Problem</th>'
        '<th>Time limit</th><th>Memory limit</th></tr></thead><tbody>'
        + _row("A", "aa", "solved-problem-color fa fa-check-circle") + _row("B", "bb", "attempted-problem-color fa fa-lock")
        + _row("C", "cc", "unsolved-problem-color fa fa-lock") + "</tbody></table></div>")
NOTICE = ('<div class="contest-clartifications"><table id="contest-clartifications"><thead><tr><th>When</th><th>Problem</th>'
          '<th>Description</th></tr></thead><tbody><tr><td>Dec. 26, 2026, 9:05</td><td><a href="/problem/bb">Bài bb</a></td>'
          '<td><p>Giới hạn đúng là ~n \\le 10^5~, xem <a href="/post/1">ở đây</a></p></td></tr>'
          '<tr><td colspan="3">dòng lạ</td></tr></tbody></table></div>')


def test_contest_progress_and_notices(html, fake, monkeypatch):
    s = fake({"/contest/c": ICPC + NOTICE, "/contest/old": html("contest.html")})
    monkeypatch.setattr(server, "make_session", lambda **kwargs: s)
    text = server.vnoi_list_problems("c")
    assert text.startswith("[Nội dung lấy từ VNOI") and text.split("\n\n", 1)[1].splitlines() == [
        "A | aa | Bài aa | 2.0s | 512M | đã AC", "B | bb | Bài bb | 2.0s | 512M | đã nộp, chưa AC",
        "C | cc | Bài cc | 2.0s | 512M | chưa nộp", "", "Thông báo của ban tổ chức:",
        "- Dec. 26, 2026, 9:05 | Bài bb | Giới hạn đúng là ~n \\le 10^5~, xem [ở đây](https://oj.vnoi.info/post/1)"]
    assert len(s.gets) == 1
    assert server.vnoi_list_problems("old").splitlines()[0] == (
        "1 | vnoicup25_r1_a | Upin and Ipin | 1.0s | 256M | 500đ | có lời giải")


def test_search(html, fake):
    s = fake({"/problems/": html("search.html")})
    found, more, filters = search_problems(s, "lis")
    # Dạng bài là gợi ý lời giải nên không trả về khi người dùng không lọc theo dạng, dù trang có hiện
    assert found[0] == {"code": "vr_counting_double_lis", "name": "Dãy Tăng Kép", "category": "Chưa phân loại", "types": [],
                        "points": "0.01", "ac_rate": "29.5%", "solved": "29", "editorial": True}
    assert found[1]["editorial"] is False and not more and filters == []
    assert s.params == [{"search": "lis", "page": 1}]


FILTERS = """<select name="category"><option value="" selected>All</option><option disabled>---</option>
  <option value="4">ICPC</option><option value="25">Olympic 30/4</option><option value="12">Olympic chuyên KHTN</option></select>
  <select name="type" multiple><option value="15">Bao lồi</option><option value="80">Quy hoạch động bao lồi</option>
  <option value="24">Đường đi ngắn nhất - Dijkstra</option><option value="56">Đường đi ngắn nhất - Floyd</option></select>"""


def test_search_filters(html, fake):
    def params(**filters):
        s = fake({"/problems/": FILTERS + html("search.html")})
        rows, _, names = search_problems(s, **filters)
        return s.params[-1], names, rows
    sent, names, rows = params(topic="bao loi", category="icpc", min_points=0.1, max_points=1, has_editorial=True, sort="easiest")
    assert sent == {"search": "", "page": 1, "type": ["15"], "show_types": "1", "category": "4", "point_start": 0.1,
                    "point_end": 1, "has_public_editorial": "1", "order": "points"}
    assert names == ["dạng Bao lồi", "nguồn ICPC", "từ 0.1 điểm", "tới 1 điểm", "có lời giải"]
    assert rows[0]["types"] == ["Chưa phân loại"]
    # Gõ thiếu thì lấy mọi dạng khớp, và nói rõ đã lấy những dạng nào
    sent, names, _ = params(topic="ĐƯỜNG ĐI NGẮN NHẤT")
    assert sent["type"] == ["24", "56"] and names == ["dạng Đường đi ngắn nhất - Dijkstra hoặc Đường đi ngắn nhất - Floyd"]
    assert params(min_points=0)[0]["point_start"] == 0
    with pytest.raises(VnoiError, match="Không có dạng bài 'xyz'. Các lựa chọn: Bao lồi; "):
        params(topic="xyz")
    with pytest.raises(VnoiError, match="Không có dạng bài"):
        params(topic="???")                   # không còn chữ nào để so, đừng coi là khớp tất cả
    with pytest.raises(VnoiError, match="khớp nhiều mục, hãy chọn một: Olympic 30/4; Olympic chuyên KHTN"):
        params(category="olympic")
    with pytest.raises(VnoiError, match="Không đọc được ô lọc"):
        search_problems(fake({"/problems/": html("search.html")}), topic="bao lồi")


def test_search_unsolved_needs_a_live_login(html, fake):
    """VNOI bỏ qua bộ lọc này khi hết phiên đăng nhập, kết quả sẽ sai mà không ai biết"""
    menu = '<span id="user-links"><a href="/accounts/login/?next=/">Log in</a></span>'
    s = fake({"/problems/": html("search.html")})
    assert search_problems(s, unsolved=True)[2] == ["bạn chưa AC"] and s.params[-1]["hide_solved"] == "1"
    with pytest.raises(VnoiError, match="hết hạn"):
        search_problems(fake({"/problems/": menu + html("search.html")}), unsolved=True)
    assert "Chưa đăng nhập VNOI" in server.vnoi_search_problems(unsolved=True)


def test_search_output(html, fake, monkeypatch):
    pages = '<ul class="pagination"><li class="active-page"><a href="/problems/">1</a></li><li><a href="/problems/?page=2">»</a></li></ul>'
    s = fake({"/problems/": FILTERS + html("search.html") + pages})
    monkeypatch.setattr(server, "make_session", lambda login=True: s)
    out = server.vnoi_search_problems("lis", max_points=1)
    assert out.startswith("Lọc theo: từ khóa 'lis'; tới 1 điểm\nvr_counting_double_lis | Dãy Tăng Kép | Chưa phân loại | 0.01đ | "
                          "tỉ lệ AC 29.5% | 29 người AC | có lời giải\n")
    assert out.endswith("(Còn trang sau: page=2)")
    s.routes["/problems/"] = "<html></html>"
    assert server.vnoi_search_problems("zzz") == "Không tìm thấy bài nào (từ khóa 'zzz', trang 1)"


# ---- danh sách contest

def test_contest_list(html, fake, monkeypatch):
    s = fake({"/contests/": html("contests.html")})
    found, more = list_contests(s)
    assert more and [len(found[name]) for name in ("Bạn đang thi", "Đang diễn ra", "Sắp tới", "Đã kết thúc")] == [0, 2, 1, 2]
    assert found["Đang diễn ra"][0] == {
        "id": "vr_counting", "name": "VOI Revision - Counting", "start": "Dec 6, 2026, 20:00", "length": "25 days long",
        "countdown": "Ends in 6 days 19:23:20", "labels": [], "users": [513, 60]}
    # Contest có cửa sổ riêng cho từng người thì VNOI ghi cả giờ mở lẫn giờ đóng
    assert found["Sắp tới"][0]["start"] == "Jan 2, 2027, 8:00 - Jan 3, 2027, 8:00"
    assert found["Sắp tới"][0]["length"] == "3 hours window" and found["Sắp tới"][0]["labels"] == ["rated", "VNOI Cup"]
    assert found["Đã kết thúc"][0]["labels"] == ["ICPC"] and found["Đã kết thúc"][0]["countdown"] == ""
    monkeypatch.setattr(server, "make_session", lambda login=True: s)
    out = server.vnoi_list_contests()
    assert out.startswith("Đang diễn ra:\nvr_counting | VOI Revision - Counting | bắt đầu Dec 6, 2026, 20:00 | 25 days long | "
                          "Ends in 6 days 19:23:20 | 513 người thi, 60 thi ảo\n")
    assert "\n\nĐã kết thúc:\nicpc26_regional | " in out and out.endswith("(Còn contest cũ hơn: page=2)")


def test_contest_list_filters(html, fake):
    """VNOI chỉ lọc phần đã kết thúc, các phần khác tool phải tự lọc"""
    def ids(**filters):
        s = fake({"/contests/": html("contests.html")})
        found, _ = list_contests(s, **filters)
        return s.params[-1], [c["id"] for name in ("Đang diễn ra", "Sắp tới") for c in found[name]]
    assert ids(query="VR_") == ({"search": "VR_", "page": 1}, ["vr_counting", "vr_heuristic"])
    assert ids(query="heuristic")[1] == ["vr_heuristic"]
    assert ids(tag="vnoi cup") == ({"search": "", "page": 1, "tag": "3"}, ["cup27"])
    assert ids(page=2)[1] == []
    with pytest.raises(VnoiError, match="Không có nhãn contest"):
        ids(tag="abc")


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


REPLY = SimpleNamespace(headers={}, url="https://oj.vnoi.info/")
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
    assert get_time_limits(fake({"/problem/x": PDF}), "x")[""] == 2.0
    with pytest.raises(VnoiError, match="Không đọc được đề bài"):
        parse_problem('<div class="problem-title"><h2>T</h2></div><div class="content-description"><hr></div>', "x")


@pytest.mark.parametrize("block, expected", [
    ("<p>Tính ~A+B~.</p>", "Tính ~A+B~."), ('<p><a href="/de.pdf">Đề</a></p>', "[Đề](https://oj.vnoi.info/de.pdf)"),
    ('<p><img src="/de.png"></p>', "https://oj.vnoi.info/de.png"), ("<div><p>Một.</p><p>Hai.</p></div>", "Một.\n\nHai.")])
@pytest.mark.parametrize("notice", ["", '<div class="clarifications-area">Thông báo</div>'])
def test_statement_with_a_single_block_has_no_wrapper(block, expected, notice):
    """VNOJ chỉ bọc đề trong <div> khi đề có từ hai khối trở lên"""
    def problem(body):
        return ('<div class="problem-title"><h2>T</h2></div><div class="content-description screen"><iframe id="raw_problem"></iframe>'
                f'{body}<hr><a class="button clarify" href="/t">Request clarification</a>{notice}</div>')
    md = parse_problem(problem(block), "x")
    assert expected in md and "Request clarification" not in md
    with pytest.raises(VnoiError, match="Không đọc được đề bài"):
        parse_problem(problem(""), "x")


def test_statement_hosted_elsewhere(fake):
    """Đề nhúng từ Google Drive: phải đưa link, không được báo nhầm là sai mã bài"""
    page = PDF.replace('<object data="/x.pdf" type="application/pdf"></object>',
                       '<iframe src="https://drive.google.com/file/d/abc/preview"></iframe>')
    md = get_problem(fake({"/problem/x": page}), "x")
    assert "- Time limit: 2.0s" in md and "hãy mở link:** https://drive.google.com/file/d/abc/preview" in md
    assert "Đọc từ stdin." in md and "Request clarification" not in md
    with pytest.raises(VnoiError, match="Không tách được ví dụ"):
        get_samples(fake({"/problem/x": page}), "x")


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
