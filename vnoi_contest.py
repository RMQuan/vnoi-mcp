"""Trạng thái contest của tài khoản: chặn nộp khi thi thật, vào/rời contest ảo"""
import re

import requests
from bs4 import BeautifulSoup, Tag

from vnoi_session import (LOGIN_ERROR, VnoiError, fetch, logged_out, page_message, post_action,
                          setting, url_for)

OVER = "Contest is over"
VIRTUAL = "Participating virtually"


def _page(s: requests.Session, key: str) -> BeautifulSoup:
    return BeautifulSoup(fetch(s, url_for("contest", key)), "html.parser")


def current_contest(soup: BeautifulSoup) -> str | None:
    """Mã contest mà tài khoản đang ở trong (khung nổi hiện trên mọi trang VNOI)"""
    link = soup.select_one('#contest-info a[href^="/contest/"]')
    return link["href"].split("/")[2] if link else None


def contest_status(soup: BeautifulSoup) -> str:
    """Dòng trạng thái trên trang contest, ví dụ "Contest is over." """
    banner = soup.select_one("#banner a.date")
    if banner is None:
        return "không đọc được trạng thái"
    return re.sub(r"\s+([.,])", r"\1", re.sub(r"\s+", " ", banner.get_text(" ", strip=True)))


def _button(soup: BeautifulSoup, action: str) -> Tag | None:
    """Form của nút vào / rời contest"""
    return soup.find("form", method="post", action=re.compile(rf"^/contest/[^/]+/{action}$"))


def check_contest(s: requests.Session, soup: BeautifulSoup) -> None:
    """Chặn nộp khi tài khoản đang ở trong một contest chưa kết thúc"""
    key = current_contest(soup)
    if key is None:
        return
    allowed = [k.strip() for k in setting("VNOI_ALLOW_CONTEST").split(",")]
    if key in allowed or "*" in allowed:
        return
    status = contest_status(_page(s, key))
    # Chỉ cho qua khi chắc chắn là contest đã xong hoặc đang làm ảo; còn lại đều chặn
    if status.startswith((OVER, VIRTUAL)):
        return
    raise VnoiError(
        f"ĐÃ CHẶN, chưa nộp: tài khoản đang ở trong contest {key} ({status}). "
        "Dùng AI trong contest đang diễn ra là vi phạm luật VNOI. Nếu đây là contest luyện tập hoặc "
        f"bạn đang test đề, CHỦ TÀI KHOẢN có thể tự thêm VNOI_ALLOW_CONTEST={key} vào .env.")


def join_virtual(s: requests.Session, contest_id: str) -> str:
    """Vào contest đã kết thúc ở chế độ ảo"""
    key = contest_id.strip()
    url = url_for("contest", key)
    soup = _page(s, key)
    if logged_out(soup):
        raise VnoiError(LOGIN_ERROR)
    status, inside = contest_status(soup), current_contest(soup)
    if inside == key and status.startswith(VIRTUAL):
        return f"Đang ở trong contest ảo {key} rồi: {status}"
    if inside:                                # vào contest mới sẽ đẩy tài khoản ra khỏi contest cũ
        raise VnoiError(f"Tài khoản đang ở trong contest {inside}, hãy rời contest đó trước")
    if not status.startswith(OVER):
        raise VnoiError(f"Chỉ vào ảo được contest đã kết thúc. Contest {key}: {status}")
    form = _button(soup, "join")
    if form is None:
        raise VnoiError(f"Contest {key} không cho tham gia ảo")

    r = post_action(s, f"{url}/join", form, url)
    status = contest_status(_page(s, key))    # tin trạng thái thật, không tin mã HTTP
    if status.startswith(VIRTUAL):
        return f"Đã vào contest ảo {key}: {status}"
    if r is None:
        raise VnoiError(f"Mất kết nối khi vào contest {key} và chưa thấy đã vào. Hãy kiểm tra trên VNOI rồi hãy thử lại.")
    reply = BeautifulSoup(r.text, "html.parser")
    if reply.select_one('#contest-terms, input[name="access_code"]'):
        raise VnoiError(f"Contest {key} cần mã truy cập hoặc đồng ý điều khoản. Hãy tự vào bằng trình duyệt: {url}")
    raise VnoiError(f"Chưa vào được contest {key} (HTTP {r.status_code}: {page_message(r.text)})")


def leave_virtual(s: requests.Session) -> str:
    """Rời contest ảo. Không cho rời contest thật, vì đó là cách lách check_contest."""
    key = current_contest(BeautifulSoup(fetch(s, url_for("user")), "html.parser"))
    if key is None:
        return "Tài khoản không ở trong contest nào"
    url = url_for("contest", key)
    soup = _page(s, key)
    status = contest_status(soup)
    if not status.startswith((OVER, VIRTUAL)):
        raise VnoiError(f"Contest {key} đang diễn ra ({status}). Tool chỉ rời contest ảo, hãy tự rời bằng trình duyệt: {url}")
    form = _button(soup, "leave")
    if form is None:
        raise VnoiError(f"Không thấy nút rời contest {key}")
    post_action(s, f"{url}/leave", form, url)
    if current_contest(_page(s, key)) == key:
        raise VnoiError(f"Chưa rời được contest {key}, hãy thử trên trình duyệt: {url}")
    return f"Đã rời contest ảo {key}"
