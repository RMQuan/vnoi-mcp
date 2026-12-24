"""Vào/rời contest, hủy bài, chấm lại, tải bộ test"""
import io
import zipfile
from types import SimpleNamespace

import pytest
import requests

from pages import PENDING, case, contest_page, graded, page
from vnoi_contest import join_contest, leave_contest
from vnoi_session import BASE_URL, VnoiError
from vnoi_setter import download_package, rejudge
from vnoi_submit import abort_submission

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


REJUDGE = ('<form action="/widgets/rejudge" method="post"><input name="csrfmiddlewaretoken" value="tok">'
           '<input type="hidden" name="id" value="9"></form>')
EDITABLE = graded(case(1, "WA")) + REJUDGE


def test_rejudge(fake):
    s = fake({"/submission/9": EDITABLE}, (302, {"Location": "/submission/9"}, ""))
    assert "Đã yêu cầu chấm lại submission 9 (kết quả cũ: WA | 50/100)" in rejudge(s, "9")
    url, sent = s.posts[0]
    assert url == f"{BASE_URL}/widgets/rejudge"
    assert sent["data"] == {"csrfmiddlewaretoken": "tok", "id": "9", "path": "/submission/9"}


@pytest.mark.parametrize("html, reply, message, posts", [
    (graded(case(1)), REDIRECT, "không có quyền", 0),
    (QUEUED + REJUDGE, REDIRECT, "đang được chấm", 0),
    (EDITABLE, (403, {}, "<h1>403</h1>"), "không cho chấm lại", 1),
    (EDITABLE, requests.ReadTimeout("x"), "KHÔNG RÕ", 1),
])
def test_rejudge_refused(fake, html, reply, message, posts):
    s = fake({"/submission/9": html}, reply)
    with pytest.raises(VnoiError, match=message):
        rejudge(s, "9")
    assert len(s.posts) == posts


class Download:
    """Session giả chỉ trả về một file"""
    def __init__(self, body=b"", status=200, kind="application/zip", url=BASE_URL):
        self.reply = SimpleNamespace(url=url, status_code=status, headers={"Content-Type": kind},
                                     iter_content=lambda n: [body[i:i + n] for i in range(0, len(body), n)])

    def get(self, url, **kwargs):
        assert url == f"{BASE_URL}/problem/abc/download/package" and kwargs["stream"]
        return self

    def __enter__(self):
        return self.reply

    def __exit__(self, *args):
        pass


def package(*names):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name in names:
            z.writestr(name, "x")
    return buffer.getvalue()


def test_download(tmp_path):
    out = download_package(Download(package("tests.zip", "statement_pdf_error.txt")), "abc", str(tmp_path))
    assert "gồm: tests.zip" in out and "⚠ VNOI báo lỗi khi đóng gói, xem: statement_pdf_error.txt" in out
    saved = tmp_path / "abc_package.zip"
    assert zipfile.is_zipfile(saved) and list(tmp_path.iterdir()) == [saved]
    with pytest.raises(VnoiError, match="không ghi đè"):
        download_package(Download(package("khac")), "abc", str(tmp_path))


@pytest.mark.parametrize("session, message", [
    (Download(status=404), "không phải tác giả"),
    (Download(url=f"{BASE_URL}/accounts/login/?next=/x"), "cookie hết hạn"),
    (Download(kind="application/json", status=500), "không trả về file zip"),
    (Download(b"khong phai zip"), "bị hỏng"),
])
def test_download_failure_leaves_nothing_behind(tmp_path, session, message):
    with pytest.raises(VnoiError, match=message):
        download_package(session, "abc", str(tmp_path))
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("code, folder", [("../x", None), ("abc", "tuong/doi"), ("abc", "/khong/co/thu/muc")])
def test_download_bad_arguments(tmp_path, code, folder):
    with pytest.raises(VnoiError):
        download_package(None, code, folder or str(tmp_path))


def test_leaving_is_not_assumed_when_the_session_expires(fake):
    logged_out = contest_page("Contest is over.", login=False)
    s = fake({"/user": VIRTUAL, "/contest/cup": [VIRTUAL, VIRTUAL, logged_out]}, (403, {}, ""))
    with pytest.raises(VnoiError, match="KHÔNG RÕ đã rời"):
        leave_contest(s)


@pytest.mark.parametrize("hard_links", [True, False])
def test_download_never_touches_other_files(tmp_path, monkeypatch, hard_links):
    if not hard_links:                        # ổ exFAT, ổ mạng
        def no_links(*args):
            raise OSError("không hỗ trợ")
        monkeypatch.setattr("os.link", no_links)
    (tmp_path / "abc_package.zip.part").write_text("cua toi")
    download_package(Download(package("a")), "abc", str(tmp_path))
    assert (tmp_path / "abc_package.zip.part").read_text() == "cua toi" and len(list(tmp_path.iterdir())) == 2

    target = tmp_path / "abc_package.zip"
    target.unlink()
    slow = Download(package("a"))

    def chunks(size):
        target.write_text("cua toi")          # file đích xuất hiện trong lúc đang tải
        yield package("a")
    slow.reply.iter_content = chunks
    with pytest.raises(VnoiError, match="không ghi đè"):
        download_package(slow, "abc", str(tmp_path))
    assert target.read_text() == "cua toi" and len(list(tmp_path.iterdir())) == 2
