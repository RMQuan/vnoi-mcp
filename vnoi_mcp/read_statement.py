import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, Tag
from markdownify import MarkdownConverter

from vnoi_mcp.contest import competing_in
from vnoi_mcp.pdf import PdfText, download, open_pdf, page_list, read_statement
from vnoi_mcp.pdf_view import MAX_TOTAL, MAX_VIEW_PAGES, draw_pages, parse_pages
from vnoi_mcp.session import BASE_URL, VnoiError, fetch, make_session, url_for


class _StatementConverter(MarkdownConverter):
    """markdownify, chỉnh lại ô bảng: test mẫu nhiều dòng phải giữ được xuống dòng"""

    def convert_pre(self, el, text, parent_tags):
        if "td" in parent_tags or "th" in parent_tags:
            return text.strip("\n").replace("\n", "<br>")
        return super().convert_pre(el, text, parent_tags)

    def convert_br(self, el, text, parent_tags):
        if el.find_parent("pre"):
            return "\n"
        if "td" in parent_tags or "th" in parent_tags:
            return "<br>"
        return super().convert_br(el, text, parent_tags)


def to_markdown(div: Tag) -> str:
    """Đổi phần thân đề (HTML) sang Markdown"""
    for tag, attr in (("img", "src"), ("a", "href")):
        for el in div.find_all(tag, attrs={attr: True}):
            el[attr] = urljoin(BASE_URL, el[attr])      # link tương đối → tuyệt đối
    pdf = div.find("object", attrs={"data": True})
    note = ""
    if pdf:
        note = f"**Đề ở dạng PDF:** {urljoin(BASE_URL, pdf['data'])}\n\n"
        pdf.decompose()
    for frame in div.find_all("iframe", src=True):            # ví dụ đề để trên Google Drive
        note += f"**Nội dung nhúng từ trang khác, tool không đọc được, hãy mở link:** {urljoin(BASE_URL, frame['src'])}\n\n"
        frame.decompose()
    # Tắt escape: công thức VNOJ dạng ~a_i \le 5~ mà bị thêm "\" thì sẽ sai
    text = _StatementConverter(
        heading_style="ATX", bullets="-",
        escape_underscores=False, escape_asterisks=False, escape_misc=False,
        keep_inline_images_in=["td", "th", "p", "center", "a", "span", "li"],
    ).convert_soup(div)
    return note + re.sub(r"\n{3,}", "\n\n", text).strip()


def _body(soup: BeautifulSoup) -> Tag | None:
    """Phần thân đề. VNOJ chỉ bọc đề trong một <div> riêng khi đề có từ hai khối trở lên. Đề PDF, đề nhúng từ trang khác,
    hay đề chỉ có một đoạn (một câu, một ảnh, một link) thì nằm ngay trong vùng ngoài."""
    outer = soup.select_one("div.content-description")
    if outer is None:
        return None
    for extra in outer.select(":scope > iframe:not([src]), :scope > hr, :scope > a.clarify"):
        extra.decompose()
    first = outer.find(recursive=False)       # thông báo của contest cũng là <div>, nhưng luôn nằm sau đề
    if first is None or "clarifications-area" in first.get("class", []):
        return None                           # trang không có đề
    embedded = outer.select_one(":scope > object, :scope > iframe[src]")
    return first if first.name == "div" and not embedded else outer


def _info(soup: BeautifulSoup) -> list[tuple[str, str]]:
    """Khung thông tin cạnh đề: (tên, giá trị), ví dụ ("Time limit", "1.0s")"""
    info = []
    for entry in soup.select("div.problem-info-entry"):
        name, value = entry.select_one(".pi-name"), entry.select_one(".pi-value")
        if not name or not value:
            continue
        label = name.get_text(strip=True).rstrip(":")
        info.append((label, value.get_text(" ", strip=True)))
        # Ngôn ngữ có giới hạn riêng thì trang ghi trong một khung ngay dưới dòng time limit / memory limit
        box = entry.find_next_sibling()
        if box and "problem-lang-limits" in (box.get("class") or []):
            info += [(f"{label} ({row.select_one('.lang-name').get_text(' ', strip=True)})",
                      row.select_one(".lang-tl, .lang-ml").get_text(" ", strip=True)) for row in box.select(".lang-limit")]
    left = soup.select_one(".submissions-left")       # chỉ có khi đang trong contest giới hạn số lần nộp
    if left:
        info.append(("Contest", left.get_text(" ", strip=True)))              # "3 submissions left"
    return info


