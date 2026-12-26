"""Đọc chữ trong đề PDF.

Hàm lấy chữ có sẵn của các thư viện làm mất số mũ (10^9 thành 109) và trộn hai cột của bảng ví dụ. Vì vậy ở đây chỉ lấy
vị trí từng ký tự và các đường kẻ, rồi tự dựng lại dòng, chỉ số và bảng."""
import ctypes
import re
import threading
import unicodedata
from bisect import bisect_left, bisect_right
from contextlib import contextmanager
from dataclasses import dataclass, field
from math import hypot

import requests

from vnoi_mcp.session import BASE_URL, LOGIN_ERROR, VnoiError, is_login_url, plain

# Link PDF do người ra đề điền, nên chỉ tải từ hai nơi VNOI dùng để chứa đề, không tải từ địa chỉ bất kỳ
PDF_HOSTS = (f"{BASE_URL}/", "https://vnoi-admin.github.io/")
MAX_BYTES = 20_000_000
MAX_PAGES = 40
MAX_CHARS = 20_000                            # mỗi trang
MAX_RULES = 1500                              # hình vẽ có thể gồm hàng nghìn nét, khi đó không tìm bảng nữa
UNREADABLE = "\ufffd"
# Font toán của TeX đôi khi không kèm bảng mã Unicode, PDFium trả về mã thô của ký tự. CMSY không có chữ số hay chữ
# thường, nên thấy chúng thì chắc chắn là mã thô. \uf8ff và ⇥ là cách macOS ghi lại hai mã \x14 và \x02.
TEX_GLYPHS = {
    "CMSY": {"\x00": "−", "\x01": "·", "\x02": "×", "⇥": "×", "\x0f": "•", "\x14": "≤", "\uf8ff": "≤", "\x15": "≥",
             "!": "→", ")": "⇒", ";": "∅", "[": "∪", "^": "∧", "_": "∨", **dict(zip("0123689", "′∞∈∋\u0338∀∃")),
             **dict(zip("bcdefghijkp", "⌊⌋⌈⌉{}⟨⟩|∥√"))},
    "CMEX": {"P": "∑", "X": "∑", "Q": "∏", "Y": "∏", "p": "√", "\x00": "(", "\x01": ")", "\x12": "(", "\x13": ")"},
    "CMMI": {"`": "ℓ"},
}
# Dấu gạch nối cuối dòng (PDFium đổi thành \x02), dấu chấm đầu dòng, và các mảnh ghép của ngoặc vuông lớn
OTHER_GLYPHS = {"\x02": "-", "\x88": "•", "\uf0b7": "•", **dict.fromkeys("\uf8ee\uf8ef\uf8f0", "["),
                **dict.fromkeys("\uf8f9\uf8fa\uf8fb", "]")}
# PDFium không cho hai luồng dùng cùng lúc, mà server có thể chạy nhiều tool song song
_pdfium_lock = threading.Lock()


@dataclass(slots=True, eq=False)
class Char:
    text: str
    x0: float
    x1: float
    y: float                                  # đường chân chữ, trục y hướng lên trên
    size: float
    space: bool = False                       # có dấu cách ngay trước
    scripts: list[list["Char"]] = field(default_factory=list)       # chỉ số trên/dưới gắn vào ký tự này


@dataclass(slots=True)
class Line:
    text: str
    y: float
    size: float
    x1: float


@dataclass(slots=True)
class Cell:
    left: float
    right: float
    lines: list[Line]

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)


@dataclass(slots=True)
class Table:
    y: float                                  # mép trên
    rows: list[list[Cell]]


Block = Line | Table


# ---- lấy ký tự và đường kẻ từ PDFium

