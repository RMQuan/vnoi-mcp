"""Lối vào cho bản clone từ Git: cấu hình cũ của mọi người đều gọi `uv run server.py`. Mã nguồn nằm trong vnoi_mcp/."""
from vnoi_mcp.server import main, mcp

__all__ = ["main", "mcp"]                     # `mcp dev server.py` tìm biến mcp trong file này

if __name__ == "__main__":
    main()
