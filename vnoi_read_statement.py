import requests
from bs4 import BeautifulSoup
from vnoi_session import make_session, BASE_URL


def _to_markdown(div) -> str:
    """Đổi phần thân đề (HTML) sang Markdown gọn"""
    out = []
    for el in div.find_all(["p", "h4", "pre", "table", "li"], recursive=True):
        if el.find_parent(["pre", "table", "li"]) not in (None, el) and el.name != "table":
            continue                                    # bỏ phần tử con nằm trong pre/table/li đã xử lý
        if el.name == "h4":
            out.append(f"### {el.get_text(strip=True)}")
        elif el.name == "pre":
            out.append("```\n" + el.get_text().rstrip("\n") + "\n```")
        elif el.name == "table":
            for tr in el.find_all("tr"):
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                out.append("| " + " | ".join(cells) + " |")
        elif el.name == "li":
            out.append("- " + el.get_text(" ", strip=True))
        else:                                           # p
            out.append(el.get_text(" ", strip=True))
    return "\n\n".join(out)


def get_problem(s: requests.Session, code: str) -> str:
    """Lấy đề bài (tên, giới hạn, nội dung, test mẫu) dạng Markdown"""
    r = s.get(f"{BASE_URL}/problem/{code}")
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    title = soup.select_one("div.problem-title h2")
    body = soup.select_one("div.content-description > div")
    if title is None or body is None:
        raise RuntimeError(f"Không đọc được đề bài {code} (sai mã hoặc không có quyền xem?)")

    info = []
    for entry in soup.select("div.problem-info-entry"):
        name = entry.select_one(".pi-name").get_text(strip=True)
        value = entry.select_one(".pi-value").get_text(" ", strip=True)
        info.append(f"- {name} {value}")

    return f"# {title.get_text(strip=True)} ({code})\n\n" + "\n".join(info) + \
           "\n\n" + _to_markdown(body)


if __name__ == "__main__":
    s = make_session()
    print(get_problem(s, "post"))