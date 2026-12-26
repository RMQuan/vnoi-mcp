"""So nhiều lời giải trên cùng một bộ test, để người ra đề tìm test yếu"""
import requests

from vnoi_mcp.problems.statement import get_time_limits
from vnoi_mcp.session import VnoiError, check_id, fetch, url_for
from vnoi_mcp.submissions.result import PASSED, first_failure, parse_submission, test_name

MAX_SUBMISSIONS = 12
MAX_TEST_ROWS = 40
LOOSE = "Test lẻ"                              # tên cột của các test không thuộc batch nào


def batch_status(batch: dict) -> str:
    """Verdict của cả batch: lỗi đầu tiên gặp, không có lỗi thì AC, bị bỏ qua hết thì SC"""
    statuses = [c["status"] for c in batch["cases"]] or [batch["status"] or "?"]
    failed = [st for st in statuses if st not in PASSED]
    return failed[0] if failed else ("AC" if "AC" in statuses else "SC")


def _groups(result: dict) -> dict[str, dict]:
    """Tên cột → batch. Các test lẻ được gom vào một cột, dù trên trang chúng nằm rải rác giữa các batch."""
    groups: dict[str, dict] = {}
    for b in result["batches"]:
        if b["batch"]:
            groups[f"B{b['batch']}"] = b
        else:
            groups.setdefault(LOOSE, {"cases": [], "status": None})["cases"].extend(b["cases"])
    return groups


def _limit_for(limits: dict[str, float], language: str | None) -> float | None:
    """Time limit áp dụng cho một ngôn ngữ. Đề có giới hạn riêng mà tên không khớp hẳn thì trả về None:
    VNOJ có thể ghi tên chung ("Python") cho nhiều ngôn ngữ, đoán sẽ ra tỉ lệ sai."""
    return limits.get(language or "") or (limits.get("") if len(limits) == 1 else None)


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


def compare(entries: dict[str, tuple[str, dict]], limits: dict[str, float] | None = None,
            names: dict[str, str] | None = None) -> str:
    """entries: submission ID → ("đúng" | "sai" | "chưa rõ", kết quả của parse_submission).
    limits: kết quả của get_time_limits. names: ID → tên file"""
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

    groups = {sid: _groups(r) for sid, r in everything.items()}
    columns = list(dict.fromkeys(name for g in groups.values() for name in g))
    if columns == [LOOSE]:                    # bài không chia batch: cột này trùng với cột Verdict
        columns = []
    lines = ["| Submission | Loại | Verdict | " + "".join(f"{c} | " for c in columns) + "Test sai | Chậm nhất |",
             "|" + "---|" * (len(columns) + 5)]
    slowest = {}
    for sid, r in everything.items():
        times = [c["seconds"] for b in r["batches"] for c in b["cases"] if c["seconds"] is not None]
        slowest[sid] = max(times, default=None)
        total = sum(len(b["cases"]) for b in r["batches"])
        cells = [batch_status(groups[sid][name]) if name in groups[sid] else "-" for name in columns]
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
    if columns and wrong:
        useless = [name for name in columns
                   if all(name in groups[sid] and batch_status(groups[sid][name]) == "AC" for sid in wrong)]
        if useless:
            notes.append(f"• Batch không loại được lời giải sai nào: {', '.join(useless)} "
                         "(bình thường nếu là subtask dễ).")

    best = [(slowest[sid] / limit, slowest[sid], limit) for sid, r in correct.items()
            if r["verdict"] == "AC" and slowest[sid] is not None and (limit := _limit_for(limits or {}, r["language"]))]
    if best:
        ratio, seconds, limit = max(best)     # sát giới hạn nhất, vì mỗi ngôn ngữ có thể có giới hạn riêng
        notes.append(f"{'⚠' if ratio > 0.5 else '•'} Lời giải đúng chậm nhất dùng {seconds:.3f}s / {limit:g}s "
                     f"({ratio:.0%} time limit)" + (": hơi sát, nên cân nhắc nới time limit." if ratio > 0.5 else "."))

    if any(r["pretest"] for r in everything.values()):
        notes.append("⚠ Có submission mới chấm pretest, nên bảng này CHƯA phải kết quả cuối.")

    problem = next(iter(problems)) or "?"
    return f"So sánh trên bài {problem}\n\n" + "\n".join(lines) + ("\n\n" + "\n".join(notes) if notes else "") + (
        "\n" + "\n".join(table) if (table := _test_table(wrong, label)) else "")


def safe_time_limits(s: requests.Session, problem: str | None) -> dict[str, float]:
    """Không đọc được thì chỉ mất phần nhận xét time limit, không làm hỏng cả bảng"""
    try:
        return get_time_limits(s, problem) if problem else {}
    except (requests.RequestException, VnoiError):
        return {}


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
                   safe_time_limits(s, results[ids[0]]["problem"]))
