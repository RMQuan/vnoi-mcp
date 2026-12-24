import os
import re
from pathlib import Path
from urllib.parse import quote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Tag
from dotenv import dotenv_values

ENV_FILE = Path(__file__).parent / ".env"
BASE_URL = "https://oj.vnoi.info"
DOMAIN = "oj.vnoi.info"
LOGIN_PATH = "/accounts/login"
LOGIN_ERROR = "Chưa đăng nhập hoặc cookie hết hạn, hãy cập nhật VNOI_SESSION trong .env"
TIMEOUT = (10, 30)                            # (kết nối, chờ dữ liệu), tính bằng giây
DEFAULT_HUMAN = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"


class VnoiError(RuntimeError):
    """Lỗi đã có thông báo rõ ràng, đưa thẳng cho model đọc được"""
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status                  # mã HTTP nếu lỗi đến từ VNOI


class _Session(requests.Session):
    """requests mặc định chờ vô hạn, nên gắn sẵn timeout cho mọi request"""
    def request(self, method, url, **kwargs):
        kwargs.setdefault("timeout", TIMEOUT)
        return super().request(method, url, **kwargs)


def setting(name: str) -> str:
    """Đọc cấu hình từ biến môi trường, không có thì đọc .env.
    Đọc lại file mỗi lần gọi để đổi cookie xong không cần khởi động lại server."""
    return (os.environ.get(name) or dotenv_values(ENV_FILE).get(name) or "").strip()


def make_session(login: bool = True) -> requests.Session:
    """Tạo session VNOI (cookie lấy từ .env).
    login=False: trang công khai, không có cookie vẫn đọc được."""
    s = _Session()                            # giữ cookie và header cho mọi request
    session_id = setting("VNOI_SESSION")
    if session_id:
        s.cookies.set("sessionid", session_id, domain=DOMAIN)
    elif login:
        raise VnoiError("Chưa có VNOI_SESSION trong .env (copy cookie sessionid từ trình duyệt)")
    s.headers["User-Agent"] = DEFAULT_HUMAN
    s.headers["Accept-Language"] = "en"       # các hàm đọc HTML dựa vào chữ tiếng Anh
    return s


def url_for(*parts: str) -> str:
    """Ghép URL, mã hóa từng phần để mã bài lạ như "../user" không trỏ sang trang khác"""
    parts = [str(p).strip() for p in parts]
    if not all(parts) or any(p in (".", "..") for p in parts):
        raise VnoiError("Mã bài / contest / submission không hợp lệ")
    return "/".join([BASE_URL, *(quote(p, safe="") for p in parts)])


def check_id(submission_id: str) -> str:
    submission_id = str(submission_id).strip()
    if not (submission_id.isascii() and submission_id.isdigit()):
        raise VnoiError(f"Submission ID phải là số, nhận được {submission_id!r}")
    return submission_id


def is_login_url(url: str) -> bool:
    return urlparse(urljoin(BASE_URL, url)).path.startswith(LOGIN_PATH)


def logged_out(soup: BeautifulSoup) -> bool:
    """Trang công khai vẫn mở được khi cookie hết hạn, nên phải nhìn nút Log in trên thanh menu"""
    return soup.select_one(f'#user-links a[href^="{LOGIN_PATH}"]') is not None


def page_message(html: str) -> str:
    """Lấy câu thông báo từ một trang lỗi của VNOI, thay vì trả cả đống HTML"""
    soup = BeautifulSoup(html, "html.parser")
    tag = soup.select_one("main pre") or soup.find("h1") or soup.find("title")
    return tag.get_text(" ", strip=True)[:300] if tag else "không có thông báo"


def fetch(s: requests.Session, url: str, **kwargs) -> str:
    """GET một trang, trả về HTML. Báo lỗi rõ nếu bị đẩy về trang login hoặc HTTP lỗi."""
    r = s.get(url, **kwargs)
    r.encoding = "utf-8"                      # trang mã nguồn thô không ghi bảng mã, requests sẽ đoán sai
    if is_login_url(r.url):                   # trang login trả về 200 nên phải kiểm tra riêng
        raise VnoiError(LOGIN_ERROR)
    if r.status_code >= 400:
        msg = f"VNOI trả về HTTP {r.status_code}: {page_message(r.text)}"
        if logged_out(BeautifulSoup(r.text, "html.parser")):
            msg += " (đang CHƯA đăng nhập: nếu đây là bài/contest riêng tư, hãy cập nhật VNOI_SESSION)"
        raise VnoiError(msg, r.status_code)
    return r.text


def csrf_token(el: Tag | None) -> str:
    tag = el.find("input", {"name": "csrfmiddlewaretoken"}) if el else None
    if tag is None:
        raise VnoiError("Không thấy CSRF token trong trang (VNOI có thể đã đổi giao diện)")
    return tag["value"]


def post_action(s: requests.Session, url: str, form: Tag, referer: str,
                data: dict | None = None) -> requests.Response | None:
    """Bấm một nút trên VNOI (vào contest, hủy bài...). Không tự gửi lại khi lỗi.
    Trả về None nếu mất phản hồi: nơi gọi phải đọc lại trang để biết thao tác đã xong chưa."""
    try:
        r = s.post(url, data={"csrfmiddlewaretoken": csrf_token(form), **(data or {})},
                   headers={"Referer": referer, "Origin": BASE_URL}, allow_redirects=False)
    except requests.RequestException:
        return None
    if is_login_url(r.headers.get("Location", "")):
        raise VnoiError(LOGIN_ERROR)
    return r


def current_user(s: requests.Session) -> str:
    """Username của tài khoản đang dùng"""
    m = re.search(r'href="/submissions/user/([^/"]+)/"', fetch(s, url_for("user")))
    if m is None:
        raise VnoiError("Đã đăng nhập nhưng không đọc được username từ trang cá nhân")
    return m.group(1)


if __name__ == "__main__":
    print("✅ Đã đăng nhập:", current_user(make_session()))
