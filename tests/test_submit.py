from datetime import datetime, timedelta, timezone

import pytest
import requests

from pages import NOT_RUN, PENDING, case, contest_page, graded, page, submit_form
from vnoi_mcp import server
from vnoi_mcp.session import BASE_URL, VnoiError
from vnoi_mcp.submissions.submit import UncertainSubmission, abort_submission, find_lost_submission, read_source, submit_problem


FORM = "/problem/abc/submit"
OK = (302, {"Location": "/submission/123"}, "")
CODE = "int main(){}\n"


FILTER = '<select id="language"><option value="CPP17">C++17</option><option value="CPP20">C++20</option></select>'


def history(seconds_ago=0, sid="777"):
    when = (datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)).isoformat()
    return {
        "/user": '<a href="/submissions/user/me/">View</a>',
        "/problem/abc/submissions/me/": f'{FILTER}<div class="submission-row" id="{sid}"><span data-iso="{when}"></span></div>',
        f"/src/{sid}/raw": CODE.replace("\n", "\r\n"),
    }


@pytest.mark.parametrize("language, expected", [
    ("cpp17", "4"), ("C++20", "14"), ("4", "4"), ("Python 3", "9"), ("pascal", "30")])
def test_submit_and_language(fake, language, expected):
    s = fake({FORM: submit_form()}, OK)
    assert submit_problem(s, "abc", CODE, language) == "123"
    assert s.posts[0][1]["data"] == {"csrfmiddlewaretoken": "tok", "source": CODE, "language": expected, "judge": ""}


@pytest.mark.parametrize("language", ["rust", "99", "brainf"])
def test_unavailable_language_is_refused_before_posting(fake, language):
    s = fake({FORM: submit_form()}, OK)
    with pytest.raises(VnoiError, match=r"C\+\+17 \(ID 4\)"):
        submit_problem(s, "abc", CODE, language)
    assert not s.posts


def test_expired_cookie(fake):
    with pytest.raises(VnoiError, match="cookie hết hạn"):
        submit_problem(fake({FORM: "LOGIN"}), "abc", CODE)
    with pytest.raises(VnoiError, match="cookie hết hạn"):
        submit_problem(fake({FORM: submit_form()}, (302, {"Location": "/accounts/login/?next=/x"}, "")), "abc", CODE)


def test_rejection_shows_reason(fake):
    s = fake({FORM: submit_form()}, (200, {}, '<ul class="errorlist"><li>Source quá dài</li></ul>'))
    with pytest.raises(VnoiError, match="từ chối.*Source quá dài"):
        submit_problem(s, "abc", CODE)
    s = fake({FORM: submit_form()}, (429, {}, "<h1>You submitted too many submissions.</h1>"))
    with pytest.raises(VnoiError, match="429.*too many"):
        submit_problem(s, "abc", CODE)


LOST = [requests.ReadTimeout("x"), (502, {}, "bad gateway"), (302, {"Location": "/notice?next=/submission/999"}, ""),
        (302, {"Location": "https://evil.example/submission/999"}, "")]


@pytest.mark.parametrize("reply", LOST)
def test_lost_response_recovers_id_from_history(fake, reply):
    s = fake({FORM: submit_form(), **history()}, reply)
    assert submit_problem(s, "abc", CODE) == "777" and len(s.posts) == 1
    assert s.params[-2] == {"language": "CPP17"}           # chỉ tìm trong các bài cùng ngôn ngữ


@pytest.mark.parametrize("routes, code", [
    (history(seconds_ago=1800), CODE),        # bài cũ, không phải lần nộp này
    (history(seconds_ago=70), CODE),          # cùng code nhưng nộp trước đó một phút
    (history(), "code khác"),                 # vừa nộp nhưng là code khác
    ({"/user": requests.ConnectionError("x")}, CODE),
])
def test_lost_response_is_reported_as_unknown(fake, routes, code):
    s = fake({FORM: submit_form(), **routes}, requests.ConnectionError("x"))
    with pytest.raises(UncertainSubmission, match="KHÔNG RÕ.*ĐỪNG nộp lại"):
        submit_problem(s, "abc", code)
    assert len(s.posts) == 1                  # không bao giờ tự nộp lại


@pytest.mark.parametrize("status", ["You have 1:00 remaining.", "Contest ends in 1:00.", "Starting in 1:00.",
                                    "chữ lạ"])
def test_live_contest_is_blocked(fake, monkeypatch, status):
    routes = {FORM: submit_form("cup"), "/contest/cup": contest_page(status)}
    s = fake(routes, OK)
    with pytest.raises(VnoiError, match="ĐÃ CHẶN"):
        submit_problem(s, "abc", CODE)
    assert not s.posts
    monkeypatch.setenv("VNOI_ALLOW_CONTEST", "khac, cup")
    assert submit_problem(s, "abc", CODE) == "123"


