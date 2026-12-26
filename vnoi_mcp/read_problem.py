import re

import requests
from bs4 import BeautifulSoup, Tag

from vnoi_mcp.history import has_next_page
from vnoi_mcp.read_statement import to_markdown
from vnoi_mcp.session import BASE_URL, LOGIN_ERROR, VnoiError, fetch, logged_out, make_session, plain, url_for

# Chỉ khớp link tới chính bài đó, không khớp /problem/<mã>/submissions/...
PROBLEM_HREF = re.compile(r"^/problem/([^/]+)/?$")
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


def _pick(soup: BeautifulSoup, select: str, wanted: str, what: str) -> dict[str, str]:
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


def _pick_one(soup: BeautifulSoup, select: str, wanted: str, what: str) -> tuple[str, str]:
    """Như _pick, cho các ô mà VNOI chỉ cho chọn một mục"""
    found = _pick(soup, select, wanted, what)
    if len(found) > 1:
        raise VnoiError(f"{what.capitalize()} {wanted!r} khớp nhiều mục, hãy chọn một: {'; '.join(found.values())}")
    return next(iter(found.items()))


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
            types = _pick(soup, 'select[name="type"]', topic, "dạng bài")
            params["type"] = list(types)
            params["show_types"] = "1"        # dạng bài là gợi ý lời giải, nên chỉ hiện khi người dùng đã hỏi tới
            filters.append(f"dạng {' hoặc '.join(types.values())}")
        if category.strip():
            params["category"], name = _pick_one(soup, 'select[name="category"]', category, "nguồn đề")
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
        params["tag"], tag_name = _pick_one(first, "select#contest-tag-filter", tag, "nhãn contest")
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


if __name__ == "__main__":
    for p in list_problems(make_session(login=False), "vnoicup25_r1")[0]:
        print(f"{p['code']} — {p['name']} ({p['time_limit']}s, {p['memory_limit']}, {p['points']}đ)")
