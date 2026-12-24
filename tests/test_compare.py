import asyncio

import pytest

import server
from pages import batch, case, graded, page
from vnoi_compare import compare_submissions
from vnoi_session import VnoiError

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
                     "vnoi_get_editorial", "vnoi_verify_solutions", "vnoi_rejudge_submission", "vnoi_download_package"}
    assert {p.name for p in asyncio.run(server.mcp.list_prompts())} == {"giai_bai", "kiem_tra_de"}
