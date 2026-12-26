"""Nộp cả bộ lời giải: đối chiếu kỳ vọng, và không nộp trùng khi bị ngắt giữa chừng"""
import json
import os
import subprocess
import sys
import threading
import time

import pytest
import requests

from pages import batch, case, contest_page, graded, page, submit_form
from vnoi_mcp.session import VnoiError
from vnoi_mcp.setters import verify
from vnoi_mcp.setters.verify import load_manifest, preview_solutions, verify_solutions
from vnoi_mcp.submissions.submit import UncertainSubmission


GOOD = graded(batch(1, "50/50", case(1)), batch(2, "50/50", case(1)), score="100/100")
SLOW = graded(batch(1, "50/50", case(1)), batch(2, "0/50", case(1, "TLE")))
QUEUED = page("<h4>queued</h4>")
MANIFEST = """problem = "abc"
[solutions]
"std.cpp" = "AC"
"brute.cpp" = {B1 = "AC", B2 = ["TLE", "MLE"]}
"greedy.py" = {expect = "!AC", language = "pypy3"}
"""


@pytest.fixture
def judge(monkeypatch, tmp_path, fake, html):
    """Máy chấm giả: mỗi lần nộp được cấp một ID kế tiếp từ 101"""
    for name in ("std.cpp", "brute.cpp", "greedy.py"):
        (tmp_path / name).write_text(f"code {name}")
    (tmp_path / "s.toml").write_text(MANIFEST)

    class Judge:
        path, sent, lost = str(tmp_path / "s.toml"), [], None
        manifest, state = tmp_path / "s.toml", tmp_path / "s.state.json"
        session = fake({"/problem/abc/submit": submit_form(), "/user": '<a href="/submissions/user/me/">x</a>',
                        "/submission/101": GOOD, "/submission/102": SLOW, "/submission/103": SLOW,
                        "/submission/104": GOOD, "/problem/abc": html("problem.html")})

        def submit(self, s, problem, code, language):
            self.sent.append((code, language))
            return str(100 + len(self.sent))

        def run(self, **kwargs):
            return verify_solutions(self.session, self.path, **kwargs)

    j = Judge()
    j.sent = []
    monkeypatch.setattr(verify, "submit_problem", j.submit)
    monkeypatch.setattr(verify, "find_lost_submission", lambda *a: j.lost)
    return j


def test_everything_matches(judge):
    out = judge.run()
    assert out.startswith("Tất cả 3 lời giải khớp kỳ vọng")
    assert "✓ brute.cpp (102): TLE" in out and "| 102 (brute.cpp) | sai | TLE | AC | TLE |" in out
    assert judge.sent == [("code std.cpp", "cpp17"), ("code brute.cpp", "cpp17"), ("code greedy.py", "pypy3")]


def test_mismatch(judge):
    judge.session.routes["/submission/102"] = judge.session.routes["/submission/103"] = GOOD
    out = judge.run()
    assert out.startswith("2/3 lời giải KHÔNG khớp")
    assert "✗ brute.cpp (102): B2 mong đợi TLE hoặc MLE, thực tế AC" in out
    assert "✗ greedy.py (103): mong đợi !AC, thực tế AC" in out


def test_second_run_reuses_submissions_until_rerun(judge):
    judge.run()
    judge.run()
    assert len(judge.sent) == 3
    judge.session.routes.update({"/submission/105": SLOW, "/submission/106": SLOW})
    judge.run(rerun=True)
    assert len(judge.sent) == 6


def test_edited_solution_is_submitted_again(judge, tmp_path):
    judge.run()
    (tmp_path / "std.cpp").write_text("code moi")
    judge.run()
    assert [c for c, _ in judge.sent[3:]] == ["code moi"]


def test_out_of_time_then_resume(judge):
    judge.session.routes["/submission/101"] = [QUEUED, GOOD]
    out = judge.run(wait=0)
    assert out.startswith("CHƯA XONG: 0/3") and "Đang chấm std.cpp (submission 101)" in out
    for _ in range(3):                        # wait=0 vẫn phải tiến lên sau mỗi lần gọi
        out = judge.run(wait=0)
    assert out.startswith("Tất cả 3") and len(judge.sent) == 3


def test_interrupted_before_the_id_was_saved(judge, monkeypatch):
    def killed(*args):
        raise KeyboardInterrupt               # client tắt server đúng lúc đang nộp
    monkeypatch.setattr(verify, "submit_problem", killed)
    with pytest.raises(KeyboardInterrupt):
        judge.run()
    monkeypatch.setattr(verify, "submit_problem", judge.submit)
    judge.lost = "104"
    judge.run(wait=0)
    assert judge.sent == []                   # tìm lại bài cũ, không nộp lại


