"""Nộp cả bộ lời giải: đối chiếu kỳ vọng, và không nộp trùng khi bị ngắt giữa chừng"""
import json

import pytest

import vnoi_verify
from pages import batch, case, graded, page
from vnoi_session import VnoiError
from vnoi_verify import load_manifest, verify_solutions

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
        session = fake({"/submission/101": GOOD, "/submission/102": SLOW, "/submission/103": SLOW,
                        "/submission/104": GOOD, "/problem/abc": html("problem.html")})

        def submit(self, s, problem, code, language):
            self.sent.append((code, language))
            return str(100 + len(self.sent))

        def run(self, **kwargs):
            return verify_solutions(self.session, self.path, **kwargs)

    j = Judge()
    j.sent = []
    monkeypatch.setattr(vnoi_verify, "submit_problem", j.submit)
    monkeypatch.setattr(vnoi_verify, "find_lost_submission", lambda *a: j.lost)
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
    monkeypatch.setattr(vnoi_verify, "submit_problem", killed)
    with pytest.raises(KeyboardInterrupt):
        judge.run()
    monkeypatch.setattr(vnoi_verify, "submit_problem", judge.submit)
    judge.lost = "104"
    judge.run(wait=0)
    assert judge.sent == []                   # tìm lại bài cũ, không nộp lại


def test_refusal_stops_the_whole_run(judge, monkeypatch):
    def refuse(*args):
        raise VnoiError("ĐÃ CHẶN")
    monkeypatch.setattr(vnoi_verify, "submit_problem", refuse)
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
])
def test_bad_manifest(judge, tmp_path, text, message):
    (tmp_path / "s.toml").write_text(text)
    with pytest.raises(VnoiError, match=message):
        load_manifest(tmp_path / "s.toml")
