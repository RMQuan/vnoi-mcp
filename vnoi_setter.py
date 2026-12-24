"""Thao tác dành cho người quản lý đề: chấm lại, tải bộ test"""
import os
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from vnoi_result import parse_submission
from vnoi_session import (LOGIN_ERROR, VnoiError, check_id, fetch, is_login_url, page_message,
                          post_action, url_for)

MAX_PACKAGE_BYTES = 1_000_000_000


def rejudge(s: requests.Session, submission_id: str) -> str:
    """Chấm lại một submission"""
    sid = check_id(submission_id)
    url = url_for("submission", sid)
    html = fetch(s, url)
    before = parse_submission(html)
    if before["grading"]:
        raise VnoiError(f"Submission {sid} đang được chấm, chưa cần chấm lại")
    form = BeautifulSoup(html, "html.parser").find("form", action="/widgets/rejudge")
    if form is None:
        raise VnoiError(f"Tài khoản này không có quyền chấm lại submission {sid} (hoặc bài nộp đã bị khóa)")
    r = post_action(s, url_for("widgets", "rejudge"), form, url, {"id": sid, "path": f"/submission/{sid}"})
    if r is None:
        raise VnoiError(f"Mất kết nối, KHÔNG RÕ submission {sid} đã được chấm lại chưa. Hãy xem bằng vnoi_get_result trước.")
    if r.status_code >= 400:
        raise VnoiError(f"VNOI không cho chấm lại submission {sid} (HTTP {r.status_code}: {page_message(r.text)})")
    old = " | ".join(x for x in (before["verdict"], before["score"]) if x) or "không rõ"
    return f"Đã yêu cầu chấm lại submission {sid} (kết quả cũ: {old}). Xem kết quả mới bằng vnoi_get_result."


def _publish(partial: Path, target: Path) -> None:
    """Đổi tên file tải xong, báo FileExistsError thay vì ghi đè. os.rename trên macOS/Linux thì ghi đè luôn."""
    if sys.platform == "win32":
        partial.rename(target)
        return
    try:
        os.link(partial, target)
    except FileExistsError:
        raise
    except OSError:                           # ổ exFAT, ổ mạng không có hard link
        with target.open("xb") as out, partial.open("rb") as source:
            shutil.copyfileobj(source, out)


def download_package(s: requests.Session, problem_code: str, save_dir: str) -> str:
    """Tải <mã bài>_package.zip về save_dir, không giải nén và không ghi đè"""
    code = problem_code.strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", code):          # mã bài được dùng làm tên file
        raise VnoiError(f"Mã bài không hợp lệ: {problem_code!r}")
    folder = Path(save_dir).expanduser()
    if not folder.is_absolute() or not folder.is_dir():
        raise VnoiError(f"save_dir phải là đường dẫn tuyệt đối tới một thư mục đã có, nhận được {save_dir!r}")
    target = folder / f"{code}_package.zip"
    if target.exists():
        raise VnoiError(f"Đã có file {target}, tool không ghi đè. Hãy đổi thư mục hoặc tự xóa file cũ.")

    # VNOI nén cả bộ test rồi mới trả về, nên chờ lâu hơn bình thường
    with s.get(url_for("problem", code, "download", "package"), stream=True, timeout=(10, 180)) as r:
        if is_login_url(r.url):
            raise VnoiError(LOGIN_ERROR)
        if r.status_code == 404:
            raise VnoiError(f"Không có bài {code}, hoặc tài khoản này không phải tác giả/curator của bài")
        if r.status_code != 200 or "zip" not in r.headers.get("Content-Type", ""):
            raise VnoiError(f"VNOI không trả về file zip (HTTP {r.status_code})")
        fd, name = tempfile.mkstemp(dir=folder, prefix=f".{target.name}-")
        partial, size = Path(name), 0
        try:
            with os.fdopen(fd, "wb") as f:
                for chunk in r.iter_content(1 << 16):
                    size += len(chunk)
                    if size > MAX_PACKAGE_BYTES:
                        raise VnoiError("Bộ test lớn hơn 1 GB, hãy tải bằng trình duyệt")
                    f.write(chunk)
            if not zipfile.is_zipfile(partial):
                raise VnoiError("File tải về bị hỏng, hãy thử lại")
            with zipfile.ZipFile(partial) as z:
                names = z.namelist()
            _publish(partial, target)
        except FileExistsError:
            raise VnoiError(f"File {target} vừa xuất hiện trong lúc tải, tool không ghi đè. Hãy đổi thư mục.") from None
        finally:
            partial.unlink(missing_ok=True)
    problems = [n for n in names if n.endswith("_error.txt")]    # VNOJ ghi lỗi vào các file này
    return (f"Đã lưu {target} ({size / 1024:.0f} KB), gồm: {', '.join(names) or 'không có gì'}"
            + (f"\n⚠ VNOI báo lỗi khi đóng gói, xem: {', '.join(problems)}" if problems else ""))
