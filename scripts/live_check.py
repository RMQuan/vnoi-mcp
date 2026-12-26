"""Đọc thử vài trang CÔNG KHAI của VNOI thật, không đăng nhập, để biết sớm khi VNOI đổi giao diện.

Chạy từ máy cá nhân: `uv run python scripts/live_check.py`. GitHub Actions không chạy được vì Cloudflare của VNOI chặn máy của GitHub.
Mã thoát: 0 = đọc được hết, 1 = có trang đọc sai (cần sửa tool), 2 = không vào được VNOI nên chưa biết gì.
Không kiểm tra được những gì cần tài khoản: nộp bài, trang kết quả, vào contest."""
import sys
import time

import requests
from bs4 import BeautifulSoup

from vnoi_mcp.contests.listing import list_contests, list_problems
from vnoi_mcp.contests.participation import contest_status
from vnoi_mcp.contests.ranking import get_ranking, load_history, load_ranking, replay
from vnoi_mcp.problems.images import view_images
from vnoi_mcp.problems.samples import get_samples
from vnoi_mcp.problems.search import search_problems
from vnoi_mcp.problems.statement import get_editorial, get_problem, get_time_limits
from vnoi_mcp.session import LOGIN_ERROR, VnoiError, current_user, fetch, logged_out, session_with, url_for
from vnoi_mcp.submissions.history import problem_submissions

CONTEST = "vnoicup25_r1"                      # đã kết thúc, có đủ bảng xếp hạng, bản phát lại và lời giải
BLOCKED = {403, 429, 500, 502, 503, 504, 520, 521, 522, 523, 524}              # bị chặn hoặc máy chủ hỏng, không phải đổi giao diện


def has(text: str, *parts: str) -> None:
    missing = [part for part in parts if part not in text]
    assert not missing, f"thiếu {missing} trong: {text[:300]!r}"


def check_search(s):
    problems, more, _ = search_problems(s)
    assert len(problems) == 50 and more, f"{len(problems)} bài, còn trang sau: {more}"
    assert all(p["code"] and p["name"] and p["category"] and float(p["points"]) > 0 for p in problems), problems[0]
    found, _, filters = search_problems(s, topic="segment tree", category="ICPC", sort="most_solved")
    assert found and len(filters) == 2, f"{len(found)} bài, bộ lọc: {filters}"


def check_statement(s):
    has(get_problem(s, "post"), "(post)", "Time limit", "Memory limit", "Sample Input")
    has(get_samples(s, "post"), "1 ví dụ", "Ví dụ 1, output")
    limits = get_time_limits(s, "post")
    assert limits.get("", 0) > 0, limits


def check_pdf_statement(s):
    has(get_problem(s, "icpc25_national_c"), "Đề ở dạng PDF", "Chữ dưới đây tách từ PDF")


def check_pictures(s):
    intro, images = view_images(s, "voi25_roai")
    assert len(images) == 2, intro


def check_editorial(s):
    has(get_editorial(s, f"{CONTEST}_a"), "Editorial")


def check_contests(s):
    sections, more = list_contests(s)
    ended = sections["Đã kết thúc"]
    assert len(ended) == 20 and more and all(c["id"] and c["name"] and c["length"] for c in ended), ended[:1]


def check_contest_problems(s):
    problems, _ = list_problems(s, CONTEST)
    assert len(problems) == 7 and all(p["code"].startswith(CONTEST) and p["points"] and p["time_limit"] for p in problems), problems[:1]


def check_ranking(s):
    has(get_ranking(s, CONTEST, top=1), "1959 người", "1. LeKienThanh69 | 9500 điểm", "Từng bài:")
    data = load_ranking(s, CONTEST)
    history = load_history(s, data["contest"])
    official = {p["id"]: p["rank"] for p in data["participations"]}
    wrong = [p["user"]["username"] for p in replay(data, history, history["duration"]) if official.get(p["id"]) != p["rank"]]
    assert not wrong, f"tính lại bảng xếp hạng bị sai {len(wrong)} người, ví dụ {wrong[:3]}"


def check_submissions(s):
    rows, more = problem_submissions(s, "post")
    assert len(rows) == 50 and more and all(r["id"].isdigit() and r["user"] and r["status"] and r["time"] for r in rows), rows[:1]


def check_logged_out(s):
    soup = BeautifulSoup(fetch(s, url_for("contest", CONTEST)), "html.parser")
    assert logged_out(soup), "không còn nhận ra trang đang chưa đăng nhập"
    has(contest_status(soup), "Contest is over")
    try:
        name = current_user(s)
    except VnoiError as e:
        assert str(e) == LOGIN_ERROR, e
    else:
        raise AssertionError(f"chưa đăng nhập mà đọc ra tài khoản {name!r}")


CHECKS = {
    "Tìm bài": check_search, "Đề thường và ví dụ": check_statement, "Đề PDF": check_pdf_statement,
    "Hình trong đề": check_pictures, "Lời giải": check_editorial, "Danh sách contest": check_contests,
    "Bài trong contest": check_contest_problems, "Bảng xếp hạng": check_ranking, "Danh sách bài nộp": check_submissions,
    "Nhận ra chưa đăng nhập": check_logged_out,
}


def main() -> int:
    s, broken, unreachable = session_with(""), 0, 0
    for name, check in CHECKS.items():
        for last in (False, True):
            try:
                check(s)
                print(f"OK    {name}", flush=True)
            except Exception as e:
                offline = isinstance(e, requests.RequestException) or isinstance(e, VnoiError) and e.status in BLOCKED
                if offline and not last:      # lỗi mạng thoáng qua: thử lại một lần
                    time.sleep(20)
                    continue
                broken, unreachable = broken + (not offline), unreachable + offline
                print(f"{'MẤT KẾT NỐI' if offline else 'HỎNG'}  {name}: {type(e).__name__}: {str(e)[:500]}", flush=True)
            break
        if unreachable == 2:                  # bị chặn thì trang nào cũng vậy, đừng gõ cửa tiếp
            print("Không vào được VNOI, bỏ qua các mục còn lại")
            break
    return 1 if broken else 2 if unreachable else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
