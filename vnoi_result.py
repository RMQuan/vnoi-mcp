"""Đọc trang /submission/<id>: chờ chấm, phân tích HTML và tóm tắt kết quả"""
import re
import time

import requests
from bs4 import BeautifulSoup, Tag

from vnoi_session import VnoiError, check_id, fetch, url_for

# Thứ tự VNOJ dùng để tính verdict chung: lấy mã đứng sau cùng trong các test
SEVERITY = ["SC", "AC", "PAC", "WA", "MLE", "TLE", "IR", "RTE", "OLE"]
PASSED = ("AC", "SC")                         # SC = test bị bỏ qua, không tính là sai
MAX_WAIT = 300
CLIP = 500                                    # số ký tự tối đa cho input/output của test sai
CLIP_ONE = 4000                               # như trên, khi xem riêng một test
FEEDBACK = "Judge feedback"
# VNOI hiện cùng một trang cho cả hai trường hợp, chỉ danh sách bài nộp mới ghi AB
NO_TESTS = ("Chưa có test nào được chấm: bài đã bị hủy trước khi chạy test, hoặc đề chưa có test. "
            "Xem bằng vnoi_my_submissions: verdict AB là đã bị hủy.")


def _status_of(el: Tag | None) -> str | None:
    """Đọc mã verdict từ class CSS "case-XX" hoặc "sub-result XX" """
    for cls in (el.get("class") or []) if el else []:
        code = cls.removeprefix("case-")
        if code == "_AC":                     # VNOJ dùng class _AC cho AC một phần
            return "PAC"
        if cls.startswith("case-") or code in SEVERITY + ["CE", "IE", "AB"]:
            return code
    return None


def _feedback_of(td: Tag) -> str:
    """Ghi chú ngắn cạnh verdict, trang ghi dạng "Runtime Error (ghi chú)" """
    span = td.find("span")
    text = "".join(sib.get_text() if isinstance(sib, Tag) else str(sib) for sib in span.next_siblings) if span else ""
    m = re.fullmatch(r"\((.*)\)", text.strip(), re.S)
    return m.group(1).strip() if m else ""


def _parse_details(tr: Tag) -> dict:
    """Input / đáp án / output của một test, chỉ có khi tài khoản được xem test"""
    row = tr.find_next_sibling("tr")
    if row is None or "case-feedback" not in (row.get("class") or []):
        return {}
    details = {}
    for label in row.select(".case-info > strong"):
        pre = label.find_next_sibling("pre")
        if pre:
            for br in pre.find_all("br"):     # VNOJ đổi "\n" thành "<br>", có khi giữ cả hai
                br.replace_with("" if str(br.next_sibling or "").startswith("\n") else "\n")
            details[label.get_text(strip=True).rstrip(":")] = pre.get_text().strip("\n")
    return details


def _parse_rows(el: Tag) -> list[dict]:
    """Đọc các dòng test trong một vùng HTML"""
    rows = []
    for tr in el.select("tr.case-row"):
        tds = tr.find_all("td")
        time_span = tds[2].find("span")
        seconds = None
        if time_span and time_span.get("title"):
            seconds = float(time_span["title"].rstrip("s"))
            shown = f"{seconds:.3f}s"
        else:                                 # TLE không có title, chữ dạng "[>1.000s,"
            shown = tds[2].get_text(strip=True).strip("[,") or "-"
        rows.append({
            "test": int(re.search(r"\d+", tds[0].get_text()).group()),
            "status": _status_of(tds[1].find("span")) or "?",
            "feedback": _feedback_of(tds[1]),
            "time": shown,
            "seconds": seconds,
            "memory": tds[3].get_text(" ", strip=True).rstrip("]").replace("\xa0", " ") or "-",
            "points": tds[4].get_text(strip=True).strip("()") if len(tds) > 4 else None,
            "details": _parse_details(tr),
        })
    return rows


def _parse_batches(box: Tag) -> list[dict]:
    """Danh sách batch; bài không chia batch thì coi là một batch duy nhất có id None"""
    divs = box.find_all("div", class_="batch-cases")
    if not divs:
        cases = _parse_rows(box)
        return [{"batch": None, "points": None, "status": None, "cases": cases}] if cases else []

    batches = []
    for i, div in enumerate(divs, start=1):
        # Phần tiêu đề nằm giữa <b>Batch #i</b> và <div>: "(25/25 points)" và có thể có verdict
        header, status = "", None
        for sib in div.previous_siblings:
            if isinstance(sib, Tag):
                if sib.name in ("b", "div"):
                    break
                status = status or _status_of(sib)
            else:
                header = str(sib) + header
        m = re.search(r"\(\s*([\d.,]+/[\d.,]+)", header)
        batches.append({"batch": i, "points": m.group(1) if m else None,
                        "status": status, "cases": _parse_rows(div)})
    return batches


