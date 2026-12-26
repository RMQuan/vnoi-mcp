"""Phần chung của các trang danh sách trên VNOI: link tới bài, ô lọc, phân trang"""
import re

from bs4 import BeautifulSoup

from vnoi_mcp.session import VnoiError, plain

# Chỉ khớp link tới chính bài đó, không khớp /problem/<mã>/submissions/...
PROBLEM_HREF = re.compile(r"^/problem/([^/]+)/?$")


def pick(soup: BeautifulSoup, select: str, wanted: str, what: str) -> dict[str, str]:
    """Các lựa chọn {ID: tên} khớp với chữ người dùng gõ, tra trong chính ô lọc của trang.
    Trùng cả tên thì chỉ lấy đúng mục đó, không thì lấy mọi tên có từ bắt đầu bằng chữ đã gõ."""
    options = {o["value"]: o.get_text(strip=True) for o in soup.select(f"{select} option[value]") if o["value"]}
    if not options:
        raise VnoiError(f"Không đọc được ô lọc {what} (VNOI có thể đã đổi giao diện)")
    key = plain(wanted)
    exact = {i: name for i, name in options.items() if plain(name) == key}
    found = exact or {i: name for i, name in options.items() if key and f" {key}" in f" {plain(name)}"}
    if not found:
        raise VnoiError(f"Không có {what} {wanted!r}. Các lựa chọn: {'; '.join(options.values())}")
    return found


def pick_one(soup: BeautifulSoup, select: str, wanted: str, what: str) -> tuple[str, str]:
    """Như pick, cho các ô mà VNOI chỉ cho chọn một mục"""
    found = pick(soup, select, wanted, what)
    if len(found) > 1:
        raise VnoiError(f"{what.capitalize()} {wanted!r} khớp nhiều mục, hãy chọn một: {'; '.join(found.values())}")
    return next(iter(found.items()))


def has_next_page(html: str) -> bool:
    """Nút » ở cuối thanh phân trang còn bấm được không (ít bài thì không có thanh này)"""
    last = BeautifulSoup(html, "html.parser").select_one("ul.pagination li:last-child")
    return last is not None and last.find("a") is not None and "disabled-page" not in (last.get("class") or [])
