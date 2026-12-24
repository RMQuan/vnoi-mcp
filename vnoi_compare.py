"""So nhiều lời giải trên cùng một bộ test, để người ra đề tìm test yếu"""
import requests

from vnoi_read_statement import get_time_limit
from vnoi_result import PASSED, first_failure, parse_submission, test_name
from vnoi_session import VnoiError, check_id, fetch, url_for

MAX_SUBMISSIONS = 12
MAX_TEST_ROWS = 40


def batch_status(batch: dict) -> str:
    """Verdict của cả batch: lỗi đầu tiên gặp, không có lỗi thì AC, bị bỏ qua hết thì SC"""
    statuses = [c["status"] for c in batch["cases"]] or [batch["status"] or "?"]
    failed = [st for st in statuses if st not in PASSED]
    return failed[0] if failed else ("AC" if "AC" in statuses else "SC")


def _failed_tests(result: dict) -> list[str]:
    return [test_name(b, c) for b in result["batches"] for c in b["cases"] if c["status"] not in PASSED]


def _skipped(result: dict) -> int:
    return sum(c["status"] == "SC" for b in result["batches"] for c in b["cases"])


def _test_table(wrong: dict[str, dict], label) -> list[str]:
    """Test nào loại được lời giải sai nào. Các test liền nhau cho cùng kết quả được gộp thành một dòng."""
    wrong = {sid: r for sid, r in wrong.items() if any(b["cases"] for b in r["batches"])}     # bỏ CE, bài giấu test
    tests = {sid: [(b["batch"], c["test"]) for b in r["batches"] for c in b["cases"]] for sid, r in wrong.items()}
    if not wrong:
        return []
    order = next(iter(tests.values()))
    if any(other != order for other in tests.values()):
        return ["", "Không lập được bảng theo test: các submission được chấm trên những bộ test khác nhau."]

    rows = []                                 # [batch, test đầu, test cuối, verdict của từng lời giải]
    for (batch, test), *verdicts in zip(order, *([c["status"] for b in r["batches"] for c in b["cases"]]
                                                 for r in wrong.values()), strict=True):
        if rows and rows[-1][0] == batch and rows[-1][3] == verdicts:
            rows[-1][2] = test
        else:
            rows.append([batch, test, test, verdicts])
    lines = ["", "Test nào loại được lời giải sai nào (· = chưa chạy vì đã sai trước đó):", "",
             "| Test | " + " | ".join(label(sid) for sid in wrong) + " |", "|" + "---|" * (len(wrong) + 1)]
    for batch, first, last, verdicts in rows[:MAX_TEST_ROWS]:
        name = f"{f'B{batch}: ' if batch else ''}{first}{f'-{last}' if last != first else ''}"
        lines.append(f"| {name} | " + " | ".join("·" if v == "SC" else v for v in verdicts) + " |")
    if len(rows) > MAX_TEST_ROWS:
        lines.append(f"(còn {len(rows) - MAX_TEST_ROWS} dòng nữa, xem từng submission bằng vnoi_get_result với full=True)")
    return lines


