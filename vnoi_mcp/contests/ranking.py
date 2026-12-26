"""Bảng xếp hạng của contest, khi thi thật lẫn khi thi ảo.

Thi thật (hoặc contest đã xong): VNOI gửi sẵn bảng đã xếp, tool chỉ việc đọc.
Đang thi ảo: VNOI gửi mọi lượt nộp của contest gốc kèm thời điểm nộp. Tool phát lại các lượt đó tới đúng thời điểm mà tài khoản
đang thi, rồi tự xếp hạng, như trang web làm (resources/contest-replay.js của VNOJ). Chỗ nào trang web xếp khác bảng chính thức
thì theo bảng chính thức: tua tới hết giờ phải ra đúng thứ hạng thật."""
import json
from collections import defaultdict
from dataclasses import dataclass, field
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from vnoi_mcp.contests.participation import current_contest
from vnoi_mcp.session import (
    BASE_URL, VnoiError, fetch, page_message, server_now, session_cookie, session_with, url_for, username_in,
)

MAX_TOP = 100
AROUND = 2                                    # số người hiện ở ngay trên và ngay dưới tài khoản


@dataclass
class _Tries:
    """Các lượt nộp của một người trên một bài, cộng dồn theo thứ tự thời gian"""
    best: float = 0
    best_time: float = 0
    until_best: int = 0                       # nộp tới lần thứ mấy thì được điểm cao nhất
    count: int = 0
    last: float = 0
    last_time: float = 0
    subtasks: dict[str, float] = field(default_factory=dict)

    def add(self, points: float, time: float, subtasks: dict[str, float] | None = None) -> None:
        self.count += 1
        total = points
        if subtasks:                          # IOI kiểu mới: cộng điểm cao nhất của từng subtask qua mọi lần nộp
            self.subtasks |= {k: v for k, v in subtasks.items() if v > self.subtasks.get(k, 0)}
            total = sum(self.subtasks.values())
        if total > self.best:
            self.best, self.best_time, self.until_best = total, time, self.count
        self.last, self.last_time = points, max(self.last_time, time)


