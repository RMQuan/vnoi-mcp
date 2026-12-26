import asyncio
import os
import sys
import tempfile
import time

from vnoi_mcp import server
from vnoi_mcp.session import save_session


def test_server_exposes_tools_and_prompts():
    tools = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert tools == {"vnoi_login", "vnoi_check_login", "vnoi_search_problems", "vnoi_list_problems", "vnoi_get_problem", "vnoi_submit",
                     "vnoi_get_result", "vnoi_my_submissions", "vnoi_compare_submissions", "vnoi_get_source",
                     "vnoi_abort_submission", "vnoi_join_contest", "vnoi_leave_contest", "vnoi_problem_submissions",
                     "vnoi_get_editorial", "vnoi_get_samples", "vnoi_view_images", "vnoi_list_contests", "vnoi_preview_solutions", "vnoi_verify_solutions",
                     "vnoi_get_ranking"}
    assert {p.name for p in asyncio.run(server.mcp.list_prompts())} == {"giai_bai", "kiem_tra_de"}


def test_command_line(monkeypatch, capsys, tmp_path):
    save_session("x")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    old, in_use, other = (tmp_path / name for name in ("vnoi-login-old", "vnoi-login-new", "other-tool"))
    for folder in (old, in_use, other):
        folder.mkdir()
        (folder / "Cookies").write_text("x")
    for folder in (old, other):
        os.utime(folder, (time.time() - 7200,) * 2)
    monkeypatch.setattr(sys, "argv", ["vnoi-mcp", "logout"])
    server.main()
    assert "Đã xóa" in capsys.readouterr().out
    ran = []
    monkeypatch.setattr(server.mcp, "run", lambda: ran.append(True))
    monkeypatch.setattr(sys, "argv", ["vnoi-mcp"])
    server.main()
    assert not old.exists() and in_use.exists() and other.exists()       # chỉ dọn hồ sơ đăng nhập bị sót từ lần trước
    assert ran and capsys.readouterr().out == ""      # stdout là kênh MCP, không được in gì thêm