def parse_submission(html: str) -> dict:
    """Đọc toàn bộ trang submission thành dict"""
    soup = BeautifulSoup(html, "html.parser")
    box = soup.find("div", id="test-cases")
    if box is None:
        raise VnoiError("Không đọc được trang kết quả (VNOI có thể đã đổi giao diện)")

    warnings = ""
    heading = box.find("h3", string=re.compile("Compilation Warnings"))
    if heading:                               # tách ra trước để không lẫn vào phần kết quả
        pre = heading.find_next_sibling("pre")
        warnings = pre.extract().get_text().strip() if pre else ""
        heading.extract()

    # Góc trên của trang: "<ngày giờ><br><span>ngôn ngữ</span>"
    info = soup.select_one(".submission-date")
    info = [re.sub(r"\s+", " ", x) for x in info.stripped_strings] if info else []
    link = soup.find("a", href=re.compile(r"^/problem/[^/]+"))
    title = box.find("h3").get_text(strip=True) if box.find("h3") else ""
    text = box.get_text(" ", strip=True)
    # Chỉ tin các nhãn <b> của chính trang. Output của bài nộp cũng nằm trong vùng này và có thể in ra y hệt nhãn đó.
    labels = {b.get_text(" ", strip=True): b for b in box.find_all("b") if not b.find_parent(["pre", "table"])}
    final = labels.get("Final score:") or labels.get("Final pretest score:")
    score = re.match(r"\s*([\d.,]+/[\d.,]+)", str(final.next_sibling or "")) if final else None
    result = {
        "problem": link["href"].split("/")[2] if link else None,
        "submitted": info[0] if info else None,
        "language": info[1] if len(info) > 1 else None,
        "warnings": warnings,
        # Đang xếp hàng thì trang chỉ có một dòng <h4>, chưa có spinner nào
        "grading": (soup.find("div", id="abort-button") is not None
                    or box.select_one(".fa-spinner") is not None
                    or (box.find("h4") is not None and not title)),
        "verdict": None,
        "score": score.group(1) if score else None,
        "message": "",
        "batches": _parse_batches(box),
    }

    statuses = [c["status"] for b in result["batches"] for c in b["cases"]]
    statuses += [b["status"] for b in result["batches"] if b["status"]]
    known = [st for st in statuses if st in SEVERITY]
    if title == "Compilation Error":
        result["verdict"] = "CE"
        result["message"] = box.find("pre").get_text() if box.find("pre") else ""
    elif "internal error" in title.lower():
        result["verdict"], result["message"] = "IE", text
    elif "Submission aborted!" in labels:
        result["verdict"] = "AB"
    elif known:
        result["verdict"] = max(known, key=SEVERITY.index)
    else:                                     # bài giấu kết quả từng test, hoặc chưa có test
        result["verdict"] = _status_of(box.select_one(".sub-result"))
        result["message"] = NO_TESTS if not result["verdict"] and "there are no tests available" in text else text
    return result


def first_failure(result: dict) -> tuple[dict, dict] | None:
    """(batch, test) sai đầu tiên"""
    for b in result["batches"]:
        for c in b["cases"]:
            if c["status"] not in PASSED:
                return b, c
    return None


def test_name(batch: dict, case: dict) -> str:
    return f"batch {batch['batch']}, test {case['test']}" if batch["batch"] else f"test {case['test']}"


def _memory_kb(text: str) -> float:
    m = re.match(r"([\d.,]+)\s*([KMG]?)B", text)
    return float(m.group(1).replace(",", "")) * {"": 1 / 1024, "K": 1, "M": 1024, "G": 1024**2}[m.group(2)] if m else 0


def _clip(text: str, limit: int) -> str:
    return text[:limit] + ("\n... (đã cắt bớt)" if len(text) > limit else "")


def _format_case(c: dict) -> str:
    if c["status"] == "SC":
        return f"Test {c['test']}: SC (bỏ qua)"
    note = f" ({c['feedback']})" if c["feedback"] else ""
    line = f"Test {c['test']}: {c['status']}{note} | {c['time']} | {c['memory']}"
    return line + (f" | {c['points']} điểm" if c["points"] and c["status"] != "AC" else "")


def _format_details(details: dict, limit: int) -> list[str]:
    return [f"{label}:\n```\n{_clip(value, limit)}\n```" for label, value in details.items()]


def _format_cases(cases: list[dict], indent: str, full: bool, first: dict | None) -> list[str]:
    """Mỗi test một dòng; từ 3 test AC liên tiếp trở lên thì gộp lại cho đỡ tốn token"""
    lines, i = [], 0
    while i < len(cases):
        j = i
        while j < len(cases) and cases[j]["status"] == "AC":
            j += 1
        run = cases[i:j]
        if len(run) >= 3 and not full:
            slowest = max(run, key=lambda c: c["seconds"] or 0)["time"]
            heaviest = max(run, key=lambda c: _memory_kb(c["memory"]))["memory"]
            lines.append(f"{indent}Test {run[0]['test']}-{run[-1]['test']}: AC | tối đa {slowest} | tối đa {heaviest}")
            i = j
            continue
        c = cases[i]
        line = indent + _format_case(c)
        judge = c["details"].get(FEEDBACK)
        if judge and c["status"] != "AC" and c is not first:      # test sai đầu tiên có phần chi tiết riêng
            line += f" | {FEEDBACK}: " + " / ".join(judge.splitlines())[:150]
        lines.append(line)
        i += 1
    return lines


