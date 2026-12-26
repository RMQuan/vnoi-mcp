"""Tách các ví dụ của đề, nguyên văn, để chạy thử code"""
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup, Tag

from vnoi_mcp.problems.page import contest_warning, find_body, pdf_file, read_pdf
from vnoi_mcp.session import VnoiError, fetch, url_for


def _kind(heading: str) -> str | None:
    if re.search(r"output|kết quả|(?:dữ liệu|đầu) ra\b|\.out\b", heading, re.I):
        return "output"
    return "input" if re.search(r"input|dữ liệu|đầu vào|\.inp?\b", heading, re.I) else None


def parse_samples(body: Tag) -> tuple[list[dict[str, str]], bool]:
    """(các ví dụ {"input", "output"}, có khối nào không ghép được hay không), giữ nguyên từng ký tự.
    VNOI viết "Sample Input 1" rồi <pre>, hoặc "Sample 1"/"Ví dụ" rồi các mục con Input, Output."""
    samples, unsure, headings = [], False, []             # headings: các tiêu đề đang mở, từ ngoài vào trong
    for el in body.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "pre"]):
        if el.name != "pre":
            level = int(el.name[1])
            headings = [h for h in headings if h[0] < level] + [(level, el.get_text(" ", strip=True))]
            continue
        # Khối <pre> ngoài phần ví dụ (định dạng input, câu lệnh mẫu...) không phải là test
        if not any(re.search(r"sample|example|ví dụ|mẫu", text, re.I) for _, text in headings):
            continue
        kind = _kind(headings[-1][1])
        if kind is None:                      # ví dụ như hình vẽ trong phần giải thích
            continue
        text = "".join("\n" if getattr(x, "name", None) == "br" else x if isinstance(x, str) else ""
                       for x in el.descendants).replace("\r\n", "\n")
        if kind == "input":
            unsure |= bool(samples) and "output" not in samples[-1]
            samples.append({"input": text})
        elif samples and "output" not in samples[-1]:
            samples[-1]["output"] = text
        else:
            unsure = True
    complete = [x for x in samples if len(x) == 2]
    return complete, unsure or len(complete) < len(samples)


def _save_samples(samples: list[dict[str, str]], code: str, folder: Path) -> list[str]:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", code):         # mã bài được dùng làm tên file
        raise VnoiError(f"Mã bài không hợp lệ: {code!r}")
    if not folder.is_absolute() or not folder.is_dir():
        raise VnoiError(f"save_dir phải là đường dẫn tuyệt đối tới một thư mục đã có, nhận được {str(folder)!r}")
    files = {folder / f"{code}_{i}.{ext}": sample[kind].encode() for i, sample in enumerate(samples, 1)
             for kind, ext in (("input", "in"), ("output", "out"))}
    changed = [str(path) for path, data in files.items() if path.exists() and path.read_bytes() != data]
    if changed:
        raise VnoiError(f"Đã có file khác nội dung, tool không ghi đè: {', '.join(changed)}")
    for path, data in files.items():
        if not path.exists():
            with path.open("xb") as f:
                f.write(data)
    return [str(path) for path in files]


def get_samples(s: requests.Session, code: str, save_dir: str = "") -> str:
    """Các ví dụ của đề, nguyên văn, để chạy thử code trước khi nộp"""
    code = code.strip()
    html = fetch(s, url_for("problem", code))
    soup = BeautifulSoup(html, "html.parser")
    body = find_body(soup)
    if body is None:
        raise VnoiError(f"Không đọc được đề bài {code} (sai mã hoặc không có quyền xem?)")
    samples, unsure = parse_samples(body)
    notes = ["Có khối ví dụ không ghép được chắc chắn nên đã bỏ qua, hãy đối chiếu với đề."] if unsure else []
    if not samples:
        try:
            data = pdf_file(s, body)
            pdf = read_pdf(data, soup, code) if data else None
        except VnoiError as e:
            raise VnoiError(f"Không tách được ví dụ của bài {code}: {e}. Hãy đọc đề bằng vnoi_get_problem.") from e
        if pdf:
            samples = pdf.samples
            notes = ["Ví dụ tách từ PDF: dấu cách liền nhau, thụt đầu dòng và dòng trống có thể khác bản gốc.", *pdf.notes]
    if not samples:
        raise VnoiError(f"Không tách được ví dụ của bài {code} (đề không ghi ví dụ theo cách thường gặp). "
                        "Hãy đọc đề bằng vnoi_get_problem.")

    io = {e.select_one(".pi-name").get_text(strip=True): e.select_one(".pi-value").get_text(" ", strip=True)
          for e in soup.select("div.problem-info-entry") if e.select_one(".pi-name") and e.select_one(".pi-value")}
    lines = [f"{contest_warning(s, soup)}{len(samples)} ví dụ của bài {code}. "
             f"Bài đọc từ {io.get('Input:', 'stdin')}, ghi ra {io.get('Output:', 'stdout')}."]
    lines += [f"⚠ {note}" for note in notes]
    if save_dir.strip():
        lines += ["Đã lưu:", *_save_samples(samples, code, Path(save_dir).expanduser())]
    else:
        for i, sample in enumerate(samples, 1):
            for kind in ("input", "output"):
                text = sample[kind]
                lines.append(f"\nVí dụ {i}, {kind}:\n```\n{text}{'' if text.endswith(chr(10)) else chr(10)}```")
    lines.append("\nBài có nhiều đáp án đúng thì output khác ví dụ chưa chắc là sai.")
    return "\n".join(lines)