def _read_chars(raw, page) -> tuple[list[Char], list[tuple[Char, str]]]:
    """Mọi ký tự trên trang, và riêng các ký tự lấy từ font công thức của Word kèm mã gốc trong file"""
    n = raw.FPDFText_CountChars(page)
    if n > MAX_CHARS:
        raise VnoiError(f"có trang chứa tới {n} ký tự, quá giới hạn của tool")
    x, y, box, matrix = ctypes.c_double(), ctypes.c_double(), raw.FS_RECTF(), raw.FS_MATRIX()
    name, flags = ctypes.create_string_buffer(128), ctypes.c_int()
    chars, space, high, slash = [], False, 0, False
    word_math: list[tuple[Char, str]] = []
    hint = False                              # PDFium cho rằng ở đây có dấu cách
    for i in range(n):
        code = raw.FPDFText_GetUnicode(page, i)
        if raw.FPDFText_IsGenerated(page, i) == 1:
            hint = True
            continue
        if 0xD800 <= code < 0xDC00:           # chữ nghiêng của công thức Word nằm ngoài BMP nên bị tách làm hai nửa
            high = code
            continue
        if 0xDC00 <= code < 0xE000 and high:
            code = 0x10000 + ((high - 0xD800) << 10) + (code - 0xDC00)
        high = 0
        text = chr(code) if not 0xD800 <= code < 0xE000 else UNREADABLE
        if text.isspace():
            space = True
            continue
        if text == "\xad":                    # dấu ngắt từ mềm
            text = "-"
        elif unicodedata.category(text) == "Cf":                # ký tự ẩn, không có hình
            continue
        if unicodedata.category(text) == "Mn" and text != "\u0338":
            if chars:                         # dấu tiếng Việt viết rời
                chars[-1].text = unicodedata.normalize("NFC", chars[-1].text + text)
            continue
        raw.FPDFText_GetCharOrigin(page, i, x, y)
        raw.FPDFText_GetLooseCharBox(page, i, box)
        raw.FPDFText_GetMatrix(page, i, matrix)
        size = raw.FPDFText_GetFontSize(page, i) * hypot(matrix.c, matrix.d) or 1.0
        base = y.value
        raw.FPDFText_GetFontInfo(page, i, name, 128, flags)
        family = name.value.decode(errors="replace").split("+")[-1].replace(" ", "").upper()
        word, original, family = family.startswith("CAMBRIAMATH"), text, family[:4]
        text = TEX_GLYPHS.get(family, {}).get(text) or OTHER_GLYPHS.get(text, text)
        if family == "CMEX":                  # ký hiệu lớn treo xuống dưới chân chữ, phải kéo về đúng dòng
            left, right, bottom, top = (ctypes.c_double() for _ in range(4))
            raw.FPDFText_GetCharBox(page, i, left, right, bottom, top)
            base = (top.value + bottom.value) / 2 - size / 4
        if 0x1D400 <= ord(text) < 0x1D800:    # chữ toán in nghiêng → chữ thường
            text = unicodedata.normalize("NFKC", text)
        elif unicodedata.category(text) in ("Cc", "Cn", "Co", "Cs"):
            text = UNREADABLE
        if text == "\u0338":                  # TeX vẽ ≠ bằng một nét gạch rồi dấu =
            slash = True
            space = space or bool(chars) and x.value - chars[-1].x1 > 0.15 * size
            continue
        if slash:
            text, slash = unicodedata.normalize("NFC", text + "\u0338"), False
        # Word giả chữ nghiêng bằng cách kéo xiên, khung chữ khi đó lấn sang phải nhiều hơn thật
        slant = abs(matrix.c / matrix.d) * max(box.top - y.value, 0) if matrix.d else 0
        # Khe hẹp (chữ f nghiêng lấn sang phải): tin PDFium nếu hai bên là chữ cái. Với số và dấu câu nó hay báo nhầm.
        if hint and chars and text.isalpha() and chars[-1].text.isalpha() and x.value - chars[-1].x1 > 0.05 * size:
            space = True
        chars.append(Char(text, x.value, max(box.right - slant, x.value), base, size, space))
        if word:
            word_math.append((chars[-1], original))
        space = hint = False
    return chars, word_math


def _distrust_word_math(symbols: list[tuple[Char, str]]) -> None:
    """Word trên macOS có khi đánh số lại các chữ nhỏ trong công thức thành ! " # $... 0 1, nên a_n thành a_0.
    Dấu câu lạ là dấu hiệu nhận ra, còn chữ số thì trông như thật: phải bỏ cả nhóm chữ nhỏ."""
    normal = 0.85 * max((c.size for c, _ in symbols), default=0)
    if any(code in '"#$%' or code == "!" and c.size < normal for c, code in symbols):
        for c, code in symbols:
            if code.isascii() and (c.size < normal or code in "!\"#$%&'*"):
                c.text = UNREADABLE


