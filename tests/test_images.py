import asyncio
import base64
import struct
import zlib

import pytest
import requests

from pages import contest_page
from pdf_maker import line, paragraph, pdf, text
from vnoi_mcp import server
from vnoi_mcp.pdf import render
from vnoi_mcp.pdf.render import draw_pages, parse_pages
from vnoi_mcp.pdf.statement import page_list, read_statement
from vnoi_mcp.problems.images import view_images
from vnoi_mcp.problems.statement import get_problem
from vnoi_mcp.session import VnoiError


FILLER = paragraph(800, "This statement has enough words to be told apart from a scanned page.", "It goes on for one more line.")
RED = "1 0 0 rg 0 742 100 100 re f"           # ô đỏ 100x100 ở góc trên bên trái trang 595x842
# Đề thi gồm hai bài: bài A ở trang 1-2, bài B ở trang 3
CONTEST = pdf([FILLER, text(50, 700, "Problem A. Apple")], [FILLER, text(50, 700, "x", font="X")],
              [FILLER, text(50, 700, "Problem B. Banana")])
PAGE = ('<div class="problem-title"><h2>Cup - {}</h2></div><div class="content-description">'
        '<object data="/x.pdf" type="application/pdf"></object></div>')


def decode(png):
    """(rộng, cao, có màu không, các hàng pixel). Đọc lại bằng code riêng để không tin vào chính hàm ghi."""
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    at, chunks = 8, {}
    while at < len(png):
        size, kind = struct.unpack(">I4s", png[at:at + 8])
        body = png[at + 8:at + 8 + size]
        assert struct.unpack(">I", png[at + 8 + size:at + 12 + size])[0] == zlib.crc32(kind + body)
        chunks[kind], at = body, at + 12 + size
    width, height, depth, color = struct.unpack(">IIBB", chunks[b"IHDR"][:10])
    assert (depth, color) in ((8, 2), (4, 0)) and chunks[b"IHDR"][10:] == b"\0\0\0" and b"IEND" in chunks
    size = 3 * width if color else (width + 1) // 2
    raw = zlib.decompress(chunks[b"IDAT"])
    assert len(raw) == height * (size + 1)
    return width, height, color == 2, [raw[i * (size + 1) + 1:(i + 1) * (size + 1)] for i in range(height)]


@pytest.fixture
def site(monkeypatch, fake):
    """Trang đề có file PDF cho trước. Trả về hàm tạo session giả."""
    def build(data, name="Apple", extra="", routes=None):
        monkeypatch.setattr("vnoi_mcp.problems.page.download", lambda s, url: data)
        s = fake({"/problem/cup_a": PAGE.format(name) + extra, "/problem/web": "<div class='content-description'><div>Đề</div></div>",
                  **(routes or {})})
        monkeypatch.setattr(server, "make_session", lambda login=True: s)
        return s
    return build


def test_a_page_keeps_its_colours():
    (number, png), = draw_pages(pdf([RED]), [1])
    width, height, colour, rows = decode(png)
    assert (number, width, height, colour) == (1, 1109, 1568, True)
    assert rows[50][3 * 50:3 * 51] == b"\xff\0\0" and rows[50][3 * 400:3 * 401] == b"\xff\xff\xff"
    assert rows[1500][3 * 50:3 * 51] == b"\xff\xff\xff"       # không bị lộn ngược


def test_a_heavy_page_becomes_gray_then_smaller(monkeypatch):
    data = pdf([RED, FILLER])
    colour = len(draw_pages(data, [1])[0][1])
    monkeypatch.setattr(render, "MAX_IMAGE", colour - 1)
    width, height, is_colour, rows = decode(draw_pages(data, [1])[0][1])
    assert (width, height, is_colour) == (1109, 1568, False)
    dark, white = rows[50][25], rows[50][200]                 # mỗi byte là hai pixel cùng mức
    assert white == 0xff and 0 < dark < 0xff and dark >> 4 == dark & 15
    monkeypatch.setattr(render, "MAX_IMAGE", 1)        # không thể nhẹ tới vậy: vẫn phải trả về ảnh nhỏ nhất
    assert decode(draw_pages(data, [1])[0][1])[1] == 800


def test_one_reply_stays_within_the_limits(monkeypatch):
    data = pdf(*[[FILLER]] * 7)
    assert [n for n, _ in draw_pages(data, [2, 3, 4, 5, 6, 7])] == [2, 3, 4, 5, 6]
    size = len(draw_pages(data, [1])[0][1])
    monkeypatch.setattr(render, "MAX_TOTAL", 2 * size)
    assert [n for n, _ in draw_pages(data, [1, 2, 3])] == [1, 2]
    monkeypatch.setattr(render, "MAX_TOTAL", 1)
    assert [n for n, _ in draw_pages(data, [3, 4])] == [3]    # luôn có ít nhất một trang, nếu không sẽ gọi mãi không xong


