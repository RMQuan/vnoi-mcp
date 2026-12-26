"""Những gì phải nhìn mới hiểu trong đề: trang PDF và hình vẽ"""
import base64

import requests
from bs4 import BeautifulSoup

from vnoi_mcp.markdown import short_link
from vnoi_mcp.pdf.layout import open_pdf
from vnoi_mcp.pdf.render import MAX_TOTAL, MAX_VIEW_PAGES, draw_pages, parse_pages
from vnoi_mcp.pdf.statement import page_list
from vnoi_mcp.problems.page import contest_warning, download, find_body, pdf_file, picture_links, read_pdf
from vnoi_mcp.session import VnoiError, fetch, url_for


def _picture(s: requests.Session, url: str) -> tuple[str, bytes]:
    """(định dạng, nội dung) của một hình. Nhìn vào những byte đầu tiên, vì đuôi file có thể ghi sai."""
    if url[:5].lower() == "data:":            # hình nằm ngay trong trang, không phải tải
        head, _, body = url.partition(",")
        try:
            data = base64.b64decode(body) if head.endswith(";base64") else b""
        except ValueError:
            data = b""
        if len(data) > MAX_TOTAL:
            raise VnoiError(f"hình lớn hơn {MAX_TOTAL / 1_000_000:g}MB")
    else:
        data = download(s, url, "hình", MAX_TOTAL)
    for kind, start in (("png", b"\x89PNG"), ("jpeg", b"\xff\xd8\xff"), ("gif", b"GIF8")):
        if data.startswith(start):
            return kind, data
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", data
    raise VnoiError("định dạng hình này không gửi được")


def _reason(e: Exception) -> str:
    return str(e) if isinstance(e, VnoiError) else "không kết nối được"


def view_images(s: requests.Session, code: str, pages: str = "") -> tuple[str, list[tuple[str, str, bytes]]]:
    """Những gì phải nhìn mới hiểu trong đề: trang PDF, rồi tới các hình nằm ngoài PDF (đánh số tiếp theo trang cuối).
    Trả về (lời dẫn, [(tên, định dạng, ảnh)])."""
    code = code.strip()
    soup = BeautifulSoup(fetch(s, url_for("problem", code)), "html.parser")
    body = find_body(soup)
    if body is None:
        raise VnoiError(f"Không đọc được đề bài {code} (sai mã hoặc không có quyền xem?)")
    pictures, data, total, failed = picture_links(body), None, 0, []
    try:
        data = pdf_file(s, body)
        if data:
            with open_pdf(data) as doc:
                total = len(doc)
    except (VnoiError, requests.RequestException) as e:
        if not pictures:
            raise
        data = None                           # vẫn còn các hình ngoài PDF để xem
        failed.append(f"\n⚠ Không mở được file PDF của đề: {_reason(e)}. Số thứ tự ở đây chỉ tính các hình ngoài PDF.")
    last = total + len(pictures)
    if not last:
        raise VnoiError(f"Đề bài {code} không có hình nào, hãy đọc bằng vnoi_get_problem")
    if pages.strip():
        wanted = sorted(parse_pages(pages, last), key=lambda n: n > total)       # trang PDF trước, vì được vẽ cùng một lượt
    else:
        try:
            wanted = read_pdf(data, soup, code).pages if data else []
        except VnoiError:                     # bản scan: không biết bài nằm ở đâu nên đưa cả file
            wanted = list(range(1, total + 1))
        wanted = wanted + list(range(total + 1, last + 1))

    drawn = draw_pages(data, [n for n in wanted if n <= total]) if data else []
    images = [(f"Trang {n}", "png", png) for n, png in drawn]
    done, size = [n for n, _ in drawn], sum(len(png) for _, png in drawn)
    for n in wanted[len(done):]:
        if n <= total or len(images) == MAX_VIEW_PAGES:
            break
        url = pictures[n - total - 1]
        try:
            kind, picture = _picture(s, url)
        except (VnoiError, requests.RequestException) as e:
            failed.append(f"\n⚠ Không gửi được hình {n}: {_reason(e)}. Link: {short_link(url)}")
        else:
            size += len(picture)
            if images and size > MAX_TOTAL:
                break
            images.append((f"Hình {n}", kind, picture))
        done.append(n)

    have = [f"{total} trang PDF"] * bool(total) + [f"{len(pictures)} hình" + (f" (số {page_list(list(range(total + 1, last + 1)))})"
                                                                             if total else "")] * bool(pictures)
    intro = f"{contest_warning(s, soup)}Đề bài {code} có {' và '.join(have)}. "
    intro += f"Dưới đây: {', '.join(name.lower() for name, _, _ in images)}." if images else "Không có ảnh nào gửi được."
    left = wanted[len(done):]
    if left:
        intro += f' Chưa gửi hết, gọi tiếp với pages="{page_list(left)}".'
    return intro + "".join(failed), images
