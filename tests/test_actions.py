"""Vào/rời contest ảo và hủy bài đang chấm"""
import pytest
import requests

from pages import PENDING, case, contest_page, graded, page
from vnoi_contest import join_virtual, leave_virtual
from vnoi_session import BASE_URL, VnoiError
from vnoi_submit import abort_submission

OVER = contest_page("Contest is over.", button="join")
INSIDE = contest_page("Participating virtually, <span>3:20:00</span> remaining.", inside="cup", button="leave")
LEFT = contest_page("Contest is over.", button="join")
REDIRECT = (302, {"Location": "/contest/cup"}, "")


def test_join(fake):
    s = fake({"/contest/cup": [OVER, INSIDE]}, REDIRECT)
    assert join_virtual(s, "cup") == "Đã vào contest ảo cup: Participating virtually, 3:20:00 remaining."
    url, sent = s.posts[0]
    assert url == f"{BASE_URL}/contest/cup/join" and sent["data"] == {"csrfmiddlewaretoken": "tok"}


def test_join_twice_does_not_start_a_new_run(fake):
    s = fake({"/contest/cup": INSIDE}, REDIRECT)
    assert "Đang ở trong" in join_virtual(s, "cup") and not s.posts


@pytest.mark.parametrize("html, message", [
    (contest_page("Contest ends in 1:00.", button="join"), "đã kết thúc"),
    (contest_page("Starting in 1:00.", button="join"), "đã kết thúc"),
    (contest_page("Contest is over.", inside="khac", button="join"), "đang ở trong contest khac"),
    (contest_page("Contest is over."), "không cho tham gia ảo"),
    (contest_page("Contest is over.", login=False), "cookie hết hạn"),
])
def test_join_refused_without_posting(fake, html, message):
    s = fake({"/contest/cup": html}, REDIRECT)
    with pytest.raises(VnoiError, match=message):
        join_virtual(s, "cup")
    assert not s.posts


@pytest.mark.parametrize("reply, message", [
    ((200, {}, "<main><pre>Virtual joining is not allowed</pre></main>"), "Virtual joining is not allowed"),
    ((200, {}, '<form><input name="access_code"></form>'), "mã truy cập"),
    ((200, {}, '<div id="contest-terms">...</div>'), "điều khoản"),
    (REDIRECT, "Chưa vào được"),              # 302 nhưng thật ra chưa vào
    (requests.ReadTimeout("x"), "Mất kết nối"),
])
def test_join_not_confirmed(fake, reply, message):
    s = fake({"/contest/cup": OVER}, reply)
    with pytest.raises(VnoiError, match=message):
        join_virtual(s, "cup")
    assert len(s.posts) == 1


def test_join_succeeds_even_if_the_reply_is_lost(fake):
    s = fake({"/contest/cup": [OVER, INSIDE]}, requests.ReadTimeout("x"))
    assert join_virtual(s, "cup").startswith("Đã vào") and len(s.posts) == 1


def test_leave(fake):
    s = fake({"/user": INSIDE, "/contest/cup": [INSIDE, LEFT]}, REDIRECT)
    assert leave_virtual(s) == "Đã rời contest ảo cup" and s.posts[0][0] == f"{BASE_URL}/contest/cup/leave"
    assert "không ở trong contest nào" in leave_virtual(fake({"/user": "<p></p>"}))
    with pytest.raises(VnoiError, match="Chưa rời được"):
        leave_virtual(fake({"/user": INSIDE, "/contest/cup": INSIDE}, REDIRECT))


@pytest.mark.parametrize("status", ["You have 1:00 remaining.", "Contest ends in 1:00.", "Spectating, contest ends in 1:00.", "lạ"])
def test_cannot_leave_a_live_contest(fake, status):
    live = contest_page(status, inside="cup", button="leave")
    s = fake({"/user": live, "/contest/cup": live}, REDIRECT)
    with pytest.raises(VnoiError, match="đang diễn ra"):
        leave_virtual(s)
    assert not s.posts


QUEUED = page("<h4>queued</h4>", after=PENDING)
ABORTED = page("<h3>Execution Results</h3><br><b>Submission aborted!</b>")
NOT_RUN = page('<h3>Execution Results</h3><div class="alert">no tests available</div>')


@pytest.mark.parametrize("after, expected", [
    (ABORTED, "Đã hủy submission 9"), (NOT_RUN, "Đã hủy submission 9"),
    (graded(case(1)), "đã chấm xong (AC) trước khi kịp hủy"), (QUEUED, "Chưa xác nhận được")])
def test_abort(fake, after, expected):
    s = fake({"/submission/9": [QUEUED, after]}, (302, {"Location": "/submission/9"}, ""))
    assert expected in abort_submission(s, "9")
    assert [p[0] for p in s.posts] == [f"{BASE_URL}/submission/9/abort"]


@pytest.mark.parametrize("html, message", [
    (graded(case(1)), "đã chấm xong"), (page("<h4>queued</h4>"), "không có quyền"), ("LOGIN", "cookie hết hạn")])
def test_abort_refused_without_posting(fake, html, message):
    s = fake({"/submission/9": html}, REDIRECT)
    with pytest.raises(VnoiError, match=message):
        abort_submission(s, "9")
    assert not s.posts


def test_abort_forbidden_by_vnoi(fake):
    s = fake({"/submission/9": QUEUED}, (403, {}, "<h1>403</h1>"))
    with pytest.raises(VnoiError, match="không cho hủy"):
        abort_submission(s, "9")
