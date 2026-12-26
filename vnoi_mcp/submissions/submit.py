"""Nộp bài và hủy bài. Mất phản hồi giữa chừng thì tìm lại trong lịch sử, không tự nộp lần nữa."""
import re
import time
from collections.abc import Collection
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from vnoi_mcp.contests.participation import check_contest
from vnoi_mcp.session import (
    BASE_URL, DOMAIN, LOGIN_ERROR, VnoiError, check_id, csrf_token, fetch, is_login_url, page_message,
    post_action, server_now, setting, url_for,
)
from vnoi_mcp.submissions.history import my_submissions, normalize_language, raw_source
from vnoi_mcp.submissions.result import parse_submission

LANGUAGES = {                                 # tên viết gọn → ID trên VNOJ
    "c": "5", "cpp": "4", "cpp17": "4", "cpp20": "14", "cpp23": "23",
    "py": "9", "python": "9", "py3": "9", "python3": "9", "pypy": "17", "pypy3": "17",
    "java": "18", "java25": "18", "rust": "22",
}
# Đuôi file được phép nộp → ngôn ngữ mặc định ("" = bắt buộc phải nói rõ language)
EXTENSIONS = {".cpp": "cpp17", ".cc": "cpp17", ".cxx": "cpp17", ".c": "c", ".py": "python3",
              ".java": "java", ".rs": "rust", ".pas": "", ".go": "", ".kt": ""}
MAX_SOURCE_BYTES = 1_000_000
CLOCK_SLACK = 2                               # giờ của VNOI chỉ đọc được chính xác tới giây


class UncertainSubmission(VnoiError):
    """Không biết VNOI đã nhận bài hay chưa. Mọi lỗi khác của submit_problem đều nghĩa là chắc chắn chưa nộp."""


def read_source(file_path: str) -> tuple[str, str]:
    """Đọc file mã nguồn, trả về (code, ngôn ngữ mặc định theo đuôi file).
    Chỉ nhận đuôi file code để không nộp nhầm .env, khóa SSH..."""
    path = Path(file_path).expanduser()
    if not path.is_absolute():
        raise VnoiError(f"file_path phải là đường dẫn tuyệt đối, nhận được {file_path!r}")
    path = path.resolve()                     # theo symlink trước rồi mới kiểm tra
    if path.suffix.lower() not in EXTENSIONS:
        raise VnoiError(f"Chỉ nộp được file {', '.join(EXTENSIONS)}, nhận được {path.name!r}")
    root = setting("VNOI_SUBMIT_DIR")
    if root and not path.is_relative_to(Path(root).expanduser().resolve()):
        raise VnoiError(f"File nằm ngoài thư mục được phép nộp (VNOI_SUBMIT_DIR={root})")
    if not path.is_file():
        raise VnoiError(f"Không tìm thấy file {path}")
    if path.stat().st_size > MAX_SOURCE_BYTES:
        raise VnoiError(f"File {path.name} quá lớn để là mã nguồn")
    return path.read_text(encoding="utf-8"), EXTENSIONS[path.suffix.lower()]


def check_form(soup: BeautifulSoup) -> None:
    """Báo lỗi khi trang nộp bài không cho nộp. Phải tự kiểm tra vì có trường hợp VNOI chỉ ẩn nút chứ không từ chối:
    đề chưa có test thì bài gửi lên vẫn được nhận, rồi nằm đó không ai chấm."""
    if soup.select_one("select[name=language] option[value]") is None:
        reason = soup.find("span", style=re.compile(r"color:\s*red"))      # "This problem does not have test data."
        raise VnoiError("Chưa nộp: VNOI đang không cho nộp bài này "
                        f"({reason.get_text(strip=True) if reason else 'trang nộp bài không có ô chọn ngôn ngữ'})")
    if soup.select_one(".submit-bar input[type=submit][disabled]"):
        raise VnoiError("Chưa nộp: đã hết lượt nộp bài này trong contest")


def resolve_language(soup: BeautifulSoup, language: str) -> tuple[str, str]:
    """Đổi tên ngôn ngữ ("cpp17", "C++17", "4") thành (ID, tên trên VNOI), đối chiếu với danh sách trong form nộp"""
    options = {o["value"]: o.get_text(strip=True)
               for o in soup.select("select[name=language] option[value]") if o["value"]}
    key = normalize_language(language)
    lang_id = key if key.isdigit() else LANGUAGES.get(key)
    if lang_id is None:
        lang_id = next((i for i, name in options.items() if normalize_language(name) == key), None)
    if lang_id is None or (options and lang_id not in options):
        allowed = ", ".join(f"{name} (ID {i})" for i, name in options.items())
        raise VnoiError(f"Bài này không nhận ngôn ngữ {language!r}. Các lựa chọn: {allowed or 'không đọc được'}")
    return lang_id, options.get(lang_id, language)


def _same_code(a: str, b: str) -> bool:
    def lines(code):
        return [line.rstrip() for line in code.strip().splitlines()]
    return lines(a) == lines(b)


