import re
import time
import requests
from bs4 import BeautifulSoup
from vnoi_session import make_session, get_csrf, BASE_URL


def submit_problem(s: requests.Session, problem_id: str, code: str,
                   language: str = "4") -> str:
    """Submit bài tập lên VNOI và trả về Submission_ID"""
    url = f"{BASE_URL}/problem/{problem_id}/submit"
    csrf_token = get_csrf(s, url)
    r = s.post(
        url,
        data={
            "csrfmiddlewaretoken": csrf_token,
            "source": code,                      
            "language": language,
            "judge": "",
        },
        files={"submission_file": ("", b"", "application/octet-stream")},
        headers={"Referer": url, "Origin": BASE_URL},
        allow_redirects=False,
    )
    if r.status_code != 302:
        raise RuntimeError(f"Submit thất bại, status_code={r.status_code}, text={r.text[:300]}")
    return r.headers["Location"].rstrip("/").split("/")[-1]


def _parse_rows(el) -> list[dict]:
    """Đọc các dòng test trong một vùng HTML"""
    rows = []
    for tr in el.select("tr.case-row"):
        tds = tr.find_all("td")
        status = tds[1].find("span")
        time_span = tds[2].find("span")
        rows.append({
            "test": int(re.search(r"\d+", tds[0].get_text()).group()),
            "status": status["class"][0].removeprefix("case-") if status else "?",
            # TLE không có title, chữ dạng "[>1.000s," → lấy chữ thay thế
            "time": (time_span.get("title") or tds[2].get_text(strip=True).strip("[,"))
                    if time_span else None,
            "memory": tds[3].get_text(strip=True).rstrip("]"),
        })
    return rows


def parse_cases(html: str) -> list[dict] | None:
    """Trả về danh sách batch; bài không có batch thì coi là 1 batch duy nhất.
    None nếu trang chưa có bảng kết quả."""
    soup = BeautifulSoup(html, "html.parser")
    box = soup.find("div", id="test-cases")
    if box is None:
        return None

    batch_divs = box.find_all("div", class_="batch-cases")
    if not batch_divs:                                   # kiểu không batch
        return [{"batch": None, "points": None, "cases": _parse_rows(box)}]

    result = []
    for i, bd in enumerate(batch_divs, start=1):
        title = bd.find_previous("b")
        m = re.search(r"\(([\d.]+/[\d.]+)", str(title.next_sibling)) if title else None
        result.append({
            "batch": i,
            "points": m.group(1) if m else None,
            "cases": _parse_rows(bd),
        })
    return result


def is_grading(html: str) -> bool:
    """True nếu bài còn đang chấm"""
    soup = BeautifulSoup(html, "html.parser")
    return (soup.find("div", id="abort-button") is not None
            or soup.select_one("#test-cases .fa-spinner") is not None)


def format_result(data: list[dict]) -> str:
    """In đầy đủ kết quả từng test (batch, trạng thái, thời gian, bộ nhớ)"""
    lines = []
    for b in data:
        if b["batch"] is not None:
            lines.append(f"Batch #{b['batch']} ({b['points']} điểm)")
            indent = "  "
        else:
            indent = ""
        for c in b["cases"]:
            lines.append(f"{indent}Test {c['test']}: {c['status']} | {c['time']} | {c['memory']}")
    return "\n".join(lines)

def get_result(s: requests.Session, submission_id: str,
               timeout: int = 300, interval: int = 5) -> str:
    """Đợi chấm xong rồi trả về kết quả tóm tắt"""
    url = f"{BASE_URL}/submission/{submission_id}"
    deadline = time.time() + timeout
    while True:
        r = s.get(url)
        r.raise_for_status()
        if not is_grading(r.text):
            break
        if time.time() > deadline:
            return f"Hết {timeout}s mà bài {submission_id} vẫn đang chấm, hãy thử lại sau."
        time.sleep(interval)

    data = parse_cases(r.text)
    if not data or not any(b["cases"] for b in data):
        # Không có dòng test nào: thường là lỗi biên dịch → trả phần thông báo
        box = BeautifulSoup(r.text, "html.parser").find("div", id="test-cases")
        msg = box.get_text("\n", strip=True) if box else "Không đọc được kết quả"
        return f"Submission {submission_id}: không có kết quả test.\n{msg[:1500]}"
    return f"Submission {submission_id}:\n" + format_result(data)


if __name__ == "__main__":
    s = make_session()

    # 1. Nộp bài rồi đợi kết quả
    with open("sol.cpp", encoding="utf-8") as f:
        sid = submit_problem(s, "post", f.read())
    print(f"✅ Submit thành công, Submission_ID={sid}")
    print(get_result(s, sid))

    # 2. Đọc lại một bài cũ có batch
    print(get_result(s, "1234567"))