def _read_lost_glyphs(raw, page, textpage) -> list[Char]:
    """Chữ có nét trên trang nhưng file không cho biết là ký tự gì (công thức của Word đời cũ).
    Mọi thư viện đều coi đó là dấu cách. Phải đánh dấu lại, nếu không người đọc không biết đề bị thiếu công thức."""
    lost = []
    box = [ctypes.c_float() for _ in range(4)]
    buffer = (ctypes.c_ushort * 256)()
    for i in range(raw.FPDFPage_CountObjects(page)):
        obj = raw.FPDFPage_GetObject(page, i)
        if raw.FPDFPageObj_GetType(obj) != raw.FPDF_PAGEOBJ_TEXT:
            continue
        n = raw.FPDFTextObj_GetText(obj, textpage, buffer, 512) // 2
        if n > 256 or any(not chr(c).isspace() for c in buffer[:n] if c):
            continue
        raw.FPDFPageObj_GetBounds(obj, *box)
        left, bottom, right, top = (v.value for v in box)
        if right - left > 0.5 and top - bottom > 0.5:         # dấu cách thật thì không có nét nào
            size = ctypes.c_float()
            raw.FPDFTextObj_GetFontSize(obj, size)
            m = raw.FS_MATRIX()
            raw.FPDFPageObj_GetMatrix(obj, m)
            height = size.value * hypot(m.c, m.d) or 1.0
            lost.append(Char(UNREADABLE, left, right, (top + bottom) / 2 - height / 4, height))
    return lost


Rule = tuple[float, float, float]             # (vị trí, từ, đến)


def _read_rules(raw, page) -> tuple[list[Rule], list[Rule]]:
    """Các đường kẻ (ngang, dọc) trên trang. Đường kẻ có thể là một nét, hoặc một hình chữ nhật tô đặc rất mỏng."""
    across, down = [], []

    def add(x0, y0, x1, y1):
        x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        if y1 - y0 <= 2 < x1 - x0:
            across.append(((y0 + y1) / 2, x0, x1))
        elif x1 - x0 <= 2 < y1 - y0:
            down.append(((x0 + x1) / 2, y0, y1))

    def visit(obj, outer, depth):
        m = raw.FS_MATRIX()
        raw.FPDFPageObj_GetMatrix(obj, m)
        a, b, c, d, e, f = outer
        m = (m.a * a + m.b * c, m.a * b + m.b * d, m.c * a + m.d * c, m.c * b + m.d * d,
             m.e * a + m.f * c + e, m.e * b + m.f * d + f)
        kind = raw.FPDFPageObj_GetType(obj)
        if kind == raw.FPDF_PAGEOBJ_FORM and depth < 5:
            for i in range(raw.FPDFFormObj_CountObjects(obj)):
                visit(raw.FPDFFormObj_GetObject(obj, i), m, depth + 1)
        if kind != raw.FPDF_PAGEOBJ_PATH or len(across) + len(down) > MAX_RULES:
            return
        fill, stroke = ctypes.c_int(), ctypes.c_int()
        raw.FPDFPath_GetDrawMode(obj, fill, stroke)
        parts, x, y = [], ctypes.c_float(), ctypes.c_float()  # mỗi phần: các (điểm, có nối thẳng tới từ điểm trước không)
        for i in range(min(raw.FPDFPath_CountSegments(obj), 4 * MAX_RULES)):
            segment = raw.FPDFPath_GetPathSegment(obj, i)
            raw.FPDFPathSegment_GetPoint(segment, x, y)
            point = (x.value * m[0] + y.value * m[2] + m[4], x.value * m[1] + y.value * m[3] + m[5])
            kind = raw.FPDFPathSegment_GetType(segment)
            if kind == raw.FPDF_SEGMENT_MOVETO or not parts:
                parts.append([(point, False)])
            else:
                parts[-1].append((point, kind == raw.FPDF_SEGMENT_LINETO))
            if raw.FPDFPathSegment_GetClose(segment):
                parts[-1].append((parts[-1][0][0], True))
        for part in parts:
            if stroke.value:
                for (p, _), (q, straight) in zip(part, part[1:]):
                    if straight:
                        add(*p, *q)
            elif fill.value:
                xs, ys = zip(*(point for point, _ in part))
                add(min(xs), min(ys), max(xs), max(ys))

    for i in range(raw.FPDFPage_CountObjects(page)):
        visit(raw.FPDFPage_GetObject(page, i), (1, 0, 0, 1, 0, 0), 0)
    return ([], []) if len(across) + len(down) > MAX_RULES else (across, down)


# ---- dựng lại dòng

