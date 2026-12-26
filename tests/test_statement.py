import pytest

from pages import contest_page
from vnoi_mcp.problems.samples import get_samples
from vnoi_mcp.problems.statement import get_editorial, get_problem, get_time_limits, parse_problem
from vnoi_mcp.session import VnoiError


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
