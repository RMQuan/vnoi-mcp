from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pypdfium2
import pytest
import requests

from pdf_maker import W, line, paragraph, pdf, table, text
from vnoi_mcp.pdf import layout, statement
from vnoi_mcp.pdf.layout import Table, read_pages
from vnoi_mcp.pdf.statement import read_statement
from vnoi_mcp.problems.page import download
from vnoi_mcp.problems.samples import get_samples
from vnoi_mcp.problems.statement import get_problem
from vnoi_mcp.session import VnoiError, session_with


FILLER = paragraph(800, "This statement has enough words to be told apart from a scanned page.", "It goes on for one more line.")
HEAD = [["Sample Input"], ["Sample Output"]]


def lines(*ops):
    return [block.text for block in read_pages(pdf(ops))[0] if not isinstance(block, Table)]


def read(*pages, title="Contest - Test", code="x_test"):
    return read_statement(pdf(*pages), title, code)


# ---- dòng chữ và công thức

def test_exponents_and_indices_are_not_flattened():
    after = lambda words: 50 + W * 10 * len(words)
    got = lines(text(50, 700, "n < 10"), text(after("n < 10"), 704, "18", 6), text(after("n < 10") + 8, 700, ", m"),
                text(50, 680, "a"), text(56, 678, "i", 6), text(56, 684, "2", 6), text(64, 680, "+ 1"))
    assert got == ["n < 10^{18}, m", "a_i^2 + 1"]


def test_spaces_come_from_positions():
    # Mỗi số là một lệnh vẽ riêng, không có dấu cách nào trong file
    assert lines([text(50 + 12 * i, 700, d) for i, d in enumerate("411622")]) == ["4 1 1 6 2 2"]


def test_fractions_and_roots():
    # (n+1)/2 nằm giữa dòng, rồi căn của x+1
    assert lines(text(50, 700, "k ="), text(74, 706, "n+1", 7), line(74, 703, 86.6, 703), text(78.2, 696, "2", 7), text(92, 700, "m")) \
        == ["k = ((n+1)/2) m"]
    assert lines(text(50, 700, "\xd6", font="S"), line(55.5, 709, 75, 709), text(56, 700, "x+1"), text(80, 700, "y")) == ["√(x+1) y"]


def test_other_rules_are_not_fractions():
    addition = [text(56, 724, "321"), text(50, 712, "+456"), line(50, 709, 74, 709), text(56, 698, "777")]
    assert lines(addition) == ["321", "+456", "777"]
    underlined = [text(50, 712, "see note here"), line(74, 710, 98, 710), text(50, 700, "and go on now")]
    assert lines(underlined) == ["see note here", "and go on now"]


def test_raw_codes_of_tex_symbol_fonts():
    assert lines(text(50, 700, "x"), text(60, 700, "2", font="T"), text(70, 700, "fSg", font="T"), text(100, 700, "2")) == ["x ∈ {S} 2"]
    assert lines(text(50, 700, "a"), text(60, 700, "6", font="T"), text(60.5, 700, "= b")) == ["a ≠ b"]


@pytest.mark.parametrize("small, expected", [
    (("!", "0"), ["a_�,a_�"]),               # "0" trông như thật nhưng cùng nhóm với "!" nên không tin được
    (("1", "0"), ["a_1,a_0"])])
def test_renumbered_word_math_is_not_trusted(small, expected):
    ops = [op for i, c in enumerate(small) for op in (
        text(50 + 24 * i, 700, "a", font="M"), text(56 + 24 * i, 698, c, 6, "M"), text(60 + 24 * i, 700, "," if i == 0 else ""))]
    assert [words.replace(" ", "") for words in lines(*ops)] == expected


def test_glyphs_without_a_known_character_are_marked():
    got = read([FILLER, text(50, 700, "Let"), text(74, 700, "abc", font="X"), text(98, 700, "be"),
                text(50, 680, "x"), text(56, 678, "#", 6, "M"), text(70, 680, "n! 100%")])
    assert "Let � be" in got.markdown
    assert "x_�" in got.markdown and "n! 100%" in got.markdown                  # font thường thì ! và % là thật
    assert any("ĐỪNG ĐOÁN" in note for note in got.notes)
    assert read(FILLER).notes == []


# ---- bảng và ví dụ

def test_samples_from_a_table():
    grid, _ = table(700, [HEAD, [["3 7", "1"], ["6"]], [["\x971"], ["7482"]]])
    got = read([FILLER, grid])
    assert got.samples == [{"input": "3 7\n1\n", "output": "6\n"}, {"input": "—1\n", "output": "7482\n"}]
    assert "**Ví dụ 1, input:**\n```\n3 7\n1\n```" in got.markdown and got.notes == []


def test_half_a_sample_is_shown_but_not_numbered():
    grid, _ = table(700, [HEAD, [["1"], [""]], [["2"], ["3"]]])
    got = read([FILLER, grid])
    assert got.samples == [{"input": "2\n", "output": "3\n"}] and any("không tách được chắc chắn" in note for note in got.notes)
    assert "**Ví dụ bị thiếu một nửa, input:**\n```\n1\n```\n\n**Ví dụ 1, input:**\n```\n2\n```" in got.markdown


