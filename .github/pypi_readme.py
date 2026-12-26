"""Đổi link tương đối trong README.md thành link đầy đủ trước khi đóng gói: trang PyPI không biết docs/tools.md nằm ở đâu.
Cách dùng: python3 .github/pypi_readme.py v0.2.0"""
import re
import sys
from pathlib import Path

REPO = "RMQuan/vnoi-mcp"


def absolute(text: str, tag: str) -> str:
    def link(m: re.Match) -> str:
        image = m[1].startswith("src")
        base = f"https://raw.githubusercontent.com/{REPO}/{tag}/" if image else f"https://github.com/{REPO}/blob/{tag}/"
        return f"{m[1]}{base}{m[2]}"
    return re.sub(r'(\]\(|(?:src|srcset|href)=")(?!https?:|mailto:|#)([^)"\s]+)', link, text)


if __name__ == "__main__":
    readme = Path(__file__).parent.parent / "README.md"
    readme.write_text(absolute(readme.read_text(encoding="utf-8"), sys.argv[1]), encoding="utf-8")
