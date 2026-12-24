import re

import requests
from bs4 import BeautifulSoup

from vnoi_session import BASE_URL, VnoiError, fetch, make_session, url_for

# Chỉ khớp link tới chính bài đó, không khớp /problem/<mã>/submissions/...
PROBLEM_HREF = re.compile(r"^/problem/([^/]+)/?$")


def list_problems(s: requests.Session, contest_id: str) -> list[dict]:
    """Lấy danh sách bài trong một contest"""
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
            "code": PROBLEM_HREF.match(link["href"]).group(1),
            "name": link.get_text(strip=True),
            "time_limit": cells.get("Time limit", "?"),
            "memory_limit": cells.get("Memory limit", "?"),
            "points": cells.get("Points", "?"),
        })
    return problems


def search_problems(s: requests.Session, query: str, page: int = 1) -> list[dict]:
    """Tìm bài trong kho bài VNOI theo tên hoặc mã"""
    html = fetch(s, f"{BASE_URL}/problems/", params={"search": query, "page": page})

    def text(tr, selector):
        td = tr.select_one(selector)
        return td.get_text(" ", strip=True) if td else "?"

    problems = []
    for tr in BeautifulSoup(html, "html.parser").select("#problem-table tbody tr"):
        link = tr.find("a", href=PROBLEM_HREF)
        if link is None:
            continue
        problems.append({
            "code": PROBLEM_HREF.match(link["href"]).group(1),
            "name": text(tr, "td.problem-name"),
            "category": text(tr, "td.category"),
            "points": text(tr, "td.p"),
            "ac_rate": text(tr, "td.ac-rate"),
            "solved": text(tr, "td.users"),
        })
    return problems


if __name__ == "__main__":
    for p in list_problems(make_session(login=False), "vnoicup25_r1"):
        print(f"{p['code']} — {p['name']} ({p['time_limit']}s, {p['memory_limit']}, {p['points']}đ)")