def test_samples_with_the_heading_above_the_frame():
    grid, _ = table(700, [[["5"], ["YES"]]])
    got = read([FILLER, text(54, 704, "Sample Input 1"), text(254, 704, "Sample Output 1"), grid])
    assert got.samples == [{"input": "5\n", "output": "YES\n"}] and "Sample Input 1" not in got.markdown


@pytest.mark.parametrize("left, right, found", [
    ("Input", "Output", True), ("standard input", "standard output", True), ("stdin", "stdout", True), ("OR.INP", "OR.OUT", True),
    ("Dữ liệu vào", "Dữ liệu ra", True), ("Đầu vào", "Đầu ra", True),
    ("Dữ liệu vào", "Kết quả ra", True), ("Sample Input #2", "Sample Output #2", True), ("Ví dụ input:", "Ví dụ output:", True),
    ("File dữ liệu vào", "File kết quả", False), ("Output", "Input format", False), ("Inputs", "Outputs", False)])
def test_sample_headings(left, right, found):
    cells = [layout.Cell(0, 1, [layout.Line(words, 0, 10, 1)]) for words in (left, right)]
    assert statement._sample_columns(cells) == ((0, 1) if found else None)


def test_other_tables_stay_tables():
    grid, _ = table(700, [[["Subtask"], ["Limit"]], [["1"], ["n|m", "small"]], [["2"], [""]]])
    got = read([FILLER, grid])
    assert got.samples == [] and "| Subtask | Limit |\n| --- | --- |\n| 1 | n\\|m<br>small |\n| 2 |  |" in got.markdown


def test_long_sample_lines_are_flagged():
    grid, _ = table(700, [HEAD, [["1" * 32, "2"], ["6"]]])
    assert any("ngắt thành hai" in note for note in read([FILLER, grid]).notes)


@pytest.mark.parametrize("rest, samples, unsure", [
    ([["2", "3"], [""]], [{"input": "1\n2\n3\n", "output": "9\n"}], False),             # phần còn lại của input
    ([["2"], ["8"]], [{"input": "1\n", "output": "9\n"}, {"input": "2\n", "output": "8\n"}], True)])
def test_table_cut_by_a_page_break(rest, samples, unsure):
    header = [text(50, 820, "My contest")]
    first, _ = table(100, [HEAD, [["1"], ["9"]]])
    second, _ = table(800, [rest])
    got = read([header, FILLER, first, text(50, 20, "Page 1")], [header, second, text(50, 20, "Page 2")])
    assert got.samples == samples and any("không tách được chắc chắn" in note for note in got.notes) == unsure


def test_tables_with_text_between_them_are_not_joined():
    first, _ = table(100, [HEAD, [["1"], ["9"]]])
    second, _ = table(700, [[["2"], [""]]])
    assert read([FILLER, first], [paragraph(800, "Score by subtask"), second]).samples == [{"input": "1\n", "output": "9\n"}]


# ---- file gồm nhiều bài

def contest_file():
    one, _ = table(600, [HEAD, [["1"], ["one"]]])
    two, _ = table(200, [HEAD, [["2"], ["two"]]])
    return pdf([paragraph(780, "Problem 1. Apple . . . . 2", "Problem 2. Pear tree . . . . 3"), FILLER],
               [text(50, 700, "Problem 1. Apple"), text(50, 680, "Eat it."), one,
                text(50, 400, "Problem 2. Pear tree"), text(50, 380, "Climb it."), two])


def test_only_the_wanted_problem_is_returned():
    got = read_statement(contest_file(), "Olympic - Pear Tree", "olp_x")
    assert got.samples == [{"input": "2\n", "output": "two\n"}]
    assert "Climb it." in got.markdown and "Eat it." not in got.markdown and "chỉ trích phần" in got.notes[0]


def test_samples_are_withheld_when_the_problem_is_unknown():
    got = read_statement(contest_file(), "Olympic - Banana", "olp_x")
    assert got.samples == [] and "Eat it." in got.markdown and "Climb it." in got.markdown
    assert "không chắc" in got.notes[0]


# ---- file không đọc được

def test_unreadable_files():
    with pytest.raises(VnoiError, match="scan"):
        read([line(50, 700, 90, 700)])
    with pytest.raises(VnoiError, match="hỏng"):
        read_pages(b"%PDF-1.4 rac")
    with pytest.raises(VnoiError, match="giới hạn"):
        read_pages(pdf(*[[FILLER]] * (layout.MAX_PAGES + 1)))
    assert any("Trang 2" in note for note in read([FILLER, paragraph(700, "x" * 80, "y" * 80)], []).notes)


def test_too_many_characters_on_a_page(monkeypatch):
    monkeypatch.setattr(layout, "MAX_CHARS", 50)
    with pytest.raises(VnoiError, match="quá giới hạn"):
        read([FILLER])


