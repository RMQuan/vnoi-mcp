"""Vẽ trang PDF của đề thành ảnh, cho những gì pdf.py không đọc được: hình vẽ, bản scan, công thức mất chữ.

Client như Claude Desktop chỉ nhận kết quả tới khoảng 1MB, trong khi ảnh màu của một trang scan đã hơn thế. Vì vậy ảnh chỉ
giữ 16 mức mỗi màu, trang nào vẫn nặng thì chuyển sang xám."""
import re
import struct
import zlib

from vnoi_mcp.pdf.layout import open_pdf
from vnoi_mcp.session import VnoiError

MAX_VIEW_PAGES = 5                            # mỗi lần gọi, vì mỗi ảnh tốn cỡ vài nghìn token
MAX_TOTAL = 700_000                           # tổng dung lượng ảnh; gửi dạng base64 sẽ dài thêm 1/3
MAX_IMAGE = 300_000
# (cạnh dài tính bằng pixel, có phải ảnh xám không), thử lần lượt tới khi đủ nhẹ
QUALITIES = ((1568, False), (1568, True), (1100, True), (800, True))
_LEVELS = bytes(round(v / 17) * 17 for v in range(256))       # 16 mức, vẫn ghi mỗi mức bằng một byte
_HIGH = bytes(round(v / 17) << 4 for v in range(256))         # cũng 16 mức đó, nhưng hai pixel chung một byte
_LOW = bytes(round(v / 17) for v in range(256))


def _png(width: int, height: int, gray: bool, rows: list[bytes]) -> bytes:
    """Đóng gói thành file PNG. Tự viết vì chỉ cần vài dòng, khỏi phải kéo thêm thư viện ảnh."""
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    head = struct.pack(">IIBBBBB", width, height, 4 if gray else 8, 0 if gray else 2, 0, 0, 0)
    pixels = zlib.compress(b"".join(b"\0" + row for row in rows))                 # \0: hàng không dùng bộ lọc
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")


def _pack(row: bytes) -> bytes:
    """Hàng ảnh xám 1 byte/pixel → 4 bit/pixel. Ghép cả hàng bằng một phép OR trên số lớn, nhanh hơn lặp từng pixel."""
    row += b"\xff" * (len(row) % 2)
    return (int.from_bytes(row[::2].translate(_HIGH)) | int.from_bytes(row[1::2].translate(_LOW))).to_bytes(len(row) // 2)


def _draw(page, longest: int, gray: bool) -> bytes:
    bitmap = page.render(scale=longest / max(page.get_size()), grayscale=gray, rev_byteorder=True)
    try:
        width, height, stride, pixels = bitmap.width, bitmap.height, bitmap.stride, bytes(bitmap.buffer)
    finally:
        bitmap.close()
    size = width if gray else 3 * width
    rows = [pixels[i * stride:i * stride + size] for i in range(height)]        # bỏ phần đệm cuối mỗi hàng
    return _png(width, height, gray, [_pack(row) if gray else row.translate(_LEVELS) for row in rows])


def parse_pages(spec: str, total: int) -> list[int]:
    """ "2", "1-3", "1,3-4" → các số trang (hoặc số thứ tự của hình), đếm từ 1"""
    pages: list[int] = []
    for part in spec.split(","):
        m = re.fullmatch(r"\s*(\d{1,4})\s*(?:-\s*(\d{1,4})\s*)?", part, re.ASCII)
        first, last = (int(m[1]), int(m[2] or m[1])) if m else (0, 0)
        if not 1 <= first <= last <= total:
            raise VnoiError(f'Không hiểu pages={spec!r}. Chỉ có từ 1 tới {total}, ví dụ hợp lệ: "1" hoặc "1-{total}"')
        pages += [n for n in range(first, last + 1) if n not in pages]
    return pages


def draw_pages(data: bytes, wanted: list[int]) -> list[tuple[int, bytes]]:
    """Ảnh PNG của các trang, dừng khi đủ số trang hoặc đủ dung lượng cho một lần trả lời"""
    images: list[tuple[int, bytes]] = []
    total = 0
    with open_pdf(data) as doc:
        for number in wanted[:MAX_VIEW_PAGES]:
            page = doc[number - 1]
            try:
                for longest, gray in QUALITIES:
                    image = _draw(page, longest, gray)
                    if len(image) <= MAX_IMAGE:
                        break
            finally:
                page.close()
            total += len(image)
            if images and total > MAX_TOTAL:
                break
            images.append((number, image))
    return images