def _attach_scripts(chars: list[Char]) -> list[Char]:
    """Gắn chỉ số trên/dưới vào ký tự đứng ngay trước nó. Trả về các ký tự còn lại."""
    for c in chars:                           # có thể đã được gắn ở một lần thử ghép phân số không thành
        c.scripts = []
    runs: list[list[Char]] = []               # các ký tự liền nhau, cùng cỡ, cùng đường chân
    for c in chars:
        last = runs[-1][-1] if runs else None
        if last and abs(c.y - last.y) < 0.05 * c.size and abs(c.size - last.size) < 0.05 * c.size \
                and -0.5 * c.size < c.x0 - last.x1 < c.size:
            runs[-1].append(c)
        else:
            runs.append([c])
    rest = []
    biggest = max((c.size for c in chars), default=0)
    by_right = sorted(chars, key=lambda c: c.x1)                # để chỉ xét các ký tự kết thúc gần chỗ chỉ số bắt đầu
    for run in runs:
        first = run[0]
        reach = 0.3 * biggest
        nearby = by_right[bisect_left(by_right, first.x0 - reach, key=lambda c: c.x1):
                          bisect_right(by_right, first.x0 + reach, key=lambda c: c.x1)]
        hosts = [h for h in nearby if h.size > 1.15 * first.size and abs(first.x0 - h.x1) < 0.3 * h.size
                 and 0.08 * h.size < abs(first.y - h.y) < 0.75 * h.size]
        if hosts:
            min(hosts, key=lambda h: (abs(first.x0 - h.x1) + abs(first.y - h.y), h.size)).scripts.append(run)
        else:
            rest += run
    return rest


def _render(chars: list[Char]) -> tuple[str, float]:
    """Ghép các ký tự của một dòng, trả về (chữ, mép phải)"""
    out, right = "", None
    for c in sorted(chars, key=lambda c: c.x0):
        if right is not None:
            gap = c.x0 - right
            out += "    " if gap > 2 * c.size else " " if c.space or gap > 0.15 * c.size else ""
        out += c.text
        right = max(c.x1, right or c.x1)
        for script in sorted(c.scripts, key=lambda s: s[0].y):  # chỉ số dưới trước, trên sau
            text, end = _render(script)
            mark = "^" if script[0].y > c.y else "_"
            out += f"{mark}{text}" if len(text) == 1 else f"{mark}{{{text}}}"
            right = max(right, end)
    return out, right or 0.0


def _next_to(y: float, chars: list[Char]) -> list[Char]:
    """Dòng chữ nằm sát một nét ngang, kèm chỉ số của nó. Dòng kế tiếp của đoạn văn ở xa hơn nên không bị lẫn vào."""
    nearest = min(chars, key=lambda c: abs(c.y - y), default=None)
    line = [c for c in chars if abs(c.y - y) < 1.35 * nearest.size]
    if not line:                              # không có chữ, hoặc chữ gần nhất cũng ở xa nét
        return []
    reach = max(abs(c.y - y) for c in line) + 0.4 * max(c.size for c in line)
    return [c for c in chars if abs(c.y - y) <= reach]


