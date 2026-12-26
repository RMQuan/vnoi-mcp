"""Trạng thái contest của tài khoản: chặn nộp khi đang thi chính thức, vào/rời contest.

Quy tắc chung: chỉ chặn khi tài khoản đang THI CHÍNH THỨC trong contest chưa kết thúc.
Không bị chặn: contest ảo, và chế độ Spectate mà VNOJ dành cho tác giả/tester
(bài nộp không tính vào thứ hạng). Muốn mở thêm contest nào thì khai trong VNOI_ALLOW_CONTEST."""
import re

import requests
from bs4 import BeautifulSoup, Tag

from vnoi_mcp.session import (LOGIN_ERROR, VnoiError, fetch, logged_out, page_message, post_action,
                          setting, url_for)

OVER = "Contest is over"
VIRTUAL = "Participating virtually"
SPECTATE = "Spectating"
NOT_COMPETING = (OVER, VIRTUAL, SPECTATE)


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


def is_allowed(key: str) -> bool:
    """Chủ tài khoản đã cho phép dùng tool trong contest này chưa"""
    allowed = [k.strip() for k in setting("VNOI_ALLOW_CONTEST").split(",")]
    return key in allowed or "*" in allowed


def how_to_allow(key: str) -> str:
    return (f"Nếu đây là contest luyện tập hoặc bạn đang test đề bằng tài khoản thường, CHỦ TÀI KHOẢN có thể "
            f"tự thêm VNOI_ALLOW_CONTEST={key} vào .env (tác giả/tester vào bằng Spectate thì không cần).")


def competing_in(s: requests.Session, soup: BeautifulSoup) -> tuple[str, str] | None:
    """(mã contest, trạng thái) nếu đang thi chính thức và chưa được cho phép, ngược lại None.
    soup: một trang VNOI bất kỳ đã tải bằng tài khoản này."""
    key = current_contest(soup)
    if key is None or is_allowed(key):
        return None
    status = contest_status(_page(s, key))
    # Trạng thái lạ cũng coi như đang thi: thà chặn nhầm còn hơn làm người dùng phạm luật
    return None if status.startswith(NOT_COMPETING) else (key, status)


def check_contest(s: requests.Session, soup: BeautifulSoup) -> None:
    """Chặn nộp khi tài khoản đang thi chính thức"""
    live = competing_in(s, soup)
    if live:
        raise VnoiError(f"ĐÃ CHẶN, chưa nộp: tài khoản đang thi trong contest {live[0]} ({live[1]}). "
                        f"Dùng AI trong contest đang diễn ra là vi phạm luật VNOI. {how_to_allow(live[0])}")


def join_contest(s: requests.Session, contest_id: str) -> str:
    """Vào contest: đã kết thúc thì vào ảo; đang diễn ra thì Spectate nếu là tác giả/tester,
    còn vào thi chính thức thì phải được cho phép trước"""
    key = contest_id.strip()
    url = url_for("contest", key)
    soup = _page(s, key)
    if logged_out(soup):
        raise VnoiError(LOGIN_ERROR)
    status, inside = contest_status(soup), current_contest(soup)
    if inside == key:
        return f"Đang ở trong contest {key} rồi: {status}"
    if inside:                                # vào contest mới sẽ đẩy tài khoản ra khỏi contest cũ
        raise VnoiError(f"Tài khoản đang ở trong contest {inside}, hãy rời contest đó trước")
    form = _button(soup, "join")
    label = form.find("input", type="submit") if form else None
    spectate = label is not None and label.get("value", "").strip().startswith("Spectate")
    if not status.startswith(OVER) and not spectate and not is_allowed(key):
        raise VnoiError(f"Contest {key} chưa kết thúc ({status}), vào bây giờ là thi chính thức nên tool từ chối. "
                        f"{how_to_allow(key)}")
    if form is None:
        raise VnoiError(f"VNOI không cho tài khoản này vào contest {key} lúc này ({status})")

    r = post_action(s, f"{url}/join", form, url)
    soup = _page(s, key)                      # tin trạng thái thật, không tin mã HTTP
    if current_contest(soup) == key:
        return f"Đã vào contest {key}: {contest_status(soup)}"
    if r is None:
        raise VnoiError(f"Mất kết nối khi vào contest {key} và chưa thấy đã vào. Hãy kiểm tra trên VNOI rồi hãy thử lại.")
    if BeautifulSoup(r.text, "html.parser").select_one('#contest-terms, input[name="access_code"]'):
        raise VnoiError(f"Contest {key} cần mã truy cập hoặc đồng ý điều khoản. Hãy tự vào bằng trình duyệt: {url}")
    raise VnoiError(f"Chưa vào được contest {key} (HTTP {r.status_code}: {page_message(r.text)})")


def leave_contest(s: requests.Session) -> str:
    """Rời contest đang ở trong. Không tự rời contest đang thi chính thức,
    vì rời ra rồi nộp là cách lách check_contest."""
    page = BeautifulSoup(fetch(s, url_for("user")), "html.parser")
    key = current_contest(page)
    if key is None:
        return "Tài khoản không ở trong contest nào"
    url = url_for("contest", key)
    live = competing_in(s, page)
    if live:
        raise VnoiError(f"Bạn đang thi chính thức trong contest {key} ({live[1]}) nên tool không tự rời. "
                        f"Hãy tự rời bằng trình duyệt: {url}. {how_to_allow(key)}")
    form = _button(_page(s, key), "leave")
    if form is None:
        raise VnoiError(f"Không thấy nút rời contest {key}")
    post_action(s, f"{url}/leave", form, url)
    after = _page(s, key)
    if logged_out(after):                     # trang công khai không hiện contest đang ở trong, đừng tưởng là đã rời
        raise VnoiError(f"KHÔNG RÕ đã rời contest {key} chưa, vì phiên đăng nhập vừa hết hạn. {LOGIN_ERROR}")
    if current_contest(after) == key:
        raise VnoiError(f"Chưa rời được contest {key}, hãy thử trên trình duyệt: {url}")
    return f"Đã rời contest {key}"