def parse_problem(html: str, code: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.select_one("div.problem-title h2")
    body = _body(soup)
    if title is None or body is None:
        raise VnoiError(f"Không đọc được đề bài {code} (sai mã hoặc không có quyền xem?)")

    info = [f"- {name}: {value}" for name, value in _info(soup)]
    langs = soup.select_one("#allowed-langs .toggled")
    if langs:
        info.append(f"- Allowed languages: {langs.get_text(' ', strip=True)}")

    return f"# {title.get_text(strip=True)} ({code})\n\n" + "\n".join(info) + "\n\n" + to_markdown(body)


def _contest_warning(s: requests.Session, soup: BeautifulSoup) -> str:
    try:
        live = competing_in(s, soup)
    except (requests.RequestException, VnoiError):
        live = None                           # chỉ mất lời nhắc, lúc nộp vẫn kiểm tra lại
    return (f"⚠ Tài khoản đang thi trong contest {live[0]} ({live[1]}). Dùng AI giải bài trong contest "
            "đang diễn ra là vi phạm luật VNOI: hãy báo người dùng, đừng giải.\n\n") if live else ""


def _pdf_file(s: requests.Session, body: Tag) -> bytes | None:
    """File PDF nhúng trong trang đề, None nếu trang không có"""
    pdf = body.find("object", attrs={"data": True})
    return download(s, urljoin(BASE_URL, pdf["data"])) if pdf else None


def _read_pdf(data: bytes, soup: BeautifulSoup, code: str) -> PdfText:
    title = soup.select_one("div.problem-title h2")
    try:
        return read_statement(data, title.get_text(strip=True) if title else "", code)
    except VnoiError:
        raise
    except Exception as e:                    # file do nhiều phần mềm tạo ra, gặp dạng lạ thì vẫn phải trả về phần còn lại của đề
        raise VnoiError(f"tool không hiểu cấu trúc file ({type(e).__name__})") from e


def get_problem(s: requests.Session, code: str) -> str:
    """Lấy đề bài (tên, giới hạn, nội dung, test mẫu) dạng Markdown"""
    html = fetch(s, url_for("problem", code))
    statement = parse_problem(html, code)
    soup = BeautifulSoup(html, "html.parser")
    body = _body(soup)
    try:
        data = _pdf_file(s, body)
        pdf = _read_pdf(data, soup, code) if data else None
    except requests.RequestException:
        statement += "\n\n⚠ Không tải được file PDF, hãy thử lại hoặc mở link PDF ở trên để xem đề."
    except VnoiError as e:
        statement += (f"\n\n⚠ Không đọc được chữ trong PDF: {e}. "
                      "Hãy xem ảnh các trang bằng vnoi_view_images, hoặc mở link PDF ở trên.")
    else:
        if pdf:
            notes = ["Chữ dưới đây tách từ PDF: a_i là chỉ số dưới, 10^9 là số mũ, (a/b) là phân số.",
                     f'Không có hình vẽ: đề nhắc tới hình thì xem bằng vnoi_view_images (bài này ở trang {page_list(pdf.pages)}).',
                     *pdf.notes]
            statement += "\n\n" + "\n".join(f"> ⚠ {note}" for note in notes) + f"\n\n{pdf.markdown}"
    pictures = len(_pictures(body))
    if pictures:
        statement += f"\n\n> ⚠ Đề có {pictures} hình{' ngoài file PDF' if data else ''}: xem bằng vnoi_view_images."
    return _contest_warning(s, soup) + statement


def _kind(heading: str) -> str | None:
    if re.search(r"output|kết quả|\.out\b", heading, re.I):
        return "output"
    return "input" if re.search(r"input|dữ liệu|\.inp?\b", heading, re.I) else None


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
    body = _body(soup)
    if body is None:
        raise VnoiError(f"Không đọc được đề bài {code} (sai mã hoặc không có quyền xem?)")
    samples, unsure = parse_samples(body)
    notes = ["Có khối ví dụ không ghép được chắc chắn nên đã bỏ qua, hãy đối chiếu với đề."] if unsure else []
    if not samples:
        try:
            data = _pdf_file(s, body)
            pdf = _read_pdf(data, soup, code) if data else None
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
    lines = [f"{_contest_warning(s, soup)}{len(samples)} ví dụ của bài {code}. "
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


def _pictures(body: Tag) -> list[str]:
    """Link các hình nằm ngay trong trang đề, theo thứ tự xuất hiện"""
    return list(dict.fromkeys(urljoin(BASE_URL, img["src"]) for img in body.select("img[src]")))


def _picture(s: requests.Session, url: str) -> tuple[str, bytes]:
    """(định dạng, nội dung) của một hình. Nhìn vào những byte đầu tiên, vì đuôi file có thể ghi sai."""
    data = download(s, url, "hình", MAX_TOTAL)
    for kind, start in (("png", b"\x89PNG"), ("jpeg", b"\xff\xd8\xff"), ("gif", b"GIF8")):
        if data.startswith(start):
            return kind, data
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", data
    raise VnoiError("định dạng hình này không gửi được")


def view_images(s: requests.Session, code: str, pages: str = "") -> tuple[str, list[tuple[str, str, bytes]]]:
    """Những gì phải nhìn mới hiểu trong đề: trang PDF, rồi tới các hình nằm ngoài PDF (đánh số tiếp theo trang cuối).
    Trả về (lời dẫn, [(tên, định dạng, ảnh)])."""
    code = code.strip()
    soup = BeautifulSoup(fetch(s, url_for("problem", code)), "html.parser")
    body = _body(soup)
    if body is None:
        raise VnoiError(f"Không đọc được đề bài {code} (sai mã hoặc không có quyền xem?)")
    pictures, data, total = _pictures(body), _pdf_file(s, body), 0
    if data:
        with open_pdf(data) as doc:
            total = len(doc)
    last = total + len(pictures)
    if not last:
        raise VnoiError(f"Đề bài {code} không có hình nào, hãy đọc bằng vnoi_get_problem")
    if pages.strip():
        wanted = sorted(parse_pages(pages, last), key=lambda n: n > total)       # trang PDF trước, vì được vẽ cùng một lượt
    else:
        try:
            wanted = _read_pdf(data, soup, code).pages if data else []
        except VnoiError:                     # bản scan: không biết bài nằm ở đâu nên đưa cả file
            wanted = list(range(1, total + 1))
        wanted = wanted + list(range(total + 1, last + 1))

    drawn = draw_pages(data, [n for n in wanted if n <= total]) if data else []
    images = [(f"Trang {n}", "png", png) for n, png in drawn]
    done, failed, size = [n for n, _ in drawn], [], sum(len(png) for _, png in drawn)
    for n in wanted[len(done):]:
        if n <= total or len(images) == MAX_VIEW_PAGES:
            break
        url = pictures[n - total - 1]
        try:
            kind, picture = _picture(s, url)
        except (VnoiError, requests.RequestException) as e:
            reason = e if isinstance(e, VnoiError) else "không kết nối được"
            failed.append(f"\n⚠ Không gửi được hình {n}: {reason}. Link: {url}")
        else:
            size += len(picture)
            if images and size > MAX_TOTAL:
                break
            images.append((f"Hình {n}", kind, picture))
        done.append(n)

    have = [f"{total} trang PDF"] * bool(total) + [f"{len(pictures)} hình" + (f" (số {page_list(list(range(total + 1, last + 1)))})"
                                                                             if total else "")] * bool(pictures)
    intro = f"{_contest_warning(s, soup)}Đề bài {code} có {' và '.join(have)}. "
    intro += f"Dưới đây: {', '.join(name.lower() for name, _, _ in images)}." if images else "Không có ảnh nào gửi được."
    left = wanted[len(done):]
    if left:
        intro += f' Chưa gửi hết, gọi tiếp với pages="{page_list(left)}".'
    return intro + "".join(failed), images


def get_editorial(s: requests.Session, code: str) -> str:
    """Lời giải (editorial) của một bài dạng Markdown"""
    soup = BeautifulSoup(fetch(s, url_for("problem", code, "editorial")), "html.parser")
    body = soup.select_one("div.content-description")
    if body is None:
        raise VnoiError(f"Không đọc được editorial của bài {code}")
    unsolved = body.select_one(".alert")      # VNOJ chỉ hiện khung nhắc này khi chưa AC
    warning = ""
    if unsolved:
        unsolved.decompose()
        warning = ("⚠ Bài này chưa được AC bằng tài khoản đang dùng. Theo luật VNOI, nộp lời giải của editorial khi chưa "
                   "tự giải được có thể bị cấm tài khoản: chỉ dùng để hiểu ý tưởng, KHÔNG nộp code chép từ đây.\n\n")
    return f"{warning}# Editorial: {code}\n\n{to_markdown(body)}"


def get_time_limits(s: requests.Session, code: str) -> dict[str, float]:
    """Time limit (giây): "" là giới hạn chung, các khóa khác là ngôn ngữ có giới hạn riêng"""
    limits = {}
    for name, value in _info(BeautifulSoup(fetch(s, url_for("problem", code)), "html.parser")):
        label, seconds = re.fullmatch(r"Time limit(?: \((.+)\))?", name), re.match(r"([\d.]+)s", value)
        if label and seconds:
            limits[label.group(1) or ""] = float(seconds.group(1))
    return limits


if __name__ == "__main__":
    print(get_problem(make_session(login=False), "post"))
