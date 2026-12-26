"""Hiểu nội dung đề PDF từ các dòng và bảng mà layout.py dựng lại: ghép các trang, chọn đúng bài, tách ví dụ"""
import re
from dataclasses import dataclass

from vnoi_mcp.pdf.layout import UNREADABLE, Block, Cell, Line, Table, read_pages
from vnoi_mcp.session import VnoiError, plain

# ---- ghép các trang, chọn đúng bài, tách ví dụ

INPUT_HEAD = r"(?:(?:sample|example|standard|ví dụ|test)\s*)?(?:input|stdin|dữ liệu(?: vào)?|(?:dữ liệu )?đầu vào|[\w*]+\.inp?)(?:\s*#?\d+)?"
OUTPUT_HEAD = r"(?:(?:sample|example|standard|ví dụ|test)\s*)?(?:output|stdout|kết quả(?: ra)?|dữ liệu ra|(?:dữ liệu )?đầu ra|[\w*]+\.(?:out|ans))(?:\s*#?\d+)?"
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
                name = f"Ví dụ {len(samples)}"
            else:                             # không đánh số, để số của các ví dụ khác khớp với vnoi_get_samples
                unsure, name = True, "Ví dụ bị thiếu một nửa"
            for kind, text in pair.items():
                if text:
                    out += ["", f"**{name}, {kind}:**", "```", text.rstrip("\n"), "```"]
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
