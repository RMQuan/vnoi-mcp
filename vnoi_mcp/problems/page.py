"""Các phần của một trang đề: thân đề, khung thông tin, file đính kèm. Dùng chung cho mọi cách đọc đề."""
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, Tag

from vnoi_mcp.contests.participation import competing_in
from vnoi_mcp.pdf.statement import PdfText, read_statement
from vnoi_mcp.session import BASE_URL, LOGIN_ERROR, VnoiError, is_login_url

# Link PDF do người ra đề điền, nên chỉ tải từ hai nơi VNOI dùng để chứa đề, không tải từ địa chỉ bất kỳ
PDF_HOSTS = (f"{BASE_URL}/", "https://vnoi-admin.github.io/")
MAX_BYTES = 20_000_000


def download(s: requests.Session, url: str, what: str = "file PDF", limit: int = MAX_BYTES) -> bytes:
    """Tải file PDF hoặc hình của đề. Cookie chỉ được gửi tới VNOI vì session gắn nó với đúng tên miền đó."""
    if not url.startswith(PDF_HOSTS):
        raise VnoiError(f"{what} nằm ngoài các trang của VNOI nên tool không tự tải")
    with s.get(url, stream=True) as r:
        if is_login_url(r.url):
            raise VnoiError(LOGIN_ERROR)
        if r.status_code != 200:
            raise VnoiError(f"tải {what} bị HTTP {r.status_code}")
        data = b""
        for chunk in r.iter_content(1 << 16):
            data += chunk
            if len(data) > limit:
                raise VnoiError(f"{what} lớn hơn {limit / 1_000_000:g}MB")
    return data


def find_body(soup: BeautifulSoup) -> Tag | None:
    """Phần thân đề. VNOJ chỉ bọc đề trong một <div> riêng khi đề có từ hai khối trở lên. Đề PDF, đề nhúng từ trang khác,
    hay đề chỉ có một đoạn (một câu, một ảnh, một link) thì nằm ngay trong vùng ngoài."""
    outer = soup.select_one("div.content-description")
    if outer is None:
        return None
    for extra in outer.select(":scope > iframe:not([src]), :scope > hr, :scope > a.clarify"):
        extra.decompose()
    first = outer.find(recursive=False)       # thông báo của contest cũng là <div>, nhưng luôn nằm sau đề
    if first is None or "clarifications-area" in first.get("class", []):
        return None                           # trang không có đề
    embedded = outer.select_one(":scope > object, :scope > iframe[src]")
    return first if first.name == "div" and not embedded else outer


def read_info(soup: BeautifulSoup) -> list[tuple[str, str]]:
    """Khung thông tin cạnh đề: (tên, giá trị), ví dụ ("Time limit", "1.0s")"""
    info = []
    for entry in soup.select("div.problem-info-entry"):
        name, value = entry.select_one(".pi-name"), entry.select_one(".pi-value")
        if not name or not value:
            continue
        label = name.get_text(strip=True).rstrip(":")
        info.append((label, value.get_text(" ", strip=True)))
        # Ngôn ngữ có giới hạn riêng thì trang ghi trong một khung ngay dưới dòng time limit / memory limit
        box = entry.find_next_sibling()
        if box and "problem-lang-limits" in (box.get("class") or []):
            info += [(f"{label} ({row.select_one('.lang-name').get_text(' ', strip=True)})",
                      row.select_one(".lang-tl, .lang-ml").get_text(" ", strip=True)) for row in box.select(".lang-limit")]
    left = soup.select_one(".submissions-left")       # chỉ có khi đang trong contest giới hạn số lần nộp
    if left:
        info.append(("Contest", left.get_text(" ", strip=True)))              # "3 submissions left"
    return info


def contest_warning(s: requests.Session, soup: BeautifulSoup) -> str:
    try:
        live = competing_in(s, soup)
    except (requests.RequestException, VnoiError):
        live = None                           # chỉ mất lời nhắc, lúc nộp vẫn kiểm tra lại
    return (f"⚠ Tài khoản đang thi trong contest {live[0]} ({live[1]}). Dùng AI giải bài trong contest "
            "đang diễn ra là vi phạm luật VNOI: hãy báo người dùng, đừng giải.\n\n") if live else ""


def picture_links(body: Tag) -> list[str]:
    """Link các hình nằm ngay trong trang đề, theo thứ tự xuất hiện"""
    return list(dict.fromkeys(urljoin(BASE_URL, img["src"]) for img in body.select("img[src]")))


def pdf_file(s: requests.Session, body: Tag) -> bytes | None:
    """File PDF nhúng trong trang đề, None nếu trang không có"""
    pdf = body.find("object", attrs={"data": True})
    return download(s, urljoin(BASE_URL, pdf["data"])) if pdf else None


def read_pdf(data: bytes, soup: BeautifulSoup, code: str) -> PdfText:
    title = soup.select_one("div.problem-title h2")
    try:
        return read_statement(data, title.get_text(strip=True) if title else "", code)
    except VnoiError:
        raise
    except Exception as e:                    # file do nhiều phần mềm tạo ra, gặp dạng lạ thì vẫn phải trả về phần còn lại của đề
        raise VnoiError(f"tool không hiểu cấu trúc file ({type(e).__name__})") from e
