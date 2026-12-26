import asyncio

import pytest

from vnoi_mcp import server
from pages import batch, case, graded, page
from vnoi_mcp.compare import compare_submissions
from vnoi_mcp.session import VnoiError

STD = graded(batch(1, "50/50", case(1, seconds="0.1")), batch(2, "50/50", case(1, seconds="1.5")), score="100/100")
BRUTE = graded(batch(1, "50/50", case(1)), batch(2, "0/50", case(1, "TLE")))


def run(fake, html, pages, correct, wrong):
    routes = {f"/submission/{i}": p for i, p in pages.items()} | {"/problem/abc": html("problem.html")}
    return compare_submissions(fake(routes), correct, wrong)


def test_report(fake, html):
    out = run(fake, html, {"1": STD, "2": BRUTE, "3": STD}, ["1"], ["2", "3"])
    assert "| 1 | đúng | AC | AC | AC | 0/2 | 1.500s |" in out
    assert "| 2 | sai | TLE | AC | TLE | 1/2 | >TL |" in out
    assert "⚠ Lời giải sai 3 vẫn AC" in out
    assert "Lời giải sai 2 chỉ bị loại bởi đúng một test (batch 2, test 1)" in out
    assert "Batch không loại được lời giải sai nào: B1 " in out
    assert "1.500s / 2.5s (60% time limit): hơi sát" in out


def test_correct_solution_failing(fake, html):
    assert "⚠ Lời giải đúng 2 bị TLE ở batch 2, test 1" in run(fake, html, {"2": BRUTE}, ["2"], [])


def test_without_batches(fake, html):
    out = run(fake, html, {"1": graded(case(1), case(2, "WA"))}, [], ["1"])
    assert "| 1 | sai | WA | 1/2 | 0.009s |" in out


@pytest.mark.parametrize("pages, correct, wrong, message", [
    ({"1": STD, "2": graded(case(1), problem="khac")}, ["1"], ["2"], "nhiều bài khác nhau"),
    ({"1": page("<h4>queued</h4>")}, ["1"], [], "còn đang chấm"),
    ({}, ["1"], ["1"], "vừa nằm trong"),
    ({}, [], [], "ít nhất một"),
    ({}, ["../x"], [], "phải là số"),
    ({}, [str(i) for i in range(13)], [], "tối đa"),
])
def test_bad_input(fake, html, pages, correct, wrong, message):
    with pytest.raises(VnoiError, match=message):
        run(fake, html, pages, correct, wrong)


def test_server_exposes_tools_and_prompts():
    tools = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert tools == {"vnoi_login", "vnoi_check_login", "vnoi_search_problems", "vnoi_list_problems", "vnoi_get_problem", "vnoi_submit",
                     "vnoi_get_result", "vnoi_my_submissions", "vnoi_compare_submissions", "vnoi_get_source",
                     "vnoi_abort_submission", "vnoi_join_contest", "vnoi_leave_contest", "vnoi_problem_submissions",
                     "vnoi_get_editorial", "vnoi_get_samples", "vnoi_view_images", "vnoi_list_contests", "vnoi_preview_solutions", "vnoi_verify_solutions",
                     "vnoi_get_ranking"}
    assert {p.name for p in asyncio.run(server.mcp.list_prompts())} == {"giai_bai", "kiem_tra_de"}


def test_skipped_tests_are_not_counted_as_passed(fake, html):
    stopped = graded(case(1), case(2, "WA"), case(3, "SC"), case(4, "SC"))
    out = run(fake, html, {"1": stopped}, [], ["1"])
    assert "| 1/4 (2 chưa chạy) |" in out and "đúng một test" not in out
    assert "dừng ở test 2, 2 test sau đó không được chạy" in out


def test_table_of_tests(fake, html):
    a = graded(batch(1, "1/1", case(1), case(2)), batch(2, "0/1", case(1), case(2, "WA"), case(3, "WA"), case(4, "SC")))
    b = graded(batch(1, "1/1", case(1), case(2)), batch(2, "0/1", case(1, "TLE"), case(2, "WA"), case(3, "WA"), case(4)))
    ce = page("<h3>Compilation Error</h3><pre>x</pre>")
    out = run(fake, html, {"1": a, "2": b, "3": ce}, [], ["1", "2", "3"])
    assert out.split("· = chưa chạy vì đã sai trước đó):\n\n")[1].splitlines() == [
        "| Test | 1 | 2 |", "|---|---|---|", "| B1: 1-2 | AC | AC |", "| B2: 1 | AC | TLE |", "| B2: 2-3 | WA | WA |",
        "| B2: 4 | · | AC |"]


def test_no_table_for_different_test_sets(fake, html):
    out = run(fake, html, {"1": graded(case(1)), "2": graded(case(1), case(2))}, [], ["1", "2"])
    assert "những bộ test khác nhau" in out and "| Test |" not in out
    assert "| Test |" not in run(fake, html, {"1": STD}, ["1"], [])


def test_long_table_is_cut(fake, html):
    zigzag = graded(*[case(i, "WA" if i % 2 else "AC") for i in range(1, 101)])
    out = run(fake, html, {"1": zigzag}, [], ["1"])
    assert "(còn 60 dòng nữa" in out and len(out.splitlines()) < 60


def test_tests_outside_batches_have_their_own_column(fake, html):
    a = graded(case(1, "WA", points="0/1"), batch(2, "1/1", case(1)), case(3, points="1/1"))
    b = graded(case(1, points="1/1"), batch(2, "0/1", case(1, "TLE")), case(3, points="1/1"))
    out = run(fake, html, {"1": a, "2": b, "3": page("<h3>Compilation Error</h3><pre>x</pre>")}, [], ["1", "2", "3"])
    assert "| Submission | Loại | Verdict | Test lẻ | B2 | Test sai | Chậm nhất |" in out
    assert "| 1 | sai | WA | WA | AC | 1/3 |" in out and "| 2 | sai | TLE | AC | TLE | 1/3 |" in out
    assert "| 3 | sai | CE | - | - | 0/0 |" in out
    assert "| 1 | WA | AC |" in out and "| B2: 1 | AC | TLE |" in out


def test_time_limit_of_each_language(fake, html):
    own_limits = ('<div class="problem-lang-limits"><div class="lang-limit"><span class="lang-name">Python 3</span>'
                  '<span class="lang-tl">10.0s</span></div></div>')
    problem = html("problem.html").replace('2.5s</span>\n</div>', f'2.5s</span>\n</div>{own_limits}')
    assert own_limits in problem
    def ratio(language):
        routes = {"/problem/abc": problem, "/submission/1": STD.replace("C++17", language)}
        return compare_submissions(fake(routes), ["1"], [])
    assert "1.500s / 10s (15% time limit)." in ratio("Python 3")
    assert "time limit)" not in ratio("PyPy 3")            # có thể thuộc nhóm có giới hạn riêng: không đoán


def test_pretest_results_are_marked(fake, html):
    pretest = graded(case(1), pretest=True)
    assert "mới chấm pretest" in run(fake, html, {"1": pretest}, ["1"], [])
    assert "pretest" not in run(fake, html, {"1": STD}, ["1"], [])
