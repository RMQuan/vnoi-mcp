"""Vào/rời contest, hủy bài"""
import pytest
import requests

from pages import NOT_RUN, PENDING, case, contest_page, graded, page
from vnoi_mcp.contest import join_contest, leave_contest
from vnoi_mcp.session import BASE_URL, VnoiError
from vnoi_mcp.submit import abort_submission

OVER = contest_page("Contest is over.", button="join")
VIRTUAL = contest_page("Participating virtually, <span>3:20:00</span> remaining.", inside="cup", button="leave")
SPECTATING = contest_page("Spectating, contest ends in 1:00.", inside="cup", button="leave")
COMPETING = contest_page("You have 1:00 remaining.", inside="cup", button="leave")
AS_TESTER = contest_page("Contest ends in 1:00.", button="join", label="Spectate contest")
AS_CONTESTANT = contest_page("Contest ends in 1:00.", button="join", label="Join contest")
REDIRECT = (302, {"Location": "/contest/cup"}, "")


@pytest.mark.parametrize("before, after, status", [
    (OVER, VIRTUAL, "Participating virtually, 3:20:00 remaining."),
    (AS_TESTER, SPECTATING, "Spectating"),
    (contest_page("Starting in 1:00.", button="join", label="Spectate contest"), SPECTATING, "Spectating"),
])
def test_join(fake, before, after, status):
    s = fake({"/contest/cup": [before, after]}, REDIRECT)
    assert join_contest(s, "cup").startswith(f"Đã vào contest cup: {status}")
    url, sent = s.posts[0]
    assert url == f"{BASE_URL}/contest/cup/join" and sent["data"] == {"csrfmiddlewaretoken": "tok"}


def test_competing_needs_the_owners_permission(fake, monkeypatch):
    s = fake({"/contest/cup": [AS_CONTESTANT, COMPETING]}, REDIRECT)
    with pytest.raises(VnoiError, match="thi chính thức.*VNOI_ALLOW_CONTEST=cup"):
        join_contest(s, "cup")
    assert not s.posts
    monkeypatch.setenv("VNOI_ALLOW_CONTEST", "cup")
    s = fake({"/contest/cup": [AS_CONTESTANT, COMPETING]}, REDIRECT)
    assert join_contest(s, "cup") == "Đã vào contest cup: You have 1:00 remaining."


def test_join_twice_does_not_start_a_new_run(fake):
    s = fake({"/contest/cup": VIRTUAL}, REDIRECT)
    assert "Đang ở trong" in join_contest(s, "cup") and not s.posts


@pytest.mark.parametrize("html, message", [
    (contest_page("Starting in 1:00."), "chưa kết thúc"),
    (contest_page("Contest is over.", inside="khac", button="join"), "đang ở trong contest khac"),
    (contest_page("Contest is over."), "không cho tài khoản này vào"),
    (contest_page("Contest is over.", login=False), "cookie hết hạn"),
])
def test_join_refused_without_posting(fake, html, message):
    s = fake({"/contest/cup": html}, REDIRECT)
    with pytest.raises(VnoiError, match=message):
        join_contest(s, "cup")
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
        join_contest(s, "cup")
    assert len(s.posts) == 1


def test_join_succeeds_even_if_the_reply_is_lost(fake):
    s = fake({"/contest/cup": [OVER, VIRTUAL]}, requests.ReadTimeout("x"))
    assert join_contest(s, "cup").startswith("Đã vào") and len(s.posts) == 1


@pytest.mark.parametrize("inside", [VIRTUAL, SPECTATING])
def test_leave(fake, inside):
    s = fake({"/user": inside, "/contest/cup": [inside, inside, OVER]}, REDIRECT)
    assert leave_contest(s) == "Đã rời contest cup" and s.posts[0][0] == f"{BASE_URL}/contest/cup/leave"
    with pytest.raises(VnoiError, match="Chưa rời được"):
        leave_contest(fake({"/user": inside, "/contest/cup": inside}, REDIRECT))


def test_leave_when_not_in_a_contest(fake):
    assert "không ở trong contest nào" in leave_contest(fake({"/user": "<p></p>"}))


@pytest.mark.parametrize("html", [COMPETING, contest_page("chữ lạ", inside="cup", button="leave")])
def test_cannot_leave_while_competing(fake, monkeypatch, html):
    s = fake({"/user": html, "/contest/cup": html}, REDIRECT)
    with pytest.raises(VnoiError, match="đang thi chính thức"):
        leave_contest(s)
    assert not s.posts
    monkeypatch.setenv("VNOI_ALLOW_CONTEST", "cup")
    assert leave_contest(fake({"/user": html, "/contest/cup": [html, OVER]}, REDIRECT)) == "Đã rời contest cup"


QUEUED = page("<h4>queued</h4>", after=PENDING)
ABORTED = page("<h3>Execution Results</h3><br><b>Submission aborted!</b>")


@pytest.mark.parametrize("after, expected", [
    (ABORTED, "Đã hủy submission 9"), (NOT_RUN, "Đã hủy submission 9"),
    (graded(case(1)), "đã chấm xong (AC) trước khi kịp hủy"), (QUEUED, "Chưa xác nhận được")])
def test_abort(fake, after, expected):
    s = fake({"/submission/9": [QUEUED, after]}, (302, {"Location": "/submission/9"}, ""))
    assert expected in abort_submission(s, "9")
    assert [p[0] for p in s.posts] == [f"{BASE_URL}/submission/9/abort"]


@pytest.mark.parametrize("html, message", [
    (graded(case(1)), "đã chấm xong"), (NOT_RUN, "có thể đã bị hủy"), (page("<h4>queued</h4>"), "không có quyền"), ("LOGIN", "cookie hết hạn")])
def test_abort_refused_without_posting(fake, html, message):
    s = fake({"/submission/9": html}, REDIRECT)
    with pytest.raises(VnoiError, match=message):
        abort_submission(s, "9")
    assert not s.posts


def test_abort_forbidden_by_vnoi(fake):
    s = fake({"/submission/9": QUEUED}, (403, {}, "<h1>403</h1>"))
    with pytest.raises(VnoiError, match="không cho hủy"):
        abort_submission(s, "9")


def test_leaving_is_not_assumed_when_the_session_expires(fake):
    logged_out = contest_page("Contest is over.", login=False)
    s = fake({"/user": VIRTUAL, "/contest/cup": [VIRTUAL, VIRTUAL, logged_out]}, (403, {}, ""))
    with pytest.raises(VnoiError, match="KHÔNG RÕ đã rời"):
        leave_contest(s)
