"""Nộp cả bộ lời giải theo một file khai báo rồi so verdict với kỳ vọng.

VNOJ giới hạn số bài chờ chấm cùng lúc, nên phải nộp lần lượt và có thể mất nhiều phút.
Tiến độ được ghi vào <manifest>.state.json ngay trước và sau mỗi lần nộp: client ngắt
giữa chừng thì lần gọi sau làm tiếp, không nộp trùng."""
import hashlib
import json
import math
import os
import re
import sys
import time
import tomllib
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import requests

from vnoi_mcp.contests.participation import check_contest
from vnoi_mcp.session import VnoiError, current_user, server_now, write_atomically
from vnoi_mcp.setters.compare import MAX_SUBMISSIONS, batch_status, compare, safe_time_limits
from vnoi_mcp.submissions.result import MAX_WAIT, SEVERITY, wait_graded
from vnoi_mcp.submissions.submit import (
    UncertainSubmission, check_form, find_lost_submission, read_source, resolve_language, submit_form,
    submit_problem,
)

SETTLE = 60                                   # số giây chờ trước khi tin rằng một lần nộp mất phản hồi đã không tới nơi
NOT_AC = "!AC"
VERDICTS = {*SEVERITY, "CE", "IE", "AB", NOT_AC}
FAILED = set(SEVERITY) - {"AC", "SC"}         # "!AC" không tính CE/IE/AB: chúng không nói lên gì về test


@dataclass
class Solution:
    name: str
    code: str
    language: str
    expect: dict[str, list[str]]              # "" = cả bài, "B1" = batch 1

    @property
    def role(self) -> str:
        """Chỉ gọi là đúng khi cả bài phải AC, là sai khi có chỗ không được AC. Ghi mỗi {B1 = "AC"} thì chưa đủ để biết."""
        if self.expect.get("") == ["AC"]:
            return "đúng"
        return "sai" if any("AC" not in wanted for wanted in self.expect.values()) else "chưa rõ"

    @property
    def digest(self) -> str:
        return hashlib.sha256(f"{self.language}\0{self.code}".encode()).hexdigest()


def _verdicts(name: str, value) -> list[str]:
    values = value if isinstance(value, list) else [value]
    if not values or not all(isinstance(v, str) and v.strip().upper() in VERDICTS for v in values):
        raise VnoiError(f"{name}: verdict không hợp lệ {value!r}. Dùng: {', '.join(sorted(VERDICTS))}")
    return [v.strip().upper() for v in values]


def load_manifest(manifest: Path) -> tuple[str, list[Solution]]:
    if not manifest.is_absolute() or manifest.suffix != ".toml" or not manifest.is_file():
        raise VnoiError(f"manifest_path phải là đường dẫn tuyệt đối tới một file .toml đã có, nhận được {str(manifest)!r}")
    try:
        data = tomllib.loads(manifest.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        raise VnoiError(f"Không đọc được {manifest.name}: {e}") from e
    problem, entries = data.get("problem"), data.get("solutions")
    if not isinstance(problem, str) or not problem.strip() or not isinstance(entries, dict) or not entries:
        raise VnoiError(f'{manifest.name} cần có problem = "<mã bài>" và bảng [solutions]')
    if len(entries) > MAX_SUBMISSIONS:
        raise VnoiError(f"Tối đa {MAX_SUBMISSIONS} lời giải mỗi manifest")

    solutions = []
    for name, value in entries.items():
        options = dict(value) if isinstance(value, dict) else {"expect": value}
        language = options.pop("language", "")
        expect = {"": _verdicts(name, options.pop("expect"))} if "expect" in options else {}
        for key, verdict in options.items():
            if not re.fullmatch(r"B[1-9]\d*", key):
                raise VnoiError(f"{name}: không hiểu {key!r}. Dùng expect, language, hoặc B1, B2... cho từng batch")
            expect[key] = _verdicts(name, verdict)
        if not expect:
            raise VnoiError(f"{name}: chưa ghi verdict kỳ vọng")
        code, default = read_source(str(manifest.parent / name))
        if not (language or default):
            raise VnoiError(f"{name}: không đoán được ngôn ngữ, hãy ghi thêm language")
        solution = Solution(name, code, language or default, expect)
        twin = next((other.name for other in solutions if other.digest == solution.digest), None)
        if twin:
            raise VnoiError(f"{twin} và {name} giống hệt nhau (cùng code, cùng ngôn ngữ). Hãy bỏ bớt một file.")
        solutions.append(solution)
    return problem.strip(), solutions


@contextmanager
def _only_one_run(manifest: Path):
    """Client hết giờ chờ thường gọi lại khi lượt trước vẫn chạy: hai lượt cùng nộp là nộp trùng.
    Khóa ngay file manifest, hệ điều hành tự nhả khóa kể cả khi tool bị tắt ngang."""
    with manifest.open("rb") as f:
        try:
            if sys.platform == "win32":
                import msvcrt
                os.lseek(f.fileno(), 1 << 30, os.SEEK_SET)          # khóa ở xa cuối file để vẫn đọc được nội dung
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, PermissionError):
            raise VnoiError("Một lượt kiểm tra khác của manifest này đang chạy, chưa nộp gì thêm. "
                            "Hãy chờ khoảng một phút rồi gọi lại với rerun=False.") from None
        except OSError:                       # ổ mạng không hỗ trợ khóa: đành chạy không khóa
            pass
        yield