def find_lost_submission(s: requests.Session, problem_id: str, code: str, language: str, since: float,
                         skip: Collection[str] = ()) -> str | None:
    """Tìm bài vừa nộp khi mất phản hồi: cùng mã nguồn, cùng ngôn ngữ và nộp sau thời điểm `since` (giờ của VNOI).
    Không lấy bừa bài mới nhất, vì đó có thể là một lần nộp khác. skip: các ID đã biết là của bài khác.
    None nghĩa là chắc chắn không có trong lịch sử; không xem hết hoặc không đọc được giờ nộp thì báo lỗi."""
    rows, more = my_submissions(s, problem_id, language=language)
    recent = [r for r in rows if r["time"] and datetime.fromisoformat(r["time"]).timestamp() >= since - CLOCK_SLACK]
    for sub in reversed(recent):              # cũ trước, vì bài cần tìm được nộp ngay sau `since`
        if sub["id"] not in skip and _same_code(raw_source(s, sub["id"]), code):
            return sub["id"]
    if any(r["time"] is None and r["id"] not in skip for r in rows):
        raise VnoiError("không đọc được giờ nộp của một số bài trong lịch sử (VNOI có thể đã đổi giao diện)")
    if more and len(recent) == len(rows):
        raise VnoiError("có quá nhiều bài nộp sau đó nên không xem hết được")
    return None


def _recover(s: requests.Session, problem_id: str, code: str, language: str, since: float, reason: str) -> str:
    """POST không rõ kết quả: tìm lại ID, không thấy thì báo rõ là CHƯA BIẾT đã nộp hay chưa"""
    note = "chưa thấy bài này trong lịch sử nộp"
    for delay in (2, 5):
        time.sleep(delay)
        try:
            sid = find_lost_submission(s, problem_id, code, language, since)
        except (requests.RequestException, VnoiError) as e:
            note = f"không kiểm tra được lịch sử nộp ({type(e).__name__})"
            continue
        if sid:
            return sid
    raise UncertainSubmission(f"KHÔNG RÕ bài đã được nộp hay chưa ({reason}; {note}). "
                              f"ĐỪNG nộp lại ngay, hãy gọi vnoi_my_submissions với bài {problem_id} để kiểm tra trước.")


def submit_form(s: requests.Session, problem_id: str) -> BeautifulSoup:
    return BeautifulSoup(fetch(s, url_for("problem", problem_id, "submit")), "html.parser")


def submit_problem(s: requests.Session, problem_id: str, code: str, language: str = "cpp17") -> str:
    """Submit bài tập lên VNOI và trả về Submission_ID"""
    if not code.strip():
        raise VnoiError("Mã nguồn đang trống")
    url = url_for("problem", problem_id, "submit")
    soup = submit_form(s, problem_id)
    check_contest(s, soup)
    check_form(soup)
    lang_id, lang_name = resolve_language(soup, language)
    token = csrf_token(soup)

    started = server_now(s)
    try:
        r = s.post(
            url,
            data={"csrfmiddlewaretoken": token, "source": code, "language": lang_id, "judge": ""},
            files={"submission_file": ("", b"", "application/octet-stream")},
            headers={"Referer": url, "Origin": BASE_URL},
            allow_redirects=False,
        )
    except requests.RequestException as e:    # VNOI có thể đã nhận bài rồi mới rớt mạng
        return _recover(s, problem_id, code, lang_name, started, type(e).__name__)
    if r.status_code >= 500:
        return _recover(s, problem_id, code, lang_name, started, f"HTTP {r.status_code}")
    if r.status_code != 302:
        errors = [li.get_text(" ", strip=True)
                  for li in BeautifulSoup(r.text, "html.parser").select("ul.errorlist li")]
        raise VnoiError(f"VNOI từ chối bài nộp (HTTP {r.status_code}): {'; '.join(errors) or page_message(r.text)}")

    # 302 chưa chắc là thành công: hết phiên đăng nhập cũng trả về 302
    location = r.headers.get("Location", "")
    if is_login_url(location):
        raise VnoiError(LOGIN_ERROR)
    target = urlparse(urljoin(BASE_URL, location))
    m = re.fullmatch(r"/submission/(\d+)/?", target.path)
    if m is None or target.netloc != DOMAIN:
        return _recover(s, problem_id, code, lang_name, started, f"bị chuyển hướng lạ tới {location!r}")
    return m.group(1)


def abort_submission(s: requests.Session, submission_id: str) -> str:
    """Hủy một bài đang chấm, rồi đọc lại trang để biết đã hủy thật chưa"""
    sid = check_id(submission_id)
    url = url_for("submission", sid)
    html = fetch(s, url)
    result = parse_submission(html)
    if not result["grading"]:
        why = f"đã chấm xong ({result['verdict']})" if result["verdict"] else "không còn đang chấm (có thể đã bị hủy)"
        raise VnoiError(f"Submission {sid} {why}, không hủy được nữa")
    form = BeautifulSoup(html, "html.parser").select_one("#abort-button form")
    if form is None:
        raise VnoiError(f"Bạn không có quyền hủy submission {sid}")
    r = post_action(s, f"{url}/abort", form, url)
    if r is not None and r.status_code >= 400:
        raise VnoiError(f"VNOI không cho hủy submission {sid} (HTTP {r.status_code}: {page_message(r.text)})")
    for _ in range(4):
        time.sleep(1)
        result = parse_submission(fetch(s, url))
        if not result["grading"]:
            if result["verdict"] in ("AB", None):     # hủy khi chưa chạy test nào thì trang không ghi verdict
                return f"Đã hủy submission {sid}"
            return f"Submission {sid} đã chấm xong ({result['verdict']}) trước khi kịp hủy"
    return f"Chưa xác nhận được submission {sid} đã hủy, hãy xem lại bằng vnoi_get_result sau ít giây"