@pytest.mark.parametrize("status", ["Contest is over.", "Participating virtually, 1:00 remaining.",
                                    "Spectating, contest ends in 1:00."])
def test_not_competing_is_allowed(fake, status):
    s = fake({FORM: submit_form("cup"), "/contest/cup": contest_page(status)}, OK)
    assert submit_problem(s, "abc", CODE) == "123"


def test_read_source(tmp_path, monkeypatch):
    sol = tmp_path / "sol.PY"
    sol.write_text("print('đ')", encoding="utf-8")
    assert read_source(str(sol)) == ("print('đ')", "python3")

    secret = tmp_path / ".env"
    secret.write_text("VNOI_SESSION=bi-mat")
    link = tmp_path / "trick.cpp"
    link.symlink_to(secret)
    for bad in (secret, link, tmp_path / "none.cpp"):
        with pytest.raises(VnoiError):
            read_source(str(bad))
    with pytest.raises(VnoiError, match="tuyệt đối"):
        read_source("sol.cpp")
    monkeypatch.setenv("VNOI_SUBMIT_DIR", str(tmp_path / "chi-o-day"))
    with pytest.raises(VnoiError, match="ngoài thư mục"):
        read_source(str(sol))


def test_submit_tool_end_to_end(fake, monkeypatch, tmp_path):
    sol = tmp_path / "sol.cpp"
    sol.write_text(CODE)
    s = fake({FORM: submit_form(), "/submission/123": graded(case(1), score="1/1")}, OK)
    monkeypatch.setattr(server, "make_session", lambda **kw: s)
    assert server.vnoi_submit("abc", file_path=str(sol)).startswith("Submission 123: AC | 1/1 điểm")
    assert "đúng một trong hai" in server.vnoi_submit("abc")
    assert "đúng một trong hai" in server.vnoi_submit("abc", code="x", file_path=str(sol))
    s.routes["/submission/123"] = (500, "<h1>lỗi</h1>")
    out = server.vnoi_submit("abc", code=CODE)
    assert "KHÔNG nộp lại" in out and "ID 123" in out


def test_lost_submission_is_dated_by_vnoi_clock(fake):
    s = fake({FORM: submit_form(), **history(seconds_ago=600)}, requests.ReadTimeout("x"))
    s.clock_skew = -600.0                     # đồng hồ máy này chạy nhanh 10 phút so với VNOI
    assert submit_problem(s, "abc", CODE) == "777"


def test_lost_submission_skips_ids_of_other_files(fake):
    assert find_lost_submission(fake(history()), "abc", CODE, "C++17", 0) == "777"
    assert find_lost_submission(fake(history()), "abc", CODE, "C++17", 0, skip={"777"}) is None


def test_history_that_cannot_be_read_to_the_end_is_not_a_no(fake):
    routes = history()
    routes["/problem/abc/submissions/me/"] += '<ul class="pagination"><li><a href="2">»</a></li></ul>'
    with pytest.raises(VnoiError, match="quá nhiều bài nộp"):
        find_lost_submission(fake(routes), "abc", "code khác", "C++17", 0)


@pytest.mark.parametrize("form, message", [
    (dict(closed="This problem does not have test data."), "This problem does not have test data"),
    (dict(closed="No judge is available for this problem."), "No judge is available"),
    (dict(no_attempts_left=True), "hết lượt nộp"),
])
def test_closed_form_is_not_posted(fake, form, message):
    s = fake({FORM: submit_form(**form)}, OK)
    with pytest.raises(VnoiError, match=f"Chưa nộp: .*{message}"):
        submit_problem(s, "abc", CODE)
    assert not s.posts


def test_history_without_times_is_not_a_no(fake):
    routes = history()
    routes["/problem/abc/submissions/me/"] = routes["/problem/abc/submissions/me/"].replace("data-iso", "data-khac")
    with pytest.raises(VnoiError, match="không đọc được giờ nộp"):
        find_lost_submission(fake(routes), "abc", CODE, "C++17", 0)
    assert find_lost_submission(fake(routes), "abc", CODE, "C++17", 0, skip={"777"}) is None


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
    s = fake({"/submission/9": html}, (302, {"Location": "/contest/cup"}, ""))
    with pytest.raises(VnoiError, match=message):
        abort_submission(s, "9")
    assert not s.posts


def test_abort_forbidden_by_vnoi(fake):
    s = fake({"/submission/9": QUEUED}, (403, {}, "<h1>403</h1>"))
    with pytest.raises(VnoiError, match="không cho hủy"):
        abort_submission(s, "9")