class State:
    """Tiến độ lưu trên đĩa: tên file → {digest, started, id}"""

    def __init__(self, path: Path, problem: str, fresh: bool):
        self.path, self.problem, self.entries = path, problem, {}
        if fresh or not path.exists():
            return
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if saved["problem"] == problem:
                self.entries = dict(saved["solutions"])
        except (ValueError, KeyError, TypeError) as e:       # bỏ qua lỗi này là sẽ nộp trùng
            raise VnoiError(f"File tiến độ {path} bị hỏng. Hãy tự xóa nó nếu muốn nộp lại từ đầu.") from e

    def get(self, sol: Solution) -> dict:
        entry = self.entries.get(sol.name, {})
        return entry if entry.get("digest") == sol.digest else {}      # sửa code thì phải nộp lại

    def put(self, sol: Solution, **values) -> None:
        self.entries[sol.name] = {"digest": sol.digest, **values}
        self._save()

    def drop(self, sol: Solution) -> None:
        self.entries.pop(sol.name, None)
        self._save()

    def _save(self) -> None:
        write_atomically(self.path, json.dumps({"problem": self.problem, "solutions": self.entries}, indent=2))

    def ids_of_others(self, sol: Solution) -> set[str]:
        return {entry["id"] for name, entry in self.entries.items() if name != sol.name and entry.get("id")}


def _submit_once(s: requests.Session, problem: str, sol: Solution, state: State) -> str:
    """Nộp một lời giải, hoặc lấy lại ID nếu lần gọi trước đã nộp mà bị ngắt trước khi ghi ID"""
    entry = state.get(sol)
    if entry.get("id"):
        return entry["id"]
    # Tải trang trước khi xem giờ: chưa có request nào thì chưa biết đồng hồ máy này lệch với VNOI bao nhiêu. Ghi giờ sai
    # thì lần gọi sau không nhận ra bài đã nộp, và nộp trùng.
    form, sid = submit_form(s, problem), None
    if "started" in entry:
        language = resolve_language(form, sol.language)[1]
        sid = find_lost_submission(s, problem, sol.code, language, entry["started"], state.ids_of_others(sol))
        left = SETTLE - (server_now(s) - entry["started"])
        if sid is None and left > 0:          # VNOI có thể vẫn đang xử lý lần nộp trước
            raise VnoiError("chưa rõ lần nộp trước có tới VNOI không, nên chưa nộp lại để tránh trùng. "
                            f"Hãy gọi lại với rerun=False sau {math.ceil(left)} giây.")
    if sid is None:
        state.put(sol, started=server_now(s))
        try:
            sid = submit_problem(s, problem, sol.code, sol.language)
        except UncertainSubmission:
            raise
        except (VnoiError, requests.RequestException):
            state.drop(sol)                   # chắc chắn chưa nộp, nên lần sau không phải dò tìm
            raise
    state.put(sol, id=sid)
    return sid


def _matches(wanted: list[str], actual: str | None) -> bool:
    return actual in wanted or (NOT_AC in wanted and actual in FAILED)


