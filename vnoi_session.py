import os
import requests
from bs4 import BeautifulSoup
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env")
BASE_URL = "https://oj.vnoi.info"
DOMAIN = "oj.vnoi.info"
DEFAULT_HUMAN = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"

def make_session() -> requests.Session:
    """Tạo session đã đăng nhập VNOI (cookie lấy từ .env)"""
    s = requests.Session() # tạo một session để giữ cookie và thông tin đăng nhập
    session_id = os.environ.get("VNOI_SESSION")
    if not session_id:
        raise RuntimeError("Chưa có VNOI_SESSION trong .env (copy cookie sessionid từ trình duyệt)")
    s.cookies.set("sessionid", session_id, domain=DOMAIN) # set cookie sessionid từ biến môi trường VNOI_SESSION
    s.headers["User-Agent"] = DEFAULT_HUMAN
    s.headers["Accept-Language"] = "en"
    return s

def get_csrf(s: requests.Session, url: str) -> str:
    """GET trang có form, trả về csrfmiddlewaretoken"""
    r = s.get(url)
    r.raise_for_status()                      # lỗi 403/404... thì dừng luôn
    soup = BeautifulSoup(r.text, "html.parser")
    tag = soup.find("input", {"name": "csrfmiddlewaretoken"})
    if tag is None:
        raise RuntimeError("Không thấy CSRF token (chưa đăng nhập hoặc sai URL?)")
    return tag["value"] 

if __name__ == "__main__":
    s = make_session()
    url_test = f"{BASE_URL}/problem/POST"
    token = get_csrf(s, url_test)
    print("✅ Token:", token[:10] + "...")
    print("Cookie csrftoken:", "có" if "csrftoken" in s.cookies else "không")