def _fold_formulas(chars: list[Char], across: list[Rule], down: list[Rule]) -> list[Char]:
    """Phân số và căn thức được vẽ bằng một nét ngang. Đổi thành (tử/mẫu) và √(...) trên cùng một dòng."""
    for y, x0, x1 in sorted(across, key=lambda r: r[2] - r[1]):               # nét ngắn trước, vì phân số có thể lồng nhau
        # Nét chạm một nét dọc là cạnh của hình vẽ hay bảng
        if x1 - x0 > 250 or any(x0 - 2 <= x <= x1 + 2 and a - 2 <= y <= b + 2 for x, a, b in down):
            continue
        near = [c for c in chars if abs(c.y - y) < 2.5 * c.size and c.x1 > x0 - 5 and c.x0 < x1 + 5]
        within = [c for c in near if x0 - 1.5 <= (c.x0 + c.x1) / 2 <= x1 + 1.5]
        below = _next_to(y, [c for c in within if 0.3 * c.size < y - c.y])
        above = _next_to(y, [c for c in within if c.y >= y])
        size = max((c.size for c in above), default=0)
        # Phép cộng đặt dọc: phía trên nét có nhiều dòng cùng cỡ chữ thường
        stacked = size > 0.95 * max((c.size for c in near), default=0) and any(
            abs(c.size - size) < 0.05 * size and 1.3 * size < c.y - y < 2.2 * size for c in within)
        root = next((c for c in near if c.text == "√" and abs(c.x1 - x0) < 2), None)
        if root and below:
            used, text, base = [root, *below], f"√({_render(_attach_scripts(below))[0]})", max(below, key=lambda c: c.size).y
        else:
            part = above + below
            # Nét của phân số dài vừa bằng phần rộng hơn, và hai bên tử, mẫu không có chữ. Gạch chân thì không như vậy.
            if not above or not below or min(c.x0 for c in part) - x0 > 3 or x1 - max(c.x1 for c in part) > 3 or any(
                    c not in part and any(abs(c.y - p.y) < 1 for p in part)
                    and min(abs(c.x1 - x0), abs(c.x0 - x1)) < 0.4 * c.size for c in near):
                continue
            lines = [*_to_lines(above), *_to_lines(below)]
            if stacked or len(lines) != 2:
                continue
            top, bottom = (line.text for line in lines)
            top, bottom = (t if re.fullmatch(r"\d+|\w", t) else f"({t})" for t in (top, bottom))
            used, text, base = part, f"({top}/{bottom})", y - 0.3 * max(c.size for c in part)
        gone = {id(c) for c in used}
        chars = [c for c in chars if id(c) not in gone]
        chars.append(Char(text, min(c.x0 for c in used), max(x1, *(c.x1 for c in used)), base, max(c.size for c in used)))
    return chars


def _to_lines(chars: list[Char]) -> list[Line]:
    """Các dòng chữ từ trên xuống"""
    groups: list[list[Char]] = []
    for c in sorted(_attach_scripts(chars), key=lambda c: -c.y):
        if groups and groups[-1][0].y - c.y < 0.35 * max(c.size, groups[-1][0].size):
            groups[-1].append(c)
        else:
            groups.append([c])
    lines = []
    for group in groups:
        text, right = _render(group)
        text = re.sub(f"{UNREADABLE}(\\s*{UNREADABLE})+", UNREADABLE, text)
        lines.append(Line(text, group[0].y, max(c.size for c in group), right))
    return lines


# ---- tìm bảng

def _snap(values: list[float]) -> dict[float, float]:
    """Gộp các vị trí gần như trùng nhau (hai mép của cùng một đường kẻ) về một giá trị"""
    out, last = {}, None
    for v in sorted(values):
        if last is None or v - last > 3:
            last = v
        out[v] = last
    return out


