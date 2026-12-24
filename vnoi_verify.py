"""Nộp cả bộ lời giải theo một file khai báo rồi so verdict với kỳ vọng.

VNOJ giới hạn số bài chờ chấm cùng lúc, nên phải nộp lần lượt và có thể mất nhiều phút.
Tiến độ được ghi vào <manifest>.state.json ngay trước và sau mỗi lần nộp: client ngắt
giữa chừng thì lần gọi sau làm tiếp, không nộp trùng."""
import hashlib
import json
import re
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

import requests

from vnoi_compare import MAX_SUBMISSIONS, batch_status, compare, safe_time_limit
from vnoi_result import MAX_WAIT, SEVERITY, wait_graded
from vnoi_session import VnoiError
from vnoi_submit import find_lost_submission, read_source, submit_problem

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
    def is_correct(self) -> bool:
        return self.expect == {"": ["AC"]}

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
        solutions.append(Solution(name, code, language or default, expect))
    return problem.strip(), solutions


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
        temp = self.path.with_name(self.path.name + ".tmp")
        temp.write_text(json.dumps({"problem": self.problem, "solutions": self.entries}, indent=2), encoding="utf-8")
        temp.replace(self.path)


def _submit_once(s: requests.Session, problem: str, sol: Solution, state: State) -> str:
    """Nộp một lời giải, hoặc lấy lại ID nếu lần gọi trước đã nộp mà bị ngắt trước khi ghi ID"""
    entry = state.get(sol)
    sid = entry.get("id")
    if sid is None and "started" in entry:
        sid = find_lost_submission(s, problem, sol.code, entry["started"])
    if sid is None:
        started = time.time()
        state.put(sol, started=started)
        sid = submit_problem(s, problem, sol.code, sol.language)
    if entry.get("id") is None:
        state.put(sol, started=state.get(sol).get("started"), id=sid)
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


def verify_solutions(s: requests.Session, manifest_path: str, rerun: bool = False, wait: int = 45) -> str:
    manifest = Path(manifest_path).expanduser()
    problem, solutions = load_manifest(manifest)
    state = State(manifest.with_name(manifest.stem + ".state.json"), problem, fresh=rerun)
    deadline = time.monotonic() + max(0, min(wait, MAX_WAIT))

    done: dict[str, tuple[Solution, dict]] = {}
    waiting = ""
    worked = False                            # mỗi lần gọi phải tiến được ít nhất một bước, kể cả wait=0
    for sol in solutions:
        if worked and time.monotonic() >= deadline:
            break
        worked = worked or state.get(sol).get("id") is None
        try:
            sid = _submit_once(s, problem, sol, state)
        except VnoiError as e:
            raise VnoiError(f"Dừng ở {sol.name}: {e}\n(Đã xong {len(done)}/{len(solutions)} lời giải, tiến độ đã được lưu.)") from e
        result = wait_graded(s, sid, deadline - time.monotonic())
        if result["grading"]:
            waiting = f" Đang chấm {sol.name} (submission {sid})."
            break
        done[sid] = (sol, result)

    lines, bad = [], 0
    for sid, (sol, result) in done.items():
        wrong = mismatches(sol, result)
        bad += bool(wrong)
        lines.append(f"✗ {sol.name} ({sid}): {'; '.join(wrong)}" if wrong else f"✓ {sol.name} ({sid}): {result['verdict']}")
    if len(done) < len(solutions):
        return "\n".join([f"CHƯA XONG: {len(done)}/{len(solutions)} lời giải.{waiting} "
                          "Hãy gọi lại vnoi_verify_solutions với cùng manifest_path và rerun=False để làm tiếp.", *lines])

    table = compare({i: r for i, (sol, r) in done.items() if sol.is_correct},
                    {i: r for i, (sol, r) in done.items() if not sol.is_correct},
                    safe_time_limit(s, problem), {i: sol.name for i, (sol, _) in done.items()})
    head = f"{bad}/{len(solutions)} lời giải KHÔNG khớp kỳ vọng" if bad else f"Tất cả {len(solutions)} lời giải khớp kỳ vọng"
    return "\n".join([head, *lines, "", table])
