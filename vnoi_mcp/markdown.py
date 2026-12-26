"""Đổi HTML của VNOI sang Markdown"""
import re
from urllib.parse import urljoin

from bs4 import Tag
from markdownify import MarkdownConverter

from vnoi_mcp.session import BASE_URL


def short_link(url: str) -> str:
    """Link đầy đủ. Hình nhúng thẳng trong trang (data:...) có thể dài hàng trăm nghìn ký tự nên chỉ giữ phần đầu."""
    url = urljoin(BASE_URL, url.strip())
    return f"{url.split(',')[0][:50]},..." if url.lower().startswith("data:") else url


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
            el[attr] = short_link(el[attr])   # link tương đối → tuyệt đối
    pdf = div.find("object", attrs={"data": True})
    note = ""
    if pdf:
        note = f"**Đề ở dạng PDF:** {short_link(pdf['data'])}\n\n"
        pdf.decompose()
    for frame in div.find_all("iframe", src=True):            # ví dụ đề để trên Google Drive
        note += f"**Nội dung nhúng từ trang khác, tool không đọc được, hãy mở link:** {short_link(frame['src'])}\n\n"
        frame.decompose()
    # Tắt escape: công thức VNOJ dạng ~a_i \le 5~ mà bị thêm "\" thì sẽ sai
    text = _StatementConverter(
        heading_style="ATX", bullets="-",
        escape_underscores=False, escape_asterisks=False, escape_misc=False,
        keep_inline_images_in=["td", "th", "p", "center", "a", "span", "li"],
    ).convert_soup(div)
    return note + re.sub(r"\n{3,}", "\n\n", text).strip()