def mismatches(sol: Solution, result: dict) -> list[str]:
    """Những chỗ kết quả thật khác kỳ vọng"""
    out = []
    for key, wanted in sol.expect.items():
        if key == "":
            actual = result["verdict"]
        else:
            batch = next((b for b in result["batches"] if b["batch"] == int(key[1:])), None)
            actual = batch_status(batch) if batch else "không có batch này"
        if not _matches(wanted, actual):
            out.append(f"{key + ' ' if key else ''}mong đợi {' hoặc '.join(wanted)}, thực tế {actual or 'không rõ'}")
    return out


def _open_state(manifest: Path, problem: str, fresh: bool) -> State:
    return State(manifest.with_name(manifest.stem + ".state.json"), problem, fresh)


def preview_solutions(s: requests.Session, manifest_path: str, rerun: bool = False) -> str:
    """Những gì verify_solutions sẽ làm, mà không nộp gì"""
    manifest = Path(manifest_path).expanduser()
    problem, solutions = load_manifest(manifest)
    state, form = _open_state(manifest, problem, fresh=rerun), submit_form(s, problem)
    check_contest(s, form)
    check_form(form)
    lines, new = [], 0
    for sol in solutions:
        entry = state.get(sol)
        try:
            language = resolve_language(form, sol.language)[1]
        except VnoiError as e:
            language = f"✗ {e}"
        if entry.get("id"):
            plan = f"dùng lại submission {entry['id']}, không nộp"
        else:
            new += 1
            plan = "tìm lại lần nộp trước, không thấy mới nộp" if "started" in entry else "nộp mới"
        wanted = ", ".join(f"{key + ' ' if key else ''}{' hoặc '.join(v)}" for key, v in sol.expect.items())
        lines.append(f"- {sol.name} | {language} | mong đợi {wanted} | {plan}")
    return (f"CHƯA NỘP GÌ. Bài {problem}, tài khoản {current_user(s)}: vnoi_verify_solutions sẽ tạo tối đa {new} submission "
            f"thật cho {len(solutions)} lời giải.\n" + "\n".join(lines))


def verify_solutions(s: requests.Session, manifest_path: str, rerun: bool = False, wait: int = 45) -> str:
    manifest = Path(manifest_path).expanduser()
    problem, solutions = load_manifest(manifest)
    deadline = time.monotonic() + max(0, min(wait, MAX_WAIT))

    done: list[tuple[Solution, str, dict]] = []
    waiting = ""
    with _only_one_run(manifest):
        state = _open_state(manifest, problem, fresh=rerun)
        worked = False                        # mỗi lần gọi phải tiến được ít nhất một bước, kể cả wait=0
        for sol in solutions:
            if worked and time.monotonic() >= deadline:
                break
            worked = worked or state.get(sol).get("id") is None
            try:
                sid = _submit_once(s, problem, sol, state)
            except VnoiError as e:
                raise VnoiError(f"Dừng ở {sol.name}: {e}\n(Đã xong {len(done)}/{len(solutions)} lời giải, "
                                "tiến độ đã được lưu.)") from e
            result = wait_graded(s, sid, deadline - time.monotonic())
            if result["grading"]:
                waiting = f" Đang chấm {sol.name} (submission {sid})."
                break
            done.append((sol, sid, result))

    lines, bad = [], 0
    for sol, sid, result in done:
        wrong = mismatches(sol, result)
        bad += bool(wrong)
        lines.append(f"✗ {sol.name} ({sid}): {'; '.join(wrong)}" if wrong else f"✓ {sol.name} ({sid}): {result['verdict']}")
    if len(done) < len(solutions):
        return "\n".join([f"CHƯA XONG: {len(done)}/{len(solutions)} lời giải.{waiting} "
                          "Hãy gọi lại vnoi_verify_solutions với cùng manifest_path và rerun=False để làm tiếp.", *lines])

    table = compare({sid: (sol.role, result) for sol, sid, result in done}, safe_time_limits(s, problem),
                    {sid: sol.name for sol, sid, _ in done})
    head = f"{bad}/{len(solutions)} lời giải KHÔNG khớp kỳ vọng" if bad else f"Tất cả {len(solutions)} lời giải khớp kỳ vọng"
    if any(result["pretest"] for _, _, result in done):
        head += " (MỚI TRÊN PRETEST: gọi lại sau khi VNOI chấm system test để có kết quả cuối)"
    return "\n".join([head, *lines, "", table])