def _ecoo_bonus(t: _Tries, full: float, config: dict, duration: float) -> float:
    first = config.get("first_ac_bonus", 10) if t.count == 1 and t.last == full else 0
    return first + max(0, (duration - t.last_time) // 60 // config.get("time_bonus", 5))


def _score(tries: dict[int, _Tries], problems: list[dict], contest: dict, duration: float) -> dict:
    """Điểm, thời gian và chi tiết từng bài của một người, theo luật (format) của contest"""
    rule, config = contest["format"], contest.get("format_config") or {}
    score = time = penalty = tiebreaker = 0.0
    cells = {}
    for problem in problems:
        t = tries.get(problem["id"])
        if t is None:
            continue
        points, at = t.best, t.best_time
        wrong = t.until_best - 1 if points > 0 else t.count
        if rule == "icpc":                    # tính bằng phút, và không có điểm từng phần
            points, at = (points if points == problem["points"] else 0), at // 60
            wrong = wrong if points else t.count
        elif rule == "ecoo":
            points, at = t.last + _ecoo_bonus(t, problem["points"], config, duration), t.last_time
        elif rule not in ("vnoj", "atcoder", "ioi", "ioi16"):
            at = t.last_time
        # Cùng dạng với format_data của VNOI. ICPC đếm cả lần đúng, các luật khác chỉ đếm lần sai
        cells[str(problem["id"])] = {"points": points, "time": t.best_time if rule == "icpc" else at,
                                     **({"tries": wrong + bool(points)} if rule == "icpc" else {}),
                                     **({"penalty": wrong} if rule in ("vnoj", "atcoder") else {})}
        if points <= 0:
            continue
        score += points
        if rule == "atcoder" or rule == "vnoj" and config.get("LSO"):
            time = max(time, at)
        elif rule not in ("ioi", "ioi16", "ecoo") or config.get("cumtime"):
            time += at
        if rule == "icpc":
            penalty += wrong * config.get("penalty", 20)
        elif rule in ("vnoj", "atcoder"):
            penalty += wrong * config.get("penalty", 5) * 60
        if rule in ("vnoj", "icpc") or rule == "ioi" and config.get("last_score_altering"):
            tiebreaker = max(tiebreaker, at)
    # VNOI lưu thời gian là số nguyên, nên hai người hơn nhau dưới một giây được phân định bằng tiebreaker
    score = round(score, contest.get("points_precision", 3))
    return {"score": score, "cumtime": int(max(time + penalty, 0)), "tiebreaker": tiebreaker, "format_data": cells}


def _order(row: dict) -> tuple:
    if row["is_disqualified"]:                # xếp cuối và chung hạng, bất kể điểm
        return True, 0, 0, 0
    return False, -row["score"], row["cumtime"], row["tiebreaker"]


def rank(rows: list[dict]) -> list[dict]:
    """Xếp hạng: ai bằng nhau thì chung hạng, người kế tiếp bị đẩy xuống tương ứng (1, 1, 3)"""
    rows = sorted(rows, key=_order)
    for i, row in enumerate(rows):
        row["rank"] = rows[i - 1]["rank"] if i and _order(rows[i - 1]) == _order(row) else i + 1
    return rows


def replay(data: dict, history: dict, elapsed: float) -> list[dict]:
    """Bảng xếp hạng khi contest chạy được `elapsed` giây.
    data: trang xếp hạng của người đang thi ảo. history: mọi lượt nộp của contest gốc."""
    own, duration = data.get("own"), history["duration"]
    tries: dict[int, dict[int, _Tries]] = defaultdict(lambda: defaultdict(_Tries))
    for person, problem, points, time, *subtasks in history["subs"]:
        if time <= min(elapsed, duration):
            tries[person][problem].add(points, time, *subtasks[:1])
    people = list(history["participations"])
    if own:
        people.append(own)
        tries.pop(own["id"], None)
        for problem, points, time, *subtasks in own["subs"]:
            if time <= elapsed:
                tries[own["id"]][problem].add(points, time, *subtasks[:1])
    return rank([{**p, **_score(tries.get(p["id"], {}), data["problems"], data["contest"], duration)} for p in people])


def _json(s: requests.Session, url: str, **params: str) -> dict:
    text = fetch(s, url, params=params)
    try:
        data = json.loads(text)
    except ValueError as e:                   # ví dụ sai mã contest: VNOI vẫn trả về HTTP 200 kèm một trang thông báo
        raise VnoiError(f"VNOI trả về một trang web thay vì bảng xếp hạng: {page_message(text)}") from e
    if not isinstance(data, dict):
        raise VnoiError("dữ liệu xếp hạng của VNOI có dạng lạ")
    return data


def load_ranking(s: requests.Session, key: str, **params: str) -> dict:
    try:
        return _json(s, f"{url_for('contest', key, 'ranking')}/", data="", **params)
    except VnoiError as e:
        if e.status == 404:
            raise VnoiError(f"Không xem được bảng xếp hạng của {key}: sai mã contest, contest chưa bắt đầu, "
                            f"hoặc ban tổ chức không cho xem. ({e})", 404) from e
        raise


def load_history(s: requests.Session, contest: dict) -> dict:
    """Mọi lượt nộp của một contest đã kết thúc"""
    url = urljoin(BASE_URL, contest.get("replay_url") or "/")
    if not url.startswith(f"{BASE_URL}/contest/"):
        raise VnoiError("VNOI không đưa dữ liệu để tính bảng xếp hạng của contest này")
    return _json(s, url)


def _finished_virtual_runs(key: str, name: str) -> list[dict]:
    """Các lượt thi ảo đã xong của một người.
    Đọc bằng phiên không đăng nhập, vì VNOI ghi nhớ show_virtual vào phiên: dùng phiên của tài khoản là đổi tùy chọn của họ."""
    try:
        rows = load_ranking(session_with(""), key, show_virtual="true")["participations"]
    except (requests.RequestException, VnoiError, KeyError):
        return []                             # contest riêng tư: chỉ mất phần thi ảo
    return sorted((p for p in rows if p["virtual"] > 0 and p["user"]["username"] == name), key=lambda p: p["virtual"])


def _number(x: float, digits: int = 3) -> str:
    return f"{x:.{digits}f}".rstrip("0").rstrip(".") if digits else f"{x:.0f}"


def _clock(seconds: float) -> str:
    minutes, second = divmod(int(seconds), 60)
    return f"{minutes // 60}:{minutes % 60:02}:{second:02}"


def _name(user: dict) -> str:
    """Đội ICPC dùng tài khoản được cấp (hsgs001) nên phải kèm tên đội"""
    shown = user.get("display_name") or user["username"]
    return user["username"] if shown == user["username"] else f"{user['username']} ({shown})"


def _describe(row: dict, data: dict) -> str:
    """Điểm, thời gian và từng bài của một người"""
    if row["is_disqualified"]:
        return "BỊ LOẠI"
    contest, digits = data["contest"], data["contest"].get("points_precision", 3)
    parts = [f"{_number(row['score'], digits)} điểm"]
    if row["cumtime"]:
        parts.append(f"{_number(row['cumtime'], 0)} phút" if contest["format"] == "icpc" else _clock(row["cumtime"]))
    for problem in data["problems"]:
        cell = row["format_data"].get(str(problem["id"]))
        if not cell:
            continue
        points, wrong = cell.get("points") or 0, cell.get("penalty") or 0
        if "tries" in cell:
            wrong = cell["tries"] - bool(points)
        if cell.get("pending") or cell.get("is_frozen"):
            parts.append(f"{problem['label']}: {_number(points, digits)} (có lượt nộp chưa công bố)")
            continue
        detail = [_clock(cell["time"])] if points and cell.get("time") else []
        detail += [f"sai {wrong:g} lần"] if wrong > 0 else []
        parts.append(f"{problem['label']}: {_number(points, digits)}" + (f" ({', '.join(detail)})" if detail else ""))
    return " | ".join(parts)


def _solved_counts(rows: list[dict], problems: list[dict]) -> list[str]:
    """Mỗi bài có bao nhiêu người làm được: cho biết nên làm bài nào tiếp"""
    lines = []
    for problem in problems:
        got = [(row["format_data"].get(str(problem["id"])) or {}).get("points") or 0 for row in rows]
        full, some = sum(points >= problem["points"] for points in got), sum(points > 0 for points in got)
        lines.append(f"{problem['label']} | {problem['code']} | {problem['name']} | {_number(problem['points'])}đ | {full} người trọn điểm"
                     + (f", {some - full} người có điểm một phần" if some > full else ""))
    return lines


def _account(s: requests.Session, required: bool) -> tuple[str, str | None]:
    """(username, contest đang ở trong). Bảng xếp hạng công khai thì không cần đăng nhập vẫn xem được."""
    if not session_cookie() and not required:
        return "", None
    try:
        html = fetch(s, url_for("user"))
        return username_in(html), current_contest(BeautifulSoup(html, "html.parser"))
    except VnoiError:
        if required:
            raise
        return "", None


def get_ranking(s: requests.Session, contest_id: str = "", users: list[str] | None = None, top: int = 10) -> str:
    """Bảng xếp hạng: nhóm đầu, tài khoản đang dùng cùng những người sát bên, và những người được hỏi tới"""
    me, inside = _account(s, required=not contest_id.strip())
    key = contest_id.strip() or inside
    if key is None:
        raise VnoiError("Tài khoản không ở trong contest nào, hãy truyền thêm contest_id")
    data = load_ranking(s, key)
    own, problems = data.get("own"), data.get("problems")
    if not isinstance(data.get("contest"), dict) or problems is None or own is None and "participations" not in data:
        raise VnoiError("dữ liệu xếp hạng của VNOI có dạng lạ (trang có thể đã đổi)")
    contest = data["contest"]

    head, notes, replayed = f"Bảng xếp hạng {key}", [], None    # replayed: các lượt nộp, nếu tool phải tự tính điểm
    if own:
        elapsed = server_now(s) - own["real_start"]
        history = replayed = load_history(s, contest)
        rows = replay(data, history, elapsed)
        head += (f" lúc {_clock(min(elapsed, history['duration']))} / {_clock(history['duration'])} của lượt thi ảo: "
                 f"{len(rows) - 1} người thi thật và bạn, điểm của ai cũng tính tới đúng thời điểm này")
    else:
        # Tài khoản từng bật "Show virtual participation" trên web thì bảng có lẫn các lượt thi ảo
        rows = [p for p in data["participations"] if p["virtual"] == 0]
        if len(rows) < len(data["participations"]):
            rows = rank(rows)
        if contest.get("ended") and contest.get("replay_url"):
            # Đội thi tại chỗ (ICPC, Olympic) chỉ có trong bản phát lại, và trang web mặc định cũng hiện họ
            try:
                history = load_history(s, contest)
            except (requests.RequestException, VnoiError):
                notes.append("Không tải được bản phát lại của contest: nếu có người/đội thi tại chỗ thì bảng này đang thiếu họ.")
            else:
                onsite = sum(bool(p.get("ghost")) for p in history["participations"])
                if onsite:
                    replayed, rows = history, replay(data, history, history["duration"])
                    notes.append(f"Gồm cả {onsite} người/đội thi tại chỗ, không chỉ người thi trên VNOI.")
        head += f" ({'đã kết thúc' if contest.get('ended') else 'ĐANG DIỄN RA'}): {len(rows)} người"
        if any(p["rank"] == "???" for p in rows):
            head = f"Bảng xếp hạng {key} đang bị ban tổ chức ẩn, chỉ thấy điểm của bạn"
        if contest.get("is_frozen"):
            notes.append("Bảng đang đóng băng: các lượt nộp gần cuối giờ chưa được công bố.")
    if replayed and contest["format"] == "ioi16" and any(len(sub) < 5 for sub in replayed["subs"]):
        notes.append("Contest này cộng điểm từng subtask qua nhiều lần nộp, nhưng VNOI không cho biết điểm subtask của mỗi lần, "
                     "nên điểm của một số người có thể thấp hơn thật.")
    if contest.get("run_pretests_only"):
        notes.append("Điểm hiện tại chỉ tính trên pretest, có thể giảm khi chấm đủ test.")
    if not rows:
        return f"{head}\nChưa có ai trong bảng, hoặc ban tổ chức đang ẩn bảng."

    def is_me(row: dict) -> bool:
        return row["id"] == own["id"] if own else row["user"]["username"] == me

    names = {name.strip().lower() for name in users or []} - {""}
    mine = next((i for i, row in enumerate(rows) if is_me(row)), None)
    shown = set(range(min(max(0, top), MAX_TOP, len(rows))))
    if mine is not None:
        shown |= set(range(max(0, mine - AROUND), min(len(rows), mine + AROUND + 1)))
    shown |= {i for i, row in enumerate(rows) if row["user"]["username"].lower() in names}

    lines, previous = [head, *(f"⚠ {note}" for note in notes), ""], -1
    for i in sorted(shown):
        if i > previous + 1:
            lines.append("...")
        row, previous = rows[i], i
        lines.append(f"{row['rank']}. {_name(row['user'])}{' (BẠN)' if i == mine else ''} | {_describe(row, data)}")
    missing = names - {row["user"]["username"].lower() for row in rows}
    if missing:
        lines.append(f"Không có trong bảng: {', '.join(sorted(missing))}")
    if me and mine is None:
        runs = _finished_virtual_runs(key, me) if contest.get("ended") else []
        for run in runs:
            place = 1 + sum(_order(row) < _order(run) for row in rows)
            lines.append(f"Lượt thi ảo {run['virtual']} của bạn ({me}): {_describe(run, data)} → ngang hạng {place} nếu thi thật")
        if not runs:
            lines.append(f"Tài khoản {me} không có trong bảng này.")
    if len(rows) > 1:
        lines += ["", "Từng bài:", *_solved_counts([row for i, row in enumerate(rows) if not own or i != mine], problems)]
    return "\n".join(lines)
