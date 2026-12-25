"""Tạo file PDF nhỏ cho test, để không phải đưa đề thật của người khác vào repo"""
W = 0.6                                       # bề rộng mọi ký tự của Courier, tính theo cỡ chữ
FONTS = {"C": "/Courier", "S": "/Symbol", "M": "/ABCDEF+CambriaMath", "X": "/Courier", "T": "/ABCDEF+CMSY10"}
# Bảng mã khai rằng mọi ký tự đều là dấu cách, giống file Word đời cũ
ALL_SPACES = b"begincmap\n1 begincodespacerange\n<00> <FF>\nendcodespacerange\n1 beginbfrange\n<21> <7E> [" \
             + b"<0020>" * 94 + b"]\nendbfrange\nendcmap"


def text(x, y, words, size=10, font="C"):
    words = words.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
    return f"BT /{font} {size} Tf {x} {y} Td ({words}) Tj ET"


def line(x0, y0, x1, y1):
    return f"{x0} {y0} m {x1} {y1} l S"


def paragraph(y, *lines, x=50, step=14):
    return [text(x, y - i * step, words) for i, words in enumerate(lines)]


def table(top, rows, xs=(50, 250, 450), step=12):
    """Bảng có kẻ khung. rows: mỗi hàng là các ô, mỗi ô là các dòng. Trả về (lệnh vẽ, mép dưới)."""
    ops, y = [line(xs[0], top, xs[-1], top)], top
    for row in rows:
        height = step * max(len(cell) for cell in row) + 6
        for x, cell in zip(xs, row):
            ops += [text(x + 4, y - step * (i + 1), words) for i, words in enumerate(cell) if words]
        ops += [line(x, y, x, y - height) for x in xs] + [line(xs[0], y - height, xs[-1], y - height)]
        y -= height
    return ops, y


def pdf(*pages):
    """Ghép thành file PDF. Mỗi trang là danh sách lệnh vẽ (có thể lồng nhau)."""
    def flat(ops):
        for op in ops:
            yield from [op] if isinstance(op, str) else flat(op)

    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(ALL_SPACES), ALL_SPACES))
    fonts = []
    for name, base in FONTS.items():
        extra = " /ToUnicode 3 0 R" if name == "X" else ""
        encoding = "" if name == "S" else " /Encoding /WinAnsiEncoding"
        objects.append(f"<< /Type /Font /Subtype /Type1 /BaseFont {base}{encoding}{extra} >>".encode())
        fonts.append(f"/{name} {len(objects)} 0 R")
    kids = []
    for page in pages:
        content = "\n".join(flat(page)).encode("latin-1")
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content))
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {len(objects)} 0 R "
                       f"/Resources << /Font << {' '.join(fonts)} >> >> >>".encode())
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode()
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i, body)
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, start)
