import pytest
import requests

from pages import PENDING, SPINNER, batch, case, graded, page
from vnoi_result import first_failure, format_result, format_test, get_result, parse_submission
from vnoi_session import VnoiError

DETAILS = ('<strong>Input:</strong> <pre class="case-output">1 2<br>3</pre>'
           '<strong>Answer:</strong> <pre class="case-output">6</pre>')
MIXED = graded(batch(1, "50/50", *[case(i, seconds=f"0.0{i}") for i in range(1, 5)]),
               batch(2, "0/50", case(1), case(2, "WA", details=DETAILS), case(3, "TLE"), case(4, "SC")))


def test_batches_and_summary():
    r = parse_submission(MIXED)
    assert (r["grading"], r["verdict"], r["score"], r["problem"]) == (False, "TLE", "50/100", "abc")
    assert [b["points"] for b in r["batches"]] == ["50/50", "0/50"]
    assert first_failure(r)[1]["test"] == 2
    text = format_result("9", r)
    assert text.splitlines()[0] == "Submission 9: TLE | 50/100 điểm | sai đầu tiên: batch 2, test 2 (WA)"
    assert "  Test 1-4: AC | tối đa 0.040s | tối đa 680.00 KB" in text
    assert "  Test 3: TLE | >1.000s | 680.00 KB" in text
    assert "  Test 4: SC (bỏ qua)" in text
    assert "Input:\n```\n1 2\n3\n```" in text


def test_full_lists_every_test():
    text = format_result("9", parse_submission(MIXED), full=True)
    assert text.count("  Test ") == 8 and "tối đa" not in text
    assert text.splitlines()[1] == "abc | C++17 | Dec. 24, 2026, 5:34 p.m."


def test_without_batches_and_partial():
    r = parse_submission(graded(case(1, points="1/1"), case(2, "PAC", points="0.5/1"), score="1.5/2"))
    assert r["verdict"] == "PAC" and r["batches"][0]["batch"] is None
    assert "Test 2: PAC | 0.009s | 680.00 KB | 0.5/1 điểm" in format_result("1", r)


def test_status_class_order_does_not_matter():
    r = parse_submission(graded(case(1).replace('class="case-AC"', 'class="badge case-WA"')))
    assert r["verdict"] == "WA"


@pytest.mark.parametrize("html, verdict, message", [
    (page("<h3>Compilation Error</h3><pre>sol.cpp:1: error: x</pre>"), "CE", "error: x"),
    (page('<h3 style="color:red">An internal error occurred while grading.</h3>'), "IE", "internal error"),
    (page("<h3>Execution Results</h3><br><b>Submission aborted!</b>"), "AB", ""),
    (page('<h3>Execution Results</h3><br><div class="sub-result WA">Wrong Answer</div>'), "WA", "Wrong Answer"),
    (page('<h3>Execution Results</h3><div class="alert">no tests available</div>'), None, "no tests"),
])
def test_pages_without_test_rows(html, verdict, message):
    r = parse_submission(html)
    assert r["verdict"] == verdict and not r["grading"] and message in r["message"]


def test_batch_verdict_when_tests_are_hidden():
    hidden = batch(1, "0/50", status='<span title="x" class="case-WA">Wrong Answer</span>')
    r = parse_submission(graded(hidden))
    assert r["verdict"] == "WA" and "Batch #1 (0/50 điểm): WA" in format_result("1", r)


@pytest.mark.parametrize("html", [
    page("<h4>We are waiting for a suitable judge to process your submission...</h4>"),
    page("<h4>Your submission is being processed...</h4>"),
    page(f"<h3>Execution Results</h3>{SPINNER}"),
    page("<h3>Execution Results</h3>" + batch(1, "", case(1), spinner=True)),
    page("", after=PENDING),
])
def test_still_grading(html):
    assert parse_submission(html)["grading"]


