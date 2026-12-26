import pytest

from vnoi_mcp import server
from vnoi_mcp.contests.listing import list_contests, list_problems
from vnoi_mcp.session import VnoiError


def test_contest_problems(html, fake):
    problems, notices = list_problems(fake({"/contest/c": html("contest.html")}), "c")
    assert problems[0] == {"label": "1", "code": "vnoicup25_r1_a", "name": "Upin and Ipin", "time_limit": "1.0",
                           "memory_limit": "256M", "points": "500", "progress": None, "editorial": True}
    assert notices == []
    assert problems[2]["time_limit"] == "1.5"


def test_contest_problems_logged_in_icpc(fake):
    """Đăng nhập: thêm cột ✓ có link submissions. ICPC: không có cột Points."""
    assert list_problems(fake({"/contest/c": ICPC}), "c")[0][0] == {
        "label": "A", "code": "aa", "name": "Bài aa", "time_limit": "2.0", "memory_limit": "512M", "points": None,
        "progress": "đã AC", "editorial": False}


def _row(label, code, icon):
    return (f'<tr><td>{label}</td><td><a href="/problem/{code}/submissions/me/"><i class="{icon}"></i></a></td>'
            f'<td><a href="/problem/{code}">Bài {code}</a></td><td>2.0</td><td>512M</td></tr>')


# Dựng theo templates/contest/contest.html của VNOJ
ICPC = ('<div class="contest-problems"><table><thead><tr><th>#</th><th><i class="fa fa-check"></i></th><th>Problem</th>'
        '<th>Time limit</th><th>Memory limit</th></tr></thead><tbody>'
        + _row("A", "aa", "solved-problem-color fa fa-check-circle") + _row("B", "bb", "attempted-problem-color fa fa-lock")
        + _row("C", "cc", "unsolved-problem-color fa fa-lock") + "</tbody></table></div>")
NOTICE = ('<div class="contest-clartifications"><table id="contest-clartifications"><thead><tr><th>When</th><th>Problem</th>'
          '<th>Description</th></tr></thead><tbody><tr><td>Dec. 26, 2026, 9:05</td><td><a href="/problem/bb">Bài bb</a></td>'
          '<td><p>Giới hạn đúng là ~n \\le 10^5~, xem <a href="/post/1">ở đây</a></p></td></tr>'
          '<tr><td colspan="3">dòng lạ</td></tr></tbody></table></div>')


def test_contest_progress_and_notices(html, fake, monkeypatch):
    s = fake({"/contest/c": ICPC + NOTICE, "/contest/old": html("contest.html")})
    monkeypatch.setattr(server, "make_session", lambda **kwargs: s)
    text = server.vnoi_list_problems("c")
    assert text.startswith("[Nội dung lấy từ VNOI") and text.split("\n\n", 1)[1].splitlines() == [
        "A | aa | Bài aa | 2.0s | 512M | đã AC", "B | bb | Bài bb | 2.0s | 512M | đã nộp, chưa AC",
        "C | cc | Bài cc | 2.0s | 512M | chưa nộp", "", "Thông báo của ban tổ chức:",
        "- Dec. 26, 2026, 9:05 | Bài bb | Giới hạn đúng là ~n \\le 10^5~, xem [ở đây](https://oj.vnoi.info/post/1)"]
    assert len(s.gets) == 1
    assert server.vnoi_list_problems("old").splitlines()[0] == (
        "1 | vnoicup25_r1_a | Upin and Ipin | 1.0s | 256M | 500đ | có lời giải")


# ---- danh sách contest

def test_contest_list(html, fake, monkeypatch):
    s = fake({"/contests/": html("contests.html")})
    found, more = list_contests(s)
    assert more and [len(found[name]) for name in ("Bạn đang thi", "Đang diễn ra", "Sắp tới", "Đã kết thúc")] == [0, 2, 1, 2]
    assert found["Đang diễn ra"][0] == {
        "id": "vr_counting", "name": "VOI Revision - Counting", "start": "Dec 6, 2026, 20:00", "length": "25 days long",
        "countdown": "Ends in 6 days 19:23:20", "labels": [], "users": [513, 60]}
    # Contest có cửa sổ riêng cho từng người thì VNOI ghi cả giờ mở lẫn giờ đóng
    assert found["Sắp tới"][0]["start"] == "Jan 2, 2027, 8:00 - Jan 3, 2027, 8:00"
    assert found["Sắp tới"][0]["length"] == "3 hours window" and found["Sắp tới"][0]["labels"] == ["rated", "VNOI Cup"]
    assert found["Đã kết thúc"][0]["labels"] == ["ICPC"] and found["Đã kết thúc"][0]["countdown"] == ""
    monkeypatch.setattr(server, "make_session", lambda login=True: s)
    out = server.vnoi_list_contests()
    assert out.startswith("Đang diễn ra:\nvr_counting | VOI Revision - Counting | bắt đầu Dec 6, 2026, 20:00 | 25 days long | "
                          "Ends in 6 days 19:23:20 | 513 người thi, 60 thi ảo\n")
    assert "\n\nĐã kết thúc:\nicpc26_regional | " in out and out.endswith("(Còn contest cũ hơn: page=2)")


def test_contest_list_filters(html, fake):
    """VNOI chỉ lọc phần đã kết thúc, các phần khác tool phải tự lọc"""
    def ids(**filters):
        s = fake({"/contests/": html("contests.html")})
        found, _ = list_contests(s, **filters)
        return s.params[-1], [c["id"] for name in ("Đang diễn ra", "Sắp tới") for c in found[name]]
    assert ids(query="VR_") == ({"search": "VR_", "page": 1}, ["vr_counting", "vr_heuristic"])
    assert ids(query="heuristic")[1] == ["vr_heuristic"]
    assert ids(tag="vnoi cup") == ({"search": "", "page": 1, "tag": "3"}, ["cup27"])
    assert ids(page=2)[1] == []
    with pytest.raises(VnoiError, match="Không có nhãn contest"):
        ids(tag="abc")
