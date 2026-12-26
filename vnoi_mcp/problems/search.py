"""Tìm bài trong kho bài VNOI"""
import requests
from bs4 import BeautifulSoup

from vnoi_mcp.filters import PROBLEM_HREF, has_next_page, pick, pick_one
from vnoi_mcp.session import BASE_URL, LOGIN_ERROR, VnoiError, fetch, logged_out

ORDERS = {"newest": "", "easiest": "points", "hardest": "-points", "most_solved": "-user_count"}


def search_problems(s: requests.Session, query: str = "", page: int = 1, *, topic: str = "", category: str = "",
                    min_points: float | None = None, max_points: float | None = None, has_editorial: bool = False,
                    unsolved: bool = False, sort: str = "newest") -> tuple[list[dict], bool, list[str]]:
    """Tìm bài trong kho bài VNOI. Trả về (các bài, còn trang sau hay không, các bộ lọc đã áp dụng)"""
    url = f"{BASE_URL}/problems/"
    params: dict = {"search": query, "page": page}
    filters = []
    if topic.strip() or category.strip():     # VNOI lọc theo ID, phải đọc trang một lần để đổi tên thành ID
        soup = BeautifulSoup(fetch(s, url, params={"page": 1}), "html.parser")
        if topic.strip():
            types = pick(soup, 'select[name="type"]', topic, "dạng bài")
            params["type"] = list(types)
            params["show_types"] = "1"        # dạng bài là gợi ý lời giải, nên chỉ hiện khi người dùng đã hỏi tới
            filters.append(f"dạng {' hoặc '.join(types.values())}")
        if category.strip():
            params["category"], name = pick_one(soup, 'select[name="category"]', category, "nguồn đề")
            filters.append(f"nguồn {name}")
    if min_points is not None:
        params["point_start"] = min_points
        filters.append(f"từ {min_points:g} điểm")
    if max_points is not None:
        params["point_end"] = max_points
        filters.append(f"tới {max_points:g} điểm")
    if has_editorial:
        params["has_public_editorial"] = "1"
        filters.append("có lời giải")
    if unsolved:
        params["hide_solved"] = "1"
        filters.append("bạn chưa AC")
    if ORDERS[sort]:
        params["order"] = ORDERS[sort]
    html = fetch(s, url, params=params)
    soup = BeautifulSoup(html, "html.parser")
    if unsolved and logged_out(soup):         # VNOI lặng lẽ bỏ qua bộ lọc này khi chưa đăng nhập
        raise VnoiError(LOGIN_ERROR)

    def text(tr, selector):
        td = tr.select_one(selector)
        return td.get_text(" ", strip=True) if td else "?"

    problems = []
    for tr in soup.select("#problem-table tbody tr"):
        link = tr.find("a", href=PROBLEM_HREF)
        if link is None:
            continue
        problems.append({
            "code": PROBLEM_HREF.match(link["href"]).group(1),
            "name": text(tr, "td.problem-name"),
            "category": text(tr, "td.category"),
            "types": [tag.get_text(strip=True) for tag in tr.select("td.types .type-tag")] if topic.strip() else [],
            "points": text(tr, "td.p"),
            "ac_rate": text(tr, "td.ac-rate"),
            "solved": text(tr, "td.users"),
            "editorial": tr.select_one(".has-editorial-color") is not None,
        })
    return problems, has_next_page(html), filters