def test_the_start_time_follows_vnois_clock(judge, monkeypatch):
    """Đồng hồ máy nhanh 5 phút: ghi theo giờ máy thì lần gọi sau tưởng bài đã nộp là bài cũ, và nộp trùng"""
    get = judge.session.get

    def first_reply_tells_the_time(*args, **kwargs):
        judge.session.clock_skew = -300.0
        return get(*args, **kwargs)

    def killed(*args):
        raise KeyboardInterrupt
    monkeypatch.setattr(judge.session, "get", first_reply_tells_the_time)
    monkeypatch.setattr(verify, "submit_problem", killed)
    with pytest.raises(KeyboardInterrupt):
        judge.run()
    started = json.loads(judge.state.read_text())["solutions"]["std.cpp"]["started"]
    assert abs(started - (time.time() - 300)) < 30


def test_refusal_stops_the_whole_run(judge, monkeypatch):
    def refuse(*args):
        raise VnoiError("ĐÃ CHẶN")
    monkeypatch.setattr(verify, "submit_problem", refuse)
    with pytest.raises(VnoiError, match="Dừng ở std.cpp: ĐÃ CHẶN"):
        judge.run()


def test_compile_error_never_counts_as_an_expected_failure(judge):
    judge.session.routes["/submission/103"] = page("<h3>Compilation Error</h3><pre>x</pre>")
    assert "✗ greedy.py (103): mong đợi !AC, thực tế CE" in judge.run()


def test_broken_state_file_is_not_ignored(judge, tmp_path):
    (tmp_path / "s.state.json").write_text("{hong")
    with pytest.raises(VnoiError, match="bị hỏng"):
        judge.run()
    assert not judge.sent


def test_state_file_content(judge, tmp_path):
    judge.run()
    saved = json.loads((tmp_path / "s.state.json").read_text())
    assert saved["problem"] == "abc" and saved["solutions"]["std.cpp"]["id"] == "101"


@pytest.mark.parametrize("text, message", [
    ("problem = ", "Không đọc được"),
    ('problem = "abc"', "cần có problem"),
    ('problem = "abc"\n[solutions]\n"std.cpp" = "ACC"', "verdict không hợp lệ"),
    ('problem = "abc"\n[solutions]\n"std.cpp" = {b1 = "AC"}', "không hiểu 'b1'"),
    ('problem = "abc"\n[solutions]\n"std.cpp" = {language = "c"}', "chưa ghi verdict"),
    ('problem = "abc"\n[solutions]\n"thieu.cpp" = "AC"', "Không tìm thấy file"),
    ('problem = "abc"\n[solutions]\n"s.toml" = "AC"', "Chỉ nộp được file"),
    ('problem = "abc"\n[solutions]\n"std.cpp" = "AC"\n"./std.cpp" = "AC"', "giống hệt nhau"),
])
def test_bad_manifest(judge, tmp_path, text, message):
    (tmp_path / "s.toml").write_text(text)
    with pytest.raises(VnoiError, match=message):
        load_manifest(tmp_path / "s.toml")


# ---- không nộp trùng

def lose_the_reply(judge, monkeypatch):
    def lost(s, problem, code, language):
        judge.sent.append((code, language))
        raise UncertainSubmission("KHÔNG RÕ")
    monkeypatch.setattr(verify, "submit_problem", lost)
    with pytest.raises(VnoiError, match="Dừng ở std.cpp: KHÔNG RÕ"):
        judge.run()
    monkeypatch.setattr(verify, "submit_problem", judge.submit)


def test_unknown_submission_is_not_sent_again_right_away(judge, monkeypatch):
    lose_the_reply(judge, monkeypatch)
    with pytest.raises(VnoiError, match=r"chưa nộp lại để tránh trùng.*sau \d+ giây"):
        judge.run()
    assert len(judge.sent) == 1
    judge.session.clock_skew = 61.0           # hơn một phút sau mà lịch sử vẫn không có: chắc chắn chưa tới nơi
    judge.session.routes["/submission/104"] = SLOW
    judge.session.routes["/submission/102"] = GOOD
    judge.run()
    assert [code for code, _ in judge.sent] == ["code std.cpp", "code std.cpp", "code brute.cpp", "code greedy.py"]


def test_recovery_searches_the_same_language_and_skips_known_ids(judge, monkeypatch):
    judge.run(wait=0)
    seen = []
    monkeypatch.setattr(verify, "find_lost_submission", lambda s, *args: seen.append(args) or "102")
    state = json.loads(judge.state.read_text())
    digest = load_manifest(judge.manifest)[1][1].digest
    state["solutions"]["brute.cpp"] = {"digest": digest, "started": 5.0}
    judge.state.write_text(json.dumps(state))
    judge.run(wait=0)
    assert seen == [("abc", "code brute.cpp", "C++17", 5.0, {"101"})]


@pytest.mark.parametrize("error", [VnoiError("từ chối"), requests.ConnectionError("x")])
def test_refused_submission_can_be_retried_at_once(judge, monkeypatch, error):
    def refuse(*args):
        raise error
    monkeypatch.setattr(verify, "submit_problem", refuse)
    with pytest.raises(type(error)):
        judge.run()
    monkeypatch.setattr(verify, "submit_problem", judge.submit)
    assert judge.run().startswith("Tất cả 3") and len(judge.sent) == 3


