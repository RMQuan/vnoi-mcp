import pytest

from vnoi_mcp import server
from vnoi_mcp.problems.search import search_problems
from vnoi_mcp.session import VnoiError


def test_search(html, fake):
    s = fake({"/problems/": html("search.html")})
    found, more, filters = search_problems(s, "lis")
    # Dạng bài là gợi ý lời giải nên không trả về khi người dùng không lọc theo dạng, dù trang có hiện
    assert found[0] == {"code": "vr_counting_double_lis", "name": "Dãy Tăng Kép", "category": "Chưa phân loại", "types": [],
                        "points": "0.01", "ac_rate": "29.5%", "solved": "29", "editorial": True}
    assert found[1]["editorial"] is False and not more and filters == []
    assert s.params == [{"search": "lis", "page": 1}]


FILTERS = """<select name="category"><option value="" selected>All</option><option disabled>---</option>
  <option value="4">ICPC</option><option value="25">Olympic 30/4</option><option value="12">Olympic chuyên KHTN</option></select>
  <select name="type" multiple><option value="15">Bao lồi</option><option value="80">Quy hoạch động bao lồi</option>
  <option value="24">Đường đi ngắn nhất - Dijkstra</option><option value="56">Đường đi ngắn nhất - Floyd</option></select>"""


def test_search_filters(html, fake):
    def params(**filters):
        s = fake({"/problems/": FILTERS + html("search.html")})
        rows, _, names = search_problems(s, **filters)
        return s.params[-1], names, rows
    sent, names, rows = params(topic="bao loi", category="icpc", min_points=0.1, max_points=1, has_editorial=True, sort="easiest")
    assert sent == {"search": "", "page": 1, "type": ["15"], "show_types": "1", "category": "4", "point_start": 0.1,
                    "point_end": 1, "has_public_editorial": "1", "order": "points"}
    assert names == ["dạng Bao lồi", "nguồn ICPC", "từ 0.1 điểm", "tới 1 điểm", "có lời giải"]
    assert rows[0]["types"] == ["Chưa phân loại"]
    # Gõ thiếu thì lấy mọi dạng khớp, và nói rõ đã lấy những dạng nào
    sent, names, _ = params(topic="ĐƯỜNG ĐI NGẮN NHẤT")
    assert sent["type"] == ["24", "56"] and names == ["dạng Đường đi ngắn nhất - Dijkstra hoặc Đường đi ngắn nhất - Floyd"]
    assert params(min_points=0)[0]["point_start"] == 0
    with pytest.raises(VnoiError, match="Không có dạng bài 'xyz'. Các lựa chọn: Bao lồi; "):
        params(topic="xyz")
    with pytest.raises(VnoiError, match="Không có dạng bài"):
        params(topic="???")                   # không còn chữ nào để so, đừng coi là khớp tất cả
    with pytest.raises(VnoiError, match="khớp nhiều mục, hãy chọn một: Olympic 30/4; Olympic chuyên KHTN"):
        params(category="olympic")
    with pytest.raises(VnoiError, match="Không đọc được ô lọc"):
        search_problems(fake({"/problems/": html("search.html")}), topic="bao lồi")


def test_search_unsolved_needs_a_live_login(html, fake):
    """VNOI bỏ qua bộ lọc này khi hết phiên đăng nhập, kết quả sẽ sai mà không ai biết"""
    menu = '<span id="user-links"><a href="/accounts/login/?next=/">Log in</a></span>'
    s = fake({"/problems/": html("search.html")})
    assert search_problems(s, unsolved=True)[2] == ["bạn chưa AC"] and s.params[-1]["hide_solved"] == "1"
    with pytest.raises(VnoiError, match="hết hạn"):
        search_problems(fake({"/problems/": menu + html("search.html")}), unsolved=True)
    assert "Chưa đăng nhập VNOI" in server.vnoi_search_problems(unsolved=True)


def test_search_output(html, fake, monkeypatch):
    pages = '<ul class="pagination"><li class="active-page"><a href="/problems/">1</a></li><li><a href="/problems/?page=2">»</a></li></ul>'
    s = fake({"/problems/": FILTERS + html("search.html") + pages})
    monkeypatch.setattr(server, "make_session", lambda login=True: s)
    out = server.vnoi_search_problems("lis", max_points=1)
    assert out.startswith("Lọc theo: từ khóa 'lis'; tới 1 điểm\nvr_counting_double_lis | Dãy Tăng Kép | Chưa phân loại | 0.01đ | "
                          "tỉ lệ AC 29.5% | 29 người AC | có lời giải\n")
    assert out.endswith("(Còn trang sau: page=2)")
    s.routes["/problems/"] = "<html></html>"
    assert server.vnoi_search_problems("zzz") == "Không tìm thấy bài nào (từ khóa 'zzz', trang 1)"