def _grids(across: list[Rule], down: list[Rule]) -> list[tuple[list[Rule], list[Rule]]]:
    """Chia các đường kẻ thành từng nhóm chạm nhau: mỗi nhóm có thể là một bảng"""
    parent = list(range(len(across) + len(down)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, (y, x0, x1) in enumerate(across):
        for j, (x, y0, y1) in enumerate(down, len(across)):
            if x0 - 2 <= x <= x1 + 2 and y0 - 2 <= y <= y1 + 2:
                parent[root(i)] = root(j)
    groups: dict[int, tuple[list[Rule], list[Rule]]] = {}
    for i, rule in enumerate(across + down):
        groups.setdefault(root(i), ([], []))[i >= len(across)].append(rule)
    return [g for g in groups.values() if len(g[0]) >= 2 and len(g[1]) >= 3]


def _cell_of(c: Char, across: list[Rule], down: list[Rule]) -> tuple[float, float, float, float] | None:
    """Bốn đường kẻ gần nhất bao quanh ký tự: (trên, dưới, trái, phải)"""
    x, y = (c.x0 + c.x1) / 2, c.y + c.size / 4
    beside = [v for v, y0, y1 in down if y0 - 1 <= y <= y1 + 1]
    above = [h for h, x0, x1 in across if x0 - 1 <= x <= x1 + 1]
    try:
        return (min(h for h in above if h >= y), max(h for h in above if h < y),
                max(v for v in beside if v <= x), min(v for v in beside if v > x))
    except ValueError:                        # thiếu một cạnh: không nằm trong ô nào
        return None


def _take_tables(chars: list[Char], across: list[Rule], down: list[Rule]) -> tuple[list[Table], list[Char]]:
    """Tách các bảng có kẻ khung ra khỏi phần chữ thường"""
    tables = []
    for hs, vs in _grids(across, down):
        ys, xs = _snap([h[0] for h in hs]), _snap([v[0] for v in vs])
        hs, vs = [(ys[h[0]], *h[1:]) for h in hs], [(xs[v[0]], *v[1:]) for v in vs]
        cells: dict[tuple, list[Char]] = {}
        for c in chars:
            key = _cell_of(c, hs, vs)
            if key:
                cells.setdefault(key, []).append(c)
        rows: dict[float, set[tuple]] = {}
        for top, bottom, *_ in list(cells):   # thêm các ô trống cùng hàng
            edges = sorted({v for v, y0, y1 in vs if y0 - 1 <= (top + bottom) / 2 <= y1 + 1})
            rows.setdefault(top, set()).update((top, bottom, *pair) for pair in zip(edges, edges[1:]))
        for key in cells:
            rows[key[0]].add(key)
        # Khung chỉ có một ô (đóng khung cả đoạn văn) hoặc hình vẽ gần như không có chữ thì không phải là bảng
        if max((len(row) for row in rows.values()), default=0) < 2 or 2 * len(cells) < sum(map(len, rows.values())):
            continue
        inside = {id(c) for group in cells.values() for c in group}
        chars = [c for c in chars if id(c) not in inside]
        tables.append(Table(max(rows), [
            [Cell(key[2], key[3], _to_lines(cells.get(key, []))) for key in sorted(rows[top], key=lambda k: k[2])]
            for top in sorted(rows, reverse=True)]))
    return tables, chars


@contextmanager
def open_pdf(data: bytes):
    """Mở file bằng PDFium và giữ khóa tới khi dùng xong"""
    import pypdfium2 as pdfium                # nạp khi cần, để server khởi động nhanh
    with _pdfium_lock:
        try:
            doc = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as e:
            raise VnoiError(f"file PDF bị hỏng hoặc có mật khẩu ({e})") from e
        try:
            if len(doc) > MAX_PAGES:
                raise VnoiError(f"file PDF dài {len(doc)} trang, quá giới hạn {MAX_PAGES} trang")
            yield doc
        finally:
            doc.close()


def read_pages(data: bytes) -> list[list[Block]]:
    """Nội dung từng trang: các dòng chữ và các bảng, theo thứ tự từ trên xuống"""
    import pypdfium2.raw as raw
    pages, symbols = [], []
    with open_pdf(data) as doc:
        for page in doc:
            textpage = page.get_textpage()
            chars, word_math = _read_chars(raw, textpage)
            pages.append((chars + _read_lost_glyphs(raw, page, textpage), *_read_rules(raw, page)))
            symbols += word_math
            page.close()
    _distrust_word_math(symbols)
    out = []
    for chars, across, down in pages:
        tables, chars = _take_tables(chars, across, down)
        chars = _fold_formulas(chars, across, down)
        out.append(sorted([*_to_lines(chars), *tables], key=lambda b: -b.y))
    return out


# ---- ghép các trang, chọn đúng bài, tách ví dụ

INPUT_HEAD = r"(?:(?:sample|example|standard|ví dụ|test)\s*)?(?:input|stdin|dữ liệu(?: vào)?|[\w*]+\.inp?)(?:\s*#?\d+)?"
OUTPUT_HEAD = r"(?:(?:sample|example|standard|ví dụ|test)\s*)?(?:output|stdout|kết quả(?: ra)?|[\w*]+\.(?:out|ans))(?:\s*#?\d+)?"
PROBLEM_HEAD = re.compile(r"(?:bài|problem|câu|task)\s+(\d{1,2}|[A-Z])\b(?!\s*[,;)])", re.I)


@dataclass(slots=True)
class PdfText:
    markdown: str
    samples: list[dict[str, str]]
    notes: list[str]                          # những điều người đọc cần dè chừng
    pages: list[int]                          # bài này nằm ở các trang nào, đếm từ 1


def page_list(pages: list[int]) -> str:
    """[1, 2, 3, 5] → "1-3,5" """
    runs: list[list[int]] = []
    for n in pages:
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in runs)


def _all_text(block: Block) -> str:
    return block.text if isinstance(block, Line) else "\n".join(cell.text for row in block.rows for cell in row)


def _is(pattern: str, text: str) -> bool:
    return re.fullmatch(pattern, " ".join(text.split()).strip(" :"), re.I) is not None


def _sample_columns(cells: list[Cell]) -> tuple[int, int] | None:
    """Vị trí cột input và output nếu đây là hàng tiêu đề của bảng ví dụ"""
    ins = [i for i, c in enumerate(cells) if _is(INPUT_HEAD, c.text)]
    outs = [i for i, c in enumerate(cells) if _is(OUTPUT_HEAD, c.text)]
    return (ins[0], outs[0]) if len(ins) == len(outs) == 1 else None


def _running_lines(pages: list[list[Block]]) -> set[int]:
    """id của các dòng đầu trang, chân trang: những dòng lặp lại ở nhiều trang, không kể số trang"""
    def key(line: Line) -> str:
        return re.sub(r"\d+", "#", line.text)

    seen: dict[str, int] = {}
    for page in pages:
        for text in {key(b) for b in page if isinstance(b, Line)}:
            seen[text] = seen.get(text, 0) + 1
    return {id(b) for page in pages for b in page if isinstance(b, Line) and seen[key(b)] > 1}


def _join_pages(pages: list[list[Block]], running: set[int]) -> tuple[list[Block], bool]:
    """Nối các trang, ghép lại bảng bị cắt đôi. Trả thêm: có chỗ cắt nào không biết ghép ra sao hay không."""
    out: list[Block] = []
    unsure = False
    for page in pages:
        table = next((b for b in page if isinstance(b, Table)), None)
        before = next((b for b in reversed(out) if isinstance(b, Table)), None)
        if table and before and len(table.rows[0]) == len(before.rows[-1]) \
                and all(abs(a.left - b.left) < 5 for a, b in zip(table.rows[0], before.rows[-1])) \
                and _sample_columns(table.rows[0]) is None:
            # Giữa hai mảnh chỉ được có đầu trang, chân trang
            between = out[out.index(before) + 1:] + page[:page.index(table)]
            if all(id(b) in running for b in between):
                first = table.rows[0]
                if all(c.lines for c in first):           # hàng mới, hay phần tiếp của hàng cũ? Nhìn trang không biết được
                    unsure = True
                else:
                    for old, new in zip(before.rows[-1], first):
                        old.lines += new.lines
                    table.rows.pop(0)
                before.rows += table.rows
                page = [b for b in page if b is not table]
        out += page
    return out, unsure


def _own_part(blocks: list[Block], title: str, code: str) -> tuple[list[Block], str, bool]:
    """File đề thi gồm nhiều bài: chỉ giữ phần của bài đang đọc. Trả về (nội dung, lời nhắc, có chắc đúng bài hay không)"""
    heads = [(i, m.group(1).upper()) for i, b in enumerate(blocks)
             if isinstance(b, Line) and len(b.text) < 100 and ". . ." not in b.text and "...." not in b.text
             and (m := PROBLEM_HEAD.match(b.text))]
    starts = [(i, label) for n, (i, label) in enumerate(heads) if n == 0 or heads[n - 1][1] != label]
    if len({label for _, label in starts}) < 2:
        return blocks, "", True

    names = {plain(re.split(r"\s[-–]\s|:\s", title)[-1]), plain(code.split("_")[-1])} - {""}
    mine = [n for n, (i, _) in enumerate(starts)
            if any(f" {name} " in f" {plain(blocks[i].text)} " for name in names if len(name) > 1)]
    if len(mine) != 1:
        return blocks, "File này gồm nhiều bài và tool không chắc phần nào là của bài này: hãy đối chiếu tên bài.", False
    end = starts[mine[0] + 1][0] if mine[0] + 1 < len(starts) else len(blocks)
    return blocks[starts[mine[0]][0]:end], "File gốc gồm nhiều bài, ở đây chỉ trích phần của bài này.", True


def _sample_text(cell: Cell) -> str:
    return "".join(f"{re.sub(' +', ' ', line.text).replace('−', '-')}\n" for line in cell.lines)


def _wrapped(cell: Cell) -> bool:
    """Có dòng nào dài chạm mép ô không: khi đó có thể một dòng của ví dụ đã bị ngắt làm hai"""
    return any(cell.right - line.x1 < 1.5 * line.size for line in cell.lines[:-1])


def download(s: requests.Session, url: str, what: str = "file PDF", limit: int = MAX_BYTES) -> bytes:
    """Tải file PDF hoặc hình của đề. Cookie chỉ được gửi tới VNOI vì session gắn nó với đúng tên miền đó."""
    if not url.startswith(PDF_HOSTS):
        raise VnoiError(f"{what} nằm ngoài các trang của VNOI nên tool không tự tải")
    with s.get(url, stream=True) as r:
        if is_login_url(r.url):
            raise VnoiError(LOGIN_ERROR)
        if r.status_code != 200:
            raise VnoiError(f"tải {what} bị HTTP {r.status_code}")
        data = b""
        for chunk in r.iter_content(1 << 16):
            data += chunk
            if len(data) > limit:
                raise VnoiError(f"{what} lớn hơn {limit / 1_000_000:g}MB")
    return data


def read_statement(data: bytes, title: str, code: str) -> PdfText:
    """Đề bài trong file PDF, dạng Markdown, kèm các ví dụ tách được"""
    pages = read_pages(data)
    letters = sum(len(b.text) if isinstance(b, Line) else 50 for page in pages for b in page)
    if letters < 80 * len(pages):
        raise VnoiError("file PDF là ảnh chụp hoặc bản scan nên không có chữ để đọc")
    page_of = {id(b): n for n, page in enumerate(pages, 1) for b in page}
    # Ghi lại trước khi ghép trang, vì bảng bị cắt đôi sẽ dồn hết về trang trước
    unreadable = [n for n, page in enumerate(pages, 1) if any(UNREADABLE in _all_text(b) for b in page)]
    running = _running_lines(pages)
    everything, unsure = _join_pages(pages, running)
    blocks, note, sure = _own_part(everything, title, code)
    own = list(range(1, len(pages) + 1))
    if len(blocks) < len(everything):
        # Không tính đầu trang: nó nằm trên tên bài kế tiếp nên bị coi là phần cuối của bài này
        used = [page_of[id(b)] for b in blocks if id(b) not in running] or [page_of[id(b)] for b in blocks]
        own = list(range(min(used), max(used) + 1))
    notes = [note] if note else []
    empty = [n for n in own if not pages[n - 1]]
    if empty:
        notes.append(f'Trang {page_list(empty)} không có chữ nào, có thể là ảnh: hãy xem bằng vnoi_view_images(pages="{page_list(empty)}").')
    samples: list[dict[str, str]] = []
    out: list[str] = []
    wrapped = False
    for i, block in enumerate(blocks):
        if isinstance(block, Line):
            above = blocks[i - 1] if i else None
            # Cách xa dòng trên thì là đoạn mới
            if isinstance(above, Table) or above and not 0 <= above.y - block.y < 1.7 * max(above.size, block.size):
                out.append("")
            out.append(block.text)
            continue
        rows = block.rows
        columns = _sample_columns(rows[0])
        above = blocks[i - 1] if i else None
        if columns:
            rows = rows[1:]
        elif len(rows[0]) == 2 and isinstance(above, Line) and re.fullmatch(
                f"{INPUT_HEAD}\\s+{OUTPUT_HEAD}", above.text.strip(), re.I):
            columns = (0, 1)                  # tiêu đề nằm ngay trên khung
            out.pop()
        if columns is None:
            cells = [[c.text.replace("|", "\\|").replace("\n", "<br>") for c in row] for row in rows]
            width = max(map(len, cells))
            lines = [f"| {' | '.join(row + [''] * (width - len(row)))} |" for row in cells]
            out += ["", lines[0], "|" + " --- |" * width, *lines[1:]]
            continue
        for row in rows:
            if len(row) <= max(columns):
                unsure = True
                continue
            pair = {"input": _sample_text(row[columns[0]]), "output": _sample_text(row[columns[1]])}
            wrapped |= _wrapped(row[columns[0]]) or _wrapped(row[columns[1]])
            if all(pair.values()):
                samples.append(pair)
            else:
                unsure = True
            for kind, text in pair.items():
                out += ["", f"**Ví dụ {len(samples)}, {kind}:**", "```", text.rstrip("\n"), "```"]
    markdown = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
    if UNREADABLE in markdown:
        where = page_list([n for n in own if n in unreadable] or own)
        notes.append(f"Dấu {UNREADABLE} là chỗ có ký hiệu hoặc công thức mà file không cho biết là gì. ĐỪNG ĐOÁN: "
                     f'phải xem trang gốc bằng vnoi_view_images(pages="{where}").')
    if unsure:
        notes.append("Có bảng ví dụ không tách được chắc chắn, hãy đối chiếu với trang gốc bằng vnoi_view_images.")
    if wrapped:
        notes.append("Có dòng ví dụ dài chạm mép ô, có thể một dòng đã bị ngắt thành hai.")
    return PdfText(markdown, samples if sure else [], notes, own)