def test_pdfium_is_only_used_under_the_lock(monkeypatch):
    real = pypdfium2.PdfDocument              # PDFium không chịu được nhiều luồng cùng lúc, có thể làm sập cả server

    def guarded(data):
        assert layout._pdfium_lock.locked()
        return real(data)
    monkeypatch.setattr(pypdfium2, "PdfDocument", guarded)
    assert read([FILLER]).notes == []
    assert not layout._pdfium_lock.locked()


def test_parallel_reads():
    data = contest_file()
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: read_statement(data, "Olympic - Pear Tree", "olp_x").samples, range(60)))
    assert results == [[{"input": "2\n", "output": "two\n"}]] * 60


# ---- tải file

PAGE = ('<div class="problem-title"><h2>Contest - Test</h2></div><div class="content-description">'
        '<object data="{}" type="application/pdf"></object></div>')


@pytest.fixture
def web(monkeypatch):
    """Thay phần gửi của requests: trả về (status, header, nội dung) theo URL và ghi lại các request đã gửi"""
    replies, sent = {}, []

    def send(self, request, **kwargs):
        sent.append(request)
        reply = replies[request.url]
        if isinstance(reply, Exception):
            raise reply
        r = requests.Response()
        r.status_code, headers, content = reply
        r.raw = BytesIO(content)
        r.headers.update(headers)
        r.url, r.request = request.url, request
        return r
    monkeypatch.setattr("requests.sessions.Session.send", send)
    return replies, sent


def test_cookie_stays_on_vnoi_and_the_clock_too(web):
    replies, sent = web
    replies["https://vnoi-admin.github.io/a.pdf"] = (200, {"Date": "Mon, 01 Jan 2001 00:00:00 GMT"}, b"A")
    replies["https://oj.vnoi.info/pdf/b.pdf"] = (200, {}, b"B")
    s = session_with("SECRETSECRET")
    assert download(s, "https://vnoi-admin.github.io/a.pdf") == b"A" and "Cookie" not in sent[0].headers
    assert s.clock_skew == 0.0
    assert download(s, "https://oj.vnoi.info/pdf/b.pdf") == b"B" and "SECRETSECRET" in sent[1].headers["Cookie"]


@pytest.mark.parametrize("url", ["http://127.0.0.1/x.pdf", "https://oj.vnoi.info.evil.com/x.pdf", "file:///etc/passwd",
                                 "http://oj.vnoi.info/x.pdf", "https://vnoi-admin.github.io@evil.com/x.pdf"])
def test_only_vnoi_hosts_are_contacted(web, url):
    with pytest.raises(VnoiError, match="nằm ngoài"):
        download(session_with(""), url)
    assert web[1] == []


def test_download_limits(web):
    url = "https://oj.vnoi.info/x.pdf"
    for reply, message in (((200, {}, b"x" * 11), "lớn hơn"), ((404, {}, b""), "HTTP 404")):
        web[0][url] = reply
        with pytest.raises(VnoiError, match=message):
            download(session_with(""), url, limit=10)


def test_get_problem_and_samples_read_the_pdf(web, tmp_path):
    grid, _ = table(700, [HEAD, [["1  2"], ["3"]]])
    web[0]["https://oj.vnoi.info/problem/x"] = (200, {}, PAGE.format("https://vnoi-admin.github.io/x.pdf").encode())
    web[0]["https://vnoi-admin.github.io/x.pdf"] = (200, {}, pdf([FILLER, grid]))
    s = session_with("")
    md = get_problem(s, "x")
    assert "**Đề ở dạng PDF:** https://vnoi-admin.github.io/x.pdf" in md and "enough words" in md and "10^9 là số mũ" in md
    out = get_samples(s, "x", str(tmp_path))
    assert "Ví dụ tách từ PDF" in out and (tmp_path / "x_1.in").read_bytes() == b"1 2\n"


@pytest.mark.parametrize("reply, reason", [
    ((200, {}, pdf([line(50, 700, 90, 700)])), "bản scan"), ((500, {}, b""), "HTTP 500"),
    (requests.ConnectionError("x"), "Không tải được"), ((200, {}, None), "không hiểu cấu trúc")])
def test_a_bad_pdf_still_returns_the_rest(web, monkeypatch, reply, reason):
    if reply == (200, {}, None):              # lỗi lạ trong lúc phân tích file
        reply = (200, {}, b"x")
        monkeypatch.setattr("vnoi_mcp.problems.page.read_statement", lambda *a: [][0])
    web[0]["https://oj.vnoi.info/problem/x"] = (200, {}, PAGE.format("/x.pdf").encode())
    web[0]["https://oj.vnoi.info/x.pdf"] = reply
    md = get_problem(session_with(""), "x")
    assert "**Đề ở dạng PDF:** https://oj.vnoi.info/x.pdf" in md and "\n\n⚠ Không " in md and reason in md
    with pytest.raises((VnoiError, requests.RequestException)):
        get_samples(session_with(""), "x")