def test_page_numbers():
    assert parse_pages("2", 4) == [2] and parse_pages(" 1 - 3 ", 4) == [1, 2, 3] and parse_pages("3-4,1,3", 4) == [3, 4, 1]
    assert page_list([1, 2, 3, 5, 7, 8]) == "1-3,5,7-8" and page_list([4]) == "4"
    for bad in ("0", "5", "3-2", "1-5", "a", "1,", "-1", "1-", "²"):
        with pytest.raises(VnoiError, match='Chỉ có từ 1 tới 4, ví dụ hợp lệ: "1" hoặc "1-4"'):
            parse_pages(bad, 4)


def test_statement_says_which_pages_to_look_at(site):
    part = read_statement(CONTEST, "Cup - Apple", "cup_a")
    assert part.pages == [1, 2] and any('vnoi_view_images(pages="2")' in note for note in part.notes)
    other = read_statement(CONTEST, "Cup - Banana", "cup_b")
    assert other.pages == [3] and not any("ĐỪNG ĐOÁN" in note for note in other.notes)
    scan = read_statement(pdf([FILLER, paragraph(700, "More words here so that the average page is long enough." * 2)], [line(50, 700, 90, 700)]), "T", "t")
    assert any('Trang 2 không có chữ nào' in note and 'pages="2"' in note for note in scan.notes)
    assert "(bài này ở trang 1-2)" in get_problem(site(CONTEST), "cup_a")


def test_view_shows_only_the_pages_of_this_problem(site):
    intro, images = view_images(site(CONTEST), " cup_a ")
    assert intro == "Đề bài cup_a có 3 trang PDF. Dưới đây: trang 1, trang 2." and [name for name, *_ in images] == ["Trang 1", "Trang 2"]
    assert [name for name, *_ in view_images(site(CONTEST, "Banana"), "cup_a", "2-3")[1]] == ["Trang 2", "Trang 3"]


def test_view_a_scan(site):
    """Bản scan không có chữ nên không biết bài nằm ở trang nào: đưa lần lượt cả file"""
    data = pdf(*[[RED]] * 7)
    assert "bản scan" in get_problem(site(data), "cup_a") and "xem ảnh các trang bằng vnoi_view_images" in get_problem(site(data), "cup_a")
    intro, images = view_images(site(data), "cup_a")
    assert len(images) == 5 and "có 7 trang PDF" in intro and intro.endswith(' Chưa gửi hết, gọi tiếp với pages="6-7".')


def test_view_warns_while_competing(site):
    info = '<div id="contest-info"><a href="/contest/cup">C</a></div>'
    s = site(CONTEST, extra=info, routes={"/contest/cup": contest_page("You have 1:00 remaining.")})
    assert view_images(s, "cup_a")[0].startswith("⚠ Tài khoản đang thi trong contest cup")


def test_view_tool_reply(site):
    def call(**arguments):
        return asyncio.run(server.mcp.call_tool("vnoi_view_images", arguments))

    site(CONTEST)
    reply = call(problem_code="cup_a", pages="3")
    content = reply.content if hasattr(reply, "content") else reply
    assert [c.type for c in content] == ["text", "text", "image"] and content[0].text.startswith("[Nội dung lấy từ VNOI")
    assert content[1].text == "Trang 3:" and content[2].mime_type == "image/png"
    assert decode(base64.b64decode(content[2].data))[:2] == (1109, 1568)
    for arguments, message in (({"problem_code": "web"}, "không có hình nào"), ({"problem_code": "cup_a", "pages": "9"}, "từ 1 tới 3")):
        reply = call(**arguments)
        content = reply.content if hasattr(reply, "content") else reply
        assert len(content) == 1 and content[0].text.startswith("Lỗi: ") and message in content[0].text


PNG, JPEG = b"\x89PNG" + b"." * 20, b"\xff\xd8\xff" + b"." * 20


@pytest.fixture
def pictures(monkeypatch, fake):
    """Đề có các hình cho trước: tên file → nội dung, hoặc lỗi khi tải"""
    def build(files, document=None):
        def download(s, url, what="file PDF", limit=0):
            data = document if url.endswith("/x.pdf") else files[url.removeprefix("https://oj.vnoi.info/martor/")]
            if isinstance(data, Exception):
                raise data
            return data
        monkeypatch.setattr("vnoi_mcp.problems.page.download", download)
        monkeypatch.setattr("vnoi_mcp.problems.images.download", download)
        images = "".join(f'<p><img src="/martor/{name}"></p>' for name in files)
        embedded = '<object data="/x.pdf"></object>' if document else ""
        return fake({"/problem/cup_a": '<div class="problem-title"><h2>Cup - Apple</h2></div><div class="content-description">'
                                       f"{embedded}<div>Xem hình.{images}</div></div>"})
    return build


