"""Đọc đề, lời giải và giới hạn thời gian của một bài"""
import re

import requests
from bs4 import BeautifulSoup

from vnoi_mcp.markdown import to_markdown
from vnoi_mcp.pdf.statement import page_list
from vnoi_mcp.problems.page import contest_warning, find_body, pdf_file, picture_links, read_info, read_pdf
from vnoi_mcp.session import VnoiError, fetch, url_for


def parse_problem(html: str, code: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.select_one("div.problem-title h2")
    body = find_body(soup)
    if title is None or body is None:
        raise VnoiError(f"Không đọc được đề bài {code} (sai mã hoặc không có quyền xem?)")

    info = [f"- {name}: {value}" for name, value in read_info(soup)]
    langs = soup.select_one("#allowed-langs .toggled")
    if langs:
        info.append(f"- Allowed languages: {langs.get_text(' ', strip=True)}")

    return f"# {title.get_text(strip=True)} ({code})\n\n" + "\n".join(info) + "\n\n" + to_markdown(body)


def get_problem(s: requests.Session, code: str) -> str:
    """Lấy đề bài (tên, giới hạn, nội dung, test mẫu) dạng Markdown"""
    html = fetch(s, url_for("problem", code))
    statement = parse_problem(html, code)
    soup = BeautifulSoup(html, "html.parser")
    body, data = find_body(soup), None
    try:
        data = pdf_file(s, body)
        pdf = read_pdf(data, soup, code) if data else None
    except requests.RequestException:
        statement += "\n\n⚠ Không tải được file PDF, hãy thử lại hoặc mở link PDF ở trên để xem đề."
    except VnoiError as e:
        statement += (f"\n\n⚠ Không đọc được chữ trong PDF: {e}. "
                      "Hãy xem ảnh các trang bằng vnoi_view_images, hoặc mở link PDF ở trên.")
    else:
        if pdf:
            notes = ["Chữ dưới đây tách từ PDF: a_i là chỉ số dưới, 10^9 là số mũ, (a/b) là phân số.",
                     f'Không có hình vẽ: đề nhắc tới hình thì xem bằng vnoi_view_images (bài này ở trang {page_list(pdf.pages)}).',
                     *pdf.notes]
            statement += "\n\n" + "\n".join(f"> ⚠ {note}" for note in notes) + f"\n\n{pdf.markdown}"
    pictures = len(picture_links(body))
    if pictures:
        statement += f"\n\n> ⚠ Đề có {pictures} hình{' ngoài file PDF' if data else ''}: xem bằng vnoi_view_images."
    return contest_warning(s, soup) + statement


def get_editorial(s: requests.Session, code: str) -> str:
    """Lời giải (editorial) của một bài dạng Markdown"""
    soup = BeautifulSoup(fetch(s, url_for("problem", code, "editorial")), "html.parser")
    body = soup.select_one("div.content-description")
    if body is None:
        raise VnoiError(f"Không đọc được editorial của bài {code}")
    unsolved = body.select_one(".alert")      # VNOJ chỉ hiện khung nhắc này khi chưa AC
    warning = ""
    if unsolved:
        unsolved.decompose()
        warning = ("⚠ Bài này chưa được AC bằng tài khoản đang dùng. Theo luật VNOI, nộp lời giải của editorial khi chưa "
                   "tự giải được có thể bị cấm tài khoản: chỉ dùng để hiểu ý tưởng, KHÔNG nộp code chép từ đây.\n\n")
    return f"{warning}# Editorial: {code}\n\n{to_markdown(body)}"


def get_time_limits(s: requests.Session, code: str) -> dict[str, float]:
    """Time limit (giây): "" là giới hạn chung, các khóa khác là ngôn ngữ có giới hạn riêng"""
    limits = {}
    for name, value in read_info(BeautifulSoup(fetch(s, url_for("problem", code)), "html.parser")):
        label, seconds = re.fullmatch(r"Time limit(?: \((.+)\))?", name), re.match(r"([\d.]+)s", value)
        if label and seconds:
            limits[label.group(1) or ""] = float(seconds.group(1))
    return limits
