import requests
from bs4 import BeautifulSoup
from vnoi_session import make_session, BASE_URL


def list_problems(s: requests.Session, contest_id: str) -> list[dict]:
    """Lấy danh sách bài trong một contest (đã join)"""
    r = s.get(f"{BASE_URL}/contest/{contest_id}")
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    box = soup.find("div", class_="contest-problems")
    if box is None:
        raise RuntimeError(f"Không thấy danh sách bài của contest {contest_id} (chưa join / sai mã?)")

    problems = []
    for tr in box.select("tbody tr"):
        tds = tr.find_all("td")
        link = tds[2].find("a")
        problems.append({
            "code": link["href"].rstrip("/").split("/")[-1],
            "name": link.get_text(strip=True),
            "time_limit": tds[3].get_text(strip=True),
            "memory_limit": tds[4].get_text(strip=True),
            "points": tds[5].get_text(strip=True),
        })
    return problems


if __name__ == "__main__":
    s = make_session()
    for p in list_problems(s, "vnoicup25_r1"):
        print(f"{p['code']} — {p['name']} ({p['time_limit']}s, {p['memory_limit']}, {p['points']}đ)")