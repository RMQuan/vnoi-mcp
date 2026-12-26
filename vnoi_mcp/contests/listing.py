"""Danh sách contest, và các bài trong một contest"""
import re

import requests
from bs4 import BeautifulSoup, Tag

from vnoi_mcp.filters import PROBLEM_HREF, has_next_page, pick_one
from vnoi_mcp.markdown import to_markdown
from vnoi_mcp.session import BASE_URL, VnoiError, fetch, plain, url_for

# Màu của biểu tượng cạnh tên bài. Hình thì không dùng được, vì bài chưa công khai luôn là hình ổ khóa.
PROGRESS = {"solved-problem-color": "đã AC", "attempted-problem-color": "đã nộp, chưa AC", "unsolved-problem-color": "chưa nộp"}


def _progress(tr: Tag) -> str | None:
    """Tài khoản đang dùng đã làm bài này tới đâu, None nếu trang không ghi (chưa đăng nhập)"""
    classes = {cls for icon in tr.select("i") for cls in icon.get("class") or []}
    return next((text for cls, text in PROGRESS.items() if cls in classes), None)


def _notices(soup: BeautifulSoup) -> list[dict]:
    """Thông báo của ban tổ chức trong lúc thi, ví dụ đính chính đề (VNOJ viết sai chính tả id của bảng này)"""
    notices = []
    for tr in soup.select("table#contest-clartifications tbody > tr"):
        cells = tr.find_all("td", recursive=False)
        if len(cells) != 3:
            continue
        when, problem, text = cells
        text.name = "div"                     # để nguyên <td> thì markdownify coi là ô bảng và thêm dấu "|"
        notices.append({"time": when.get_text(" ", strip=True), "problem": problem.get_text(" ", strip=True),
                        "text": to_markdown(text)})
    return notices


def list_problems(s: requests.Session, contest_id: str) -> tuple[list[dict], list[dict]]:
    """Trả về (các bài, các thông báo của ban tổ chức) của một contest"""
    soup = BeautifulSoup(fetch(s, url_for("contest", contest_id)), "html.parser")
    box = soup.find("div", class_="contest-problems")
    if box is None:
        raise VnoiError(f"Không thấy danh sách bài của contest {contest_id} (chưa join / chưa bắt đầu?)")

    # Số cột thay đổi: đăng nhập thì có thêm cột ✓, contest ICPC thì không có cột Points
    headers = [th.get_text(strip=True) for th in box.select("thead th")]

    problems = []
    for tr in box.select("tbody tr"):
        link = tr.find("a", href=PROBLEM_HREF)
        if link is None:
            continue
        cells = dict(zip(headers, (td.get_text(" ", strip=True) for td in tr.find_all("td"))))
        problems.append({
            "label": cells.get("#", ""),
            "code": PROBLEM_HREF.match(link["href"]).group(1),
            "name": link.get_text(strip=True),
            "time_limit": cells.get("Time limit", "?"),
            "memory_limit": cells.get("Memory limit", "?"),
            "points": cells.get("Points"),
            "progress": _progress(tr),
            "editorial": tr.find("a", href=re.compile(r"^/problem/[^/]+/editorial/?$")) is not None,
        })
    return problems, _notices(soup)


# Tiêu đề từng phần trên trang danh sách contest. "Active" chỉ hiện khi tài khoản đang thi trong contest đó.
SECTIONS = {"Active contests": "Bạn đang thi", "Ongoing contests": "Đang diễn ra", "Upcoming contests": "Sắp tới",
            "Past contests": "Đã kết thúc"}


def list_contests(s: requests.Session, query: str = "", tag: str = "", page: int = 1) -> tuple[dict[str, list[dict]], bool]:
    """Các contest theo từng phần, và còn trang sau hay không. page chỉ áp dụng cho các contest đã kết thúc."""
    url = f"{BASE_URL}/contests/"
    params: dict = {"search": query.strip(), "page": page}
    tag_name = ""
    if tag.strip():
        first = BeautifulSoup(fetch(s, url), "html.parser")
        params["tag"], tag_name = pick_one(first, "select#contest-tag-filter", tag, "nhãn contest")
    html = fetch(s, url, params=params)

    def text(el) -> str:
        return re.sub(r"\s+", " ", el.get_text(" ", strip=True)) if el else ""

    found: dict[str, list[dict]] = {name: [] for name in SECTIONS.values()}
    for table in BeautifulSoup(html, "html.parser").select("table.contest-list"):
        heading = text(table.find_previous("h4"))
        section = SECTIONS.get(heading, heading)
        for tr in table.select("tbody tr"):
            link = tr.select_one("a.contest-list-title")
            if link is None:
                continue
            when = tr.select_one(".time-left")
            start, _, length = when.get_text("\n", strip=True).rpartition("\n") if when else ("", "", "")
            users = tr.select_one('span[title*="virtual participation"]')
            contest = {
                "id": link["href"].rstrip("/").split("/")[-1],
                "name": text(link),
                "start": " ".join(start.split()),
                "length": " ".join(length.split()),
                "countdown": text(tr.select_one("span.time")),
                "labels": [text(x) for x in tr.select(".contest-tags .contest-tag, .ctag")],
                "users": [int(n) for n in re.findall(r"\d+", text(users.parent))] if users else [],     # [thi thật, thi ảo]
            }
            # Ô tìm kiếm của VNOI chỉ lọc contest đã kết thúc, các phần còn lại phải tự lọc
            if section != SECTIONS["Past contests"] and (
                    page > 1 or tag_name and tag_name not in contest["labels"]
                    or plain(query) not in plain(f"{contest['id']} {contest['name']}")):
                continue
            found.setdefault(section, []).append(contest)
    return found, has_next_page(html)