def compare(entries: dict[str, tuple[str, dict]], time_limit: float | None = None,
            names: dict[str, str] | None = None) -> str:
    """entries: submission ID → ("đúng" | "sai" | "chưa rõ", kết quả của parse_submission). names: ID → tên file"""
    def label(sid):
        return f"{sid} ({names[sid]})" if names and sid in names else sid

    everything = {sid: r for sid, (_, r) in entries.items()}
    correct = {sid: r for sid, (role, r) in entries.items() if role == "đúng"}
    wrong = {sid: r for sid, (role, r) in entries.items() if role == "sai"}
    problems = {r["problem"] for r in everything.values()}
    if len(problems) > 1:
        raise VnoiError(f"Các submission thuộc nhiều bài khác nhau: {', '.join(map(str, problems))}")
    pending = [sid for sid, r in everything.items() if r["grading"]]
    if pending:
        raise VnoiError(f"Submission còn đang chấm: {', '.join(pending)}. Hãy thử lại sau.")

    count = max(len(r["batches"]) for r in everything.values())
    batched = any(b["batch"] for r in everything.values() for b in r["batches"])
    columns = [f"B{i + 1}" for i in range(count)] if batched else []
    lines = ["| Submission | Loại | Verdict | " + "".join(f"{c} | " for c in columns) + "Test sai | Chậm nhất |",
             "|" + "---|" * (len(columns) + 5)]
    slowest = {}
    for sid, r in everything.items():
        times = [c["seconds"] for b in r["batches"] for c in b["cases"] if c["seconds"] is not None]
        slowest[sid] = max(times, default=None)
        total = sum(len(b["cases"]) for b in r["batches"])
        cells = [batch_status(b) for b in r["batches"]] if batched else []
        cells += ["-"] * (len(columns) - len(cells))
        # Test TLE không có thời gian thật, nên "chậm nhất" chỉ là của các test còn lại
        shown = ">TL" if r["verdict"] == "TLE" else f"{slowest[sid]:.3f}s" if times else "-"
        lines.append("| " + " | ".join([
            label(sid), entries[sid][0], r["verdict"] or "?", *cells,
            f"{len(_failed_tests(r))}/{total}" + (f" ({_skipped(r)} chưa chạy)" if _skipped(r) else ""), shown]) + " |")

    notes = []
    for sid, r in correct.items():
        if r["verdict"] != "AC":
            failure = first_failure(r)
            where = f" ở {test_name(*failure)}" if failure else ""
            notes.append(f"⚠ Lời giải đúng {label(sid)} bị {r['verdict']}{where}: test, checker, giới hạn "
                         "hoặc chính lời giải có vấn đề.")
    for sid, r in wrong.items():
        failed = _failed_tests(r)
        if r["verdict"] == "AC":
            notes.append(f"⚠ Lời giải sai {label(sid)} vẫn AC: cần thêm test để loại nó.")
        elif r["verdict"] == "CE":
            notes.append(f"⚠ Lời giải sai {label(sid)} bị lỗi biên dịch nên không nói lên gì về test.")
        elif len(failed) == 1 and _skipped(r):
            notes.append(f"• Lời giải sai {label(sid)} dừng ở {failed[0]}, {_skipped(r)} test sau đó không được chạy, "
                         "nên chưa biết còn test nào khác loại được nó.")
        elif len(failed) == 1:
            notes.append(f"• Lời giải sai {label(sid)} chỉ bị loại bởi đúng một test ({failed[0]}).")
    if batched and wrong:
        useless = [name for i, name in enumerate(columns)
                   if all(i < len(r["batches"]) and batch_status(r["batches"][i]) == "AC" for r in wrong.values())]
        if useless:
            notes.append(f"• Batch không loại được lời giải sai nào: {', '.join(useless)} "
                         "(bình thường nếu là subtask dễ).")

    best = [slowest[sid] for sid, r in correct.items() if r["verdict"] == "AC" and slowest[sid] is not None]
    if time_limit and best:
        ratio = max(best) / time_limit
        notes.append(f"{'⚠' if ratio > 0.5 else '•'} Lời giải đúng chậm nhất dùng {max(best):.3f}s / {time_limit:g}s "
                     f"({ratio:.0%} time limit)" + (": hơi sát, nên cân nhắc nới time limit." if ratio > 0.5 else "."))

    problem = next(iter(problems)) or "?"
    return f"So sánh trên bài {problem}\n\n" + "\n".join(lines) + ("\n\n" + "\n".join(notes) if notes else "") + (
        "\n" + "\n".join(table) if (table := _test_table(wrong, label)) else "")


def safe_time_limit(s: requests.Session, problem: str | None) -> float | None:
    """Không đọc được thì chỉ mất phần nhận xét time limit, không làm hỏng cả bảng"""
    try:
        return get_time_limit(s, problem) if problem else None
    except (requests.RequestException, VnoiError):
        return None


def compare_submissions(s: requests.Session, correct_ids: list[str], wrong_ids: list[str]) -> str:
    correct_ids = list(dict.fromkeys(check_id(i) for i in correct_ids))
    wrong_ids = list(dict.fromkeys(check_id(i) for i in wrong_ids))
    ids = correct_ids + wrong_ids
    if not ids:
        raise VnoiError("Cần ít nhất một submission ID")
    if set(correct_ids) & set(wrong_ids):
        raise VnoiError("Một submission không thể vừa nằm trong correct_ids vừa nằm trong wrong_ids")
    if len(ids) > MAX_SUBMISSIONS:
        raise VnoiError(f"So sánh tối đa {MAX_SUBMISSIONS} submission mỗi lần")

    results = {sid: parse_submission(fetch(s, url_for("submission", sid))) for sid in ids}
    return compare({i: ("đúng" if i in correct_ids else "sai", results[i]) for i in ids},
                   safe_time_limit(s, results[ids[0]]["problem"]))