def test_pictures_of_an_ordinary_statement(pictures):
    s = pictures({"a.png": PNG, "wrong-name.png": JPEG, "c.webp": b"RIFF1234WEBPVP8 ", "d.gif": b"GIF89a"})
    assert get_problem(s, "cup_a").endswith("> ⚠ Đề có 4 hình: xem bằng vnoi_view_images.")
    intro, images = view_images(s, "cup_a")
    assert intro == "Đề bài cup_a có 4 hình. Dưới đây: hình 1, hình 2, hình 3, hình 4."
    assert images[:2] == [("Hình 1", "png", PNG), ("Hình 2", "jpeg", JPEG)] and [kind for _, kind, _ in images[2:]] == ["webp", "gif"]
    assert view_images(s, "cup_a", "2")[1] == [("Hình 2", "jpeg", JPEG)]


def test_a_picture_that_cannot_be_sent_leaves_its_link(pictures):
    s = pictures({"dead.png": VnoiError("tải hình bị HTTP 404"), "a.svg": b"<svg>", "off.png": requests.ConnectionError("x"), "b.png": PNG})
    intro, images = view_images(s, "cup_a")
    assert [name for name, *_ in images] == ["Hình 4"]
    assert "hình 1: tải hình bị HTTP 404. Link: https://oj.vnoi.info/martor/dead.png" in intro
    assert "hình 2: định dạng" in intro and "hình 3: không kết nối được" in intro and "Chưa gửi hết" not in intro
    intro, images = view_images(pictures({"a.svg": b"<svg>"}), "cup_a")
    assert not images and "Không có ảnh nào gửi được" in intro and "a.svg" in intro


def test_pictures_stop_at_the_reply_limits(pictures, monkeypatch):
    files = {f"{i}.png": PNG for i in range(7)}
    assert view_images(pictures(files), "cup_a")[0].endswith('gọi tiếp với pages="6-7".')
    monkeypatch.setattr("vnoi_mcp.problems.images.MAX_TOTAL", 2 * len(PNG))
    intro, images = view_images(pictures(files), "cup_a")
    assert len(images) == 2 and intro.endswith('gọi tiếp với pages="3-7".')


def test_pictures_next_to_a_pdf_are_numbered_after_its_pages(pictures):
    s = pictures({"a.png": PNG}, document=CONTEST)
    assert "Đề có 1 hình ngoài file PDF" in get_problem(s, "cup_a")
    intro, images = view_images(s, "cup_a")
    assert intro == "Đề bài cup_a có 3 trang PDF và 1 hình (số 4). Dưới đây: trang 1, trang 2, hình 4."
    assert [name for name, *_ in view_images(s, "cup_a", "4,3")[1]] == ["Trang 3", "Hình 4"]


@pytest.mark.parametrize("error, reason", [(VnoiError("tải file PDF bị HTTP 404"), "HTTP 404"), (requests.ConnectionError("x"), "không kết nối được"),
                                           (b"not a pdf", "file PDF bị hỏng")])
def test_a_broken_pdf_does_not_hide_the_rest(pictures, error, reason):
    s = pictures({"a.png": PNG}, document=error)
    text = get_problem(s, "cup_a")
    assert "Xem hình." in text and "⚠ Không" in text and "Đề có 1 hình" in text
    intro, images = view_images(s, "cup_a")
    assert images == [("Hình 1", "png", PNG)] and "Không mở được file PDF của đề" in intro and reason in intro
    with pytest.raises((VnoiError, requests.ConnectionError)):     # không còn gì khác để xem thì báo lỗi
        view_images(pictures({}, document=error), "cup_a")


def test_pictures_inside_the_page_itself(fake):
    """<img src="data:..."> chứa cả hình: xem được, nhưng không được đổ hàng trăm nghìn ký tự vào phần chữ"""
    big = PNG + bytes(100_000)
    sources = [f"data:image/png;base64,{base64.b64encode(big).decode()}", "data:image/svg+xml," + "%3Csvg" * 20_000, "data:image/png;base64,A"]
    images = "".join(f'<p><img src="{source}"></p>' for source in sources)
    s = fake({"/problem/x": '<div class="problem-title"><h2>X</h2></div><div class="content-description">'
                            f'<div>Xem hình.{images}<a href="{sources[0]}">tải</a></div></div>'})
    text = get_problem(s, "x")
    assert len(text) < 1000 and "![](data:image/png;base64,...)" in text and "Đề có 3 hình" in text
    intro, images = view_images(s, "x")
    assert images == [("Hình 1", "png", big)] and len(intro) < 1000 and "hình 2: định dạng" in intro and "hình 3: định dạng" in intro
