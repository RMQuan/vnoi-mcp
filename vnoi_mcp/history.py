"""Danh sách bài nộp (của mình, hoặc của mọi người trên một bài) và mã nguồn"""
import re
from datetime import datetime

import requests
from bs4 import BeautifulSoup

from vnoi_mcp.session import VnoiError, check_id, current_user, fetch, url_for

STATUSES = ("AC", "PAC", "WA", "TLE", "MLE", "OLE", "IR", "RTE", "CE", "IE", "AB")
MAX_PAGE_ROWS = 50                            # VNOJ hiện 50 bài mỗi trang
SHORT_NAMES = {"cpp": "cpp17", "python": "python3", "py": "python3", "pypy": "pypy3"}


def normalize_language(name: str) -> str:
    """ "C++17", "c++ 17", "CPP17" → "cpp17" """
    return re.sub(r"[\s_-]", "", name.lower()).replace("++", "pp")


def parse_submission_list(html: str) -> list[dict]:
    """Đọc các dòng trong trang danh sách submission (mới nhất đứng đầu)"""
    def text(el):
        return el.get_text(" ", strip=True).replace("\xa0", " ") if el else ""

    rows = []
    for row in BeautifulSoup(html, "html.parser").select("div.submission-row[id]"):
        link = row.select_one(".sub-info .name a")
        when = row.select_one("[data-iso]")
        author = row.select_one('.sub-info a[href^="/user/"]')
        rows.append({
            "id": row["id"],
            "user": author["href"].rstrip("/").split("/")[-1] if author else "?",
            "status": text(row.select_one(".state .status")) or "?",
            "score": re.sub(r"\s+", "", text(row.select_one(".score"))) or "-",
            "language": text(row.select_one(".state .language")),
            "problem": link["href"].rstrip("/").split("/")[-1] if link else None,
            "time": when["data-iso"] if when else None,          # ISO 8601, giờ UTC
            "runtime": text(row.select_one(".sub-usage .time")),
            "memory": text(row.select_one(".sub-usage .memory")),
        })
    return rows


def local_time(iso: str | None) -> str:
    """Giờ UTC của danh sách → giờ trên máy người dùng, cho khớp với giờ ở trang kết quả"""
    return f"{datetime.fromisoformat(iso).astimezone():%Y-%m-%d %H:%M:%S}" if iso else "?"


def has_next_page(html: str) -> bool:
    """Nút » ở cuối thanh phân trang còn bấm được không (ít bài thì không có thanh này)"""
    last = BeautifulSoup(html, "html.parser").select_one("ul.pagination li:last-child")
    return last is not None and last.find("a") is not None and "disabled-page" not in (last.get("class") or [])


def language_key(html: str, language: str) -> str:
    """Đổi tên ngôn ngữ thành mã mà bộ lọc của VNOJ dùng, tra trong chính ô lọc của trang"""
    options = {o["value"]: o.get_text(strip=True)
               for o in BeautifulSoup(html, "html.parser").select("select#language option[value]") if o["value"]}
    wanted = normalize_language(language)
    wanted = SHORT_NAMES.get(wanted, wanted)
    for key, name in options.items():
        if wanted in (normalize_language(name), normalize_language(key)):
            return key
    raise VnoiError(f"Không lọc được theo ngôn ngữ {language!r}. Các lựa chọn: {', '.join(options.values()) or 'không đọc được'}")


def _list(s: requests.Session, url: str, problem_code: str, status: str, language: str,
          page: int) -> tuple[list[dict], bool]:
    """Đọc một trang danh sách, trả về (các dòng, còn trang sau hay không)"""
    params = {}
    if status.strip():
        params["status"] = status.strip().upper()
        if params["status"] not in STATUSES:
            raise VnoiError(f"Không có verdict {status!r}. Các lựa chọn: {', '.join(STATUSES)}")
    if language.strip():
        params["language"] = language_key(fetch(s, url), language)
    html = fetch(s, url + (str(page) if page > 1 else ""), params=params)
    rows = parse_submission_list(html)
    for r in rows:                            # trang của riêng một bài không ghi lại mã bài
        r["problem"] = r["problem"] or problem_code or "?"
    return rows, has_next_page(html)


def my_submissions(s: requests.Session, problem_code: str = "", status: str = "",
                   language: str = "", page: int = 1) -> tuple[list[dict], bool]:
    """Bài nộp của tài khoản đang dùng"""
    problem_code, user = problem_code.strip(), current_user(s)
    parts = ("problem", problem_code, "submissions", user) if problem_code else ("submissions", "user", user)
    return _list(s, url_for(*parts) + "/", problem_code, status, language, page)


def problem_submissions(s: requests.Session, problem_code: str, status: str = "",
                        language: str = "", page: int = 1) -> tuple[list[dict], bool]:
    """Bài nộp của mọi người trên một bài"""
    problem_code = problem_code.strip()
    return _list(s, url_for("problem", problem_code, "submissions") + "/", problem_code, status, language, page)


def raw_source(s: requests.Session, submission_id: str) -> str:
    """Mã nguồn của một submission"""
    sid = check_id(submission_id)
    try:
        return fetch(s, url_for("src", sid, "raw"))
    except VnoiError as e:
        if e.status == 404:                   # VNOJ trả 404 cho cả hai trường hợp
            raise VnoiError(f"Không có submission {sid}, hoặc tài khoản này không được xem code của nó", 404) from e
        raise