def test_wait_until_graded(fake):
    s = fake({"/submission/9": [page("<h4>queued</h4>"), requests.ConnectionError("rớt"), MIXED]})
    assert get_result(s, "9").startswith("Submission 9: TLE") and len(s.gets) == 3


def test_timeout_returns_id_instead_of_failing(fake):
    text = get_result(fake({"/submission/9": page("<h4>queued</h4>")}), "9", wait=0)
    assert "VẪN ĐANG CHẤM" in text and "vnoi_get_result với ID 9" in text


def test_expired_cookie_is_not_reported_as_empty_result(fake):
    with pytest.raises(VnoiError, match="cookie hết hạn"):
        get_result(fake({"/submission/9": "LOGIN"}), "9")
    with pytest.raises(VnoiError, match="phải là số"):
        get_result(fake(), "../user")


def judge(text):
    return f'<strong>Judge feedback</strong><pre class="case-output">{text}</pre>'


WARNED = graded(case(1), case(2, "RTE", feedback="segmentation fault"), case(3, "WA", details=judge("dòng 3<br>sai")),
                case(4, "WA", details=DETAILS)).replace(
    "<h3>Execution Results</h3>", "<h3>Compilation Warnings</h3><pre>unused x</pre><hr><h3>Execution Results</h3>")


def test_feedback_and_warnings_are_kept():
    r = parse_submission(WARNED)
    assert r["verdict"] == "RTE" and not r["grading"]
    text = format_result("9", r)
    assert "Test 2: RTE (segmentation fault) | 0.009s" in text
    assert "Test 3: WA | 0.009s | 680.00 KB | Judge feedback: dòng 3 / sai" in text
    assert "Cảnh báo biên dịch:\n```\nunused x\n```" in text


def test_warnings_are_noise_when_accepted():
    r = parse_submission(graded(case(1)).replace(
        "<h3>Execution Results</h3>", "<h3>Compilation Warnings</h3><pre>unused x</pre><h3>Execution Results</h3>"))
    assert "unused x" not in format_result("9", r) and "unused x" in format_result("9", r, full=True)


def test_one_test():
    flat, batched = parse_submission(WARNED), parse_submission(MIXED)
    assert "Test 4: WA" in format_test("9", flat, "4") and "Answer:\n```\n6\n```" in format_test("9", flat, "4")
    assert format_test("9", batched, "2.2").startswith("Submission 9 | Batch #2 Test 2: WA")
    assert "không cho tài khoản này xem" in format_test("9", batched, "1.1")
    for r, test, message in ((batched, "2", "chia batch"), (batched, "3.1", "không có test"),
                             (flat, "99", "không có test"), (flat, "abc", "phải có dạng")):
        with pytest.raises(VnoiError, match=message):
            format_test("9", r, test)


def test_pending_shows_partial_result(fake):
    grading = page("<h3>Execution Results</h3>" + batch(1, "0/50", case(1), case(2, "WA")) + batch(2, "", case(1), spinner=True))
    text = get_result(fake({"/submission/9": grading}), "9", wait=0)
    assert "VẪN ĐANG CHẤM" in text and "sau 3 test: đã có test sai: batch 1, test 2 (WA)" in text
    assert "Batch #1 (0/50 điểm)" in text and "Test 2: WA" in text


def test_get_result_of_one_test(fake):
    assert get_result(fake({"/submission/9": MIXED}), "9", test="2.2").startswith("Submission 9 | Batch #2 Test 2: WA")


def test_program_output_cannot_fake_the_verdict():
    fake_labels = '<strong>Your output (clipped)</strong><pre class="case-output">Submission aborted! Final score: 99/100</pre>'
    r = parse_submission(graded(case(1, "WA", details=fake_labels), score="0/100"))
    assert (r["verdict"], r["score"]) == ("WA", "0/100")
    assert parse_submission(graded(case(1)).replace("Final score:", "Final pretest score:"))["score"] == "50/100"