def test_second_call_while_the_first_is_running(judge, monkeypatch):
    inside, leave = threading.Event(), threading.Event()

    def slow(*args):
        inside.set()
        leave.wait(20)
        return judge.submit(*args)
    monkeypatch.setattr(verify, "submit_problem", slow)
    first = threading.Thread(target=judge.run)
    first.start()
    inside.wait(20)
    try:
        for rerun in (False, True):
            with pytest.raises(VnoiError, match="lượt kiểm tra khác"):
                judge.run(rerun=rerun)
    finally:
        leave.set()
        first.join(20)
    assert len(judge.sent) == 3 and judge.run().startswith("Tất cả 3") and len(judge.sent) == 3


def test_lock_works_between_processes_and_dies_with_them(judge, tmp_path):
    code = ("import sys, time, pathlib\nfrom vnoi_mcp.setters import verify\nwith verify._only_one_run(pathlib.Path(sys.argv[1])):\n"
            "    print('locked', flush=True)\n    time.sleep(60)")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    other = subprocess.Popen([sys.executable, "-c", code, judge.path], stdout=subprocess.PIPE, text=True, cwd=root,
                             env={**os.environ, "PYTHONPATH": root})
    try:
        assert other.stdout.readline().strip() == "locked"
        with pytest.raises(VnoiError, match="lượt kiểm tra khác"):
            judge.run()
    finally:
        other.kill()
        other.communicate()
    deadline = time.monotonic() + 10          # Windows có thể nhả khóa chậm một chút
    while True:
        try:
            out = judge.run()
            break
        except VnoiError:
            assert time.monotonic() < deadline
    assert out.startswith("Tất cả 3")


def test_state_file_leaves_other_files_alone(judge, tmp_path):
    (tmp_path / "s.state.json.tmp").write_text("cua toi")
    judge.run()
    assert (tmp_path / "s.state.json.tmp").read_text() == "cua toi"
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".s.state.json")]


# ---- xem trước

def test_preview_submits_nothing(judge, tmp_path):
    out = preview_solutions(judge.session, judge.path)
    assert out.startswith("CHƯA NỘP GÌ. Bài abc, tài khoản me: ") and "tối đa 3 submission thật cho 3 lời giải" in out
    assert "- std.cpp | C++17 | mong đợi AC | nộp mới" in out
    assert "- brute.cpp | C++17 | mong đợi B1 AC, B2 TLE hoặc MLE | nộp mới" in out
    assert "- greedy.py | ✗ Bài này không nhận ngôn ngữ 'pypy3'" in out
    assert not judge.sent and not judge.state.exists()
    judge.run()
    assert "tối đa 0 submission" in preview_solutions(judge.session, judge.path)
    assert "dùng lại submission 101" in preview_solutions(judge.session, judge.path)
    assert "tối đa 3 submission" in preview_solutions(judge.session, judge.path, rerun=True) and len(judge.sent) == 3


def test_preview_warns_about_a_running_contest(judge):
    judge.session.routes["/problem/abc/submit"] = submit_form("cup")
    judge.session.routes["/contest/cup"] = contest_page("You have 1:00 remaining.")
    with pytest.raises(VnoiError, match="ĐÃ CHẶN"):
        preview_solutions(judge.session, judge.path)


# ---- lời giải chỉ ghi kỳ vọng cho một phần

@pytest.mark.parametrize("expect, role", [
    ('"AC"', "đúng"), ('{expect = "AC", B1 = "AC"}', "đúng"), ('{B1 = "AC"}', "chưa rõ"), ('["AC", "TLE"]', "chưa rõ"),
    ('{B1 = "AC", B2 = "TLE"}', "sai"), ('"!AC"', "sai")])
def test_role(judge, tmp_path, expect, role):
    (tmp_path / "s.toml").write_text(f'problem = "abc"\n[solutions]\n"std.cpp" = {expect}\n')
    assert load_manifest(judge.manifest)[1][0].role == role
    if role == "chưa rõ":
        out = judge.run()
        assert "| 101 (std.cpp) | chưa rõ | AC |" in out and "cần thêm test" not in out


def test_preview_says_when_the_form_is_closed(judge):
    judge.session.routes["/problem/abc/submit"] = submit_form(closed="This problem does not have test data.")
    with pytest.raises(VnoiError, match="does not have test data"):
        preview_solutions(judge.session, judge.path)


def test_pretest_match_is_provisional(judge):
    judge.session.routes["/submission/101"] = GOOD.replace("Execution Results", "Pretest Execution Results")
    assert judge.run().startswith("Tất cả 3 lời giải khớp kỳ vọng (MỚI TRÊN PRETEST")


def test_unreadable_history_never_leads_to_a_second_submission(judge, monkeypatch):
    lose_the_reply(judge, monkeypatch)
    def unreadable(*args):
        raise VnoiError("không đọc được giờ nộp")
    monkeypatch.setattr(verify, "find_lost_submission", unreadable)
    judge.session.clock_skew = 3600.0         # chờ bao lâu cũng không tự nộp lại
    with pytest.raises(VnoiError, match="không đọc được giờ nộp"):
        judge.run()
    assert len(judge.sent) == 1