def _format_batches(result: dict, full: bool) -> list[str]:
    failure = first_failure(result)
    lines = []
    for b in result["batches"]:
        if b["batch"] is not None:
            points = f" ({b['points']} điểm)" if b["points"] else ""
            lines.append(f"Batch #{b['batch']}{points}" + (f": {b['status']}" if b["status"] else ""))
        lines += _format_cases(b["cases"], "  " if b["batch"] is not None else "", full,
                               failure[1] if failure else None)
    return lines


def format_test(submission_id: str, result: dict, test: str) -> str:
    """Chi tiết đúng một test. test: "7", hoặc "2.7" = batch 2, test 7"""
    m = re.fullmatch(r"(?:(\d+)\.)?(\d+)", test.strip())
    if m is None:
        raise VnoiError(f'test phải có dạng "7" hoặc "2.7" (batch 2, test 7), nhận được {test!r}')
    batched = any(b["batch"] for b in result["batches"])
    if batched and not m.group(1):
        raise VnoiError(f'Bài này chia batch, hãy ghi test dạng "batch.test", ví dụ "1.{m.group(2)}"')
    for b in result["batches"]:
        for c in b["cases"]:
            if c["test"] == int(m.group(2)) and b["batch"] == (int(m.group(1)) if batched else None):
                where = f"Batch #{b['batch']} " if batched else ""
                return "\n".join([f"Submission {submission_id} | {where}{_format_case(c)}"] + (
                    _format_details(c["details"], CLIP_ONE)
                    or ["VNOI không cho tài khoản này xem input/output của test."]))
    raise VnoiError(f"Submission {submission_id} không có test {test}")


def format_pending(submission_id: str, result: dict, waited: int) -> str:
    """Đang chấm: kèm những test đã có kết quả, để không phải chờ hết mới biết sai"""
    text = (f"Submission {submission_id}: VẪN ĐANG CHẤM (đã chờ {waited}s). "
            f"KHÔNG nộp lại, hãy gọi vnoi_get_result với ID {submission_id} sau ít phút.")
    done = sum(len(b["cases"]) for b in result["batches"])
    if not done:
        return text
    failure = first_failure(result)
    so_far = f"đã có test sai: {test_name(*failure)} ({failure[1]['status']})" if failure else "chưa sai test nào"
    return "\n".join([text, f"Tạm thời, sau {done} test: {so_far}", *_format_batches(result, full=False)])


def format_result(submission_id: str, result: dict, full: bool = False) -> str:
    """Dòng tổng kết, rồi từng batch/test, rồi chi tiết test sai đầu tiên (nếu được xem)"""
    head = f"Submission {submission_id}: {result['verdict'] or 'không có verdict'}"
    if result["score"]:
        head += f" | {result['score']} điểm"
    failure = first_failure(result)
    if failure:
        head += f" | sai đầu tiên: {test_name(*failure)} ({failure[1]['status']})"
    lines = [head]
    about = [x for x in (result["problem"], result["language"], result["submitted"]) if x]
    if about:
        lines.append(" | ".join(about))
    if result["message"]:
        lines.append(result["message"].strip()[:1500])
    lines += _format_batches(result, full)

    if failure and failure[1]["details"]:
        lines.append(f"Chi tiết {test_name(*failure)}:")
        lines += _format_details(failure[1]["details"], CLIP)
        lines.append('Xem test khác: gọi vnoi_get_result với test="7", hoặc "2.7" nếu bài chia batch.')
    if result["warnings"] and (full or result["verdict"] != "AC"):
        lines.append(f"Cảnh báo biên dịch:\n```\n{_clip(result['warnings'], 1000)}\n```")
    return "\n".join(lines)


def wait_graded(s: requests.Session, submission_id: str, wait: float, interval: int = 3) -> dict:
    """Chờ chấm tối đa `wait` giây. Hết giờ thì trả về kết quả dở dang, với result["grading"] là True"""
    deadline = time.monotonic() + max(0, min(wait, MAX_WAIT))
    while True:
        try:
            result = parse_submission(fetch(s, url_for("submission", submission_id)))
            if not result["grading"] or time.monotonic() >= deadline:
                return result
        except (requests.ConnectionError, requests.Timeout):
            if time.monotonic() >= deadline:  # rớt mạng thoáng qua thì thử lại tới hết giờ
                raise
        time.sleep(interval)


def get_result(s: requests.Session, submission_id: str, wait: int = 45,
               full: bool = False, test: str = "") -> str:
    """Chờ chấm rồi trả về kết quả (hoặc chi tiết một test)"""
    submission_id = check_id(submission_id)
    result = wait_graded(s, submission_id, wait)
    if result["grading"]:
        return format_pending(submission_id, result, max(0, min(wait, MAX_WAIT)))
    return format_test(submission_id, result, test) if test.strip() else format_result(submission_id, result, full)
