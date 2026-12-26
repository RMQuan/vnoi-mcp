import asyncio
import sys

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


def test_command_line(monkeypatch, capsys):
    save_session("x")
    monkeypatch.setattr(sys, "argv", ["vnoi-mcp", "logout"])
    server.main()
    assert "Đã xóa" in capsys.readouterr().out
    ran = []
    monkeypatch.setattr(server.mcp, "run", lambda: ran.append(True))
    monkeypatch.setattr(sys, "argv", ["vnoi-mcp"])
    server.main()
    assert ran and capsys.readouterr().out == ""      # stdout là kênh MCP, không được in gì thêm
