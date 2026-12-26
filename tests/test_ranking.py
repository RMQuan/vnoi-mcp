"""Bảng xếp hạng. Cách tính điểm đã được đối chiếu với bảng chính thức của các contest thật; ở đây giữ lại từng luật một,
bằng những contest nhỏ tính tay được."""
import json

import pytest
import requests

from vnoi_mcp import server
from vnoi_mcp.contests import ranking
from vnoi_mcp.contests.ranking import get_ranking, rank, replay
from vnoi_mcp.session import VnoiError, save_session


PROBLEMS = [{"id": 1, "code": "c_a", "label": "A", "name": "Alpha", "points": 100.0},
            {"id": 2, "code": "c_b", "label": "B", "name": "Beta", "points": 100.0}]
ME = '<a href="/submissions/user/me/">'
INSIDE = f'{ME}<div id="contest-info"><a href="/contest/c">c</a></div>'


def person(number, name, **extra):
    return {"id": number, "is_disqualified": False, "virtual": 0, "user": {"username": name, "display_name": name}, **extra}


def row(number, name, score, cumtime=0, **extra):
    cells = {"1": {"points": score, "time": cumtime, "penalty": 0}}
    return person(number, name, score=score, cumtime=cumtime, tiebreaker=0, rank=number, format_data=cells, **extra)


def page(rows=None, own=None, rule="vnoj", config=None, **contest):
    data = {"contest": {"format": rule, "format_config": config, "points_precision": 3, "ended": True, **contest}, "problems": PROBLEMS}
    return json.dumps(data | ({"own": own} if own else {"participations": rows or []}))


def history(subs, *people):
    return {"duration": 18000, "participations": list(people), "subs": subs}


def score(rule, subs, config=None):
    """Điểm của một người sau các lượt nộp (bài, điểm, giây)"""
    data = json.loads(page(rule=rule, config=config))
    result, = replay(data, history([[7, *sub] for sub in subs], person(7, "an")), 18000)
    return result["score"], result["cumtime"], result["tiebreaker"]


@pytest.fixture
def site(fake, monkeypatch):
    """VNOI giả: trang xếp hạng, bản phát lại, và trang xếp hạng xem bằng phiên không đăng nhập"""
    def make(ranking_page, replay_data=None, user=ME, anonymous=(404, "")):
        save_session("a" * 32)
        s = fake({"/user": user, "/contest/c/ranking/": ranking_page, "/contest/c/replay/0/": json.dumps(replay_data)})
        s.anonymous = fake({"/contest/c/ranking/": anonymous})
        monkeypatch.setattr(ranking, "session_with", lambda cookie: s.anonymous if cookie == "" else pytest.fail("phải là phiên ẩn danh"))
        monkeypatch.setattr(ranking, "server_now", lambda _: 10_000)
        return s
    return make


SUBS = [(1, 40, 60), (1, 0, 90), (1, 100, 600.5), (1, 50, 700), (2, 30, 1000)]


@pytest.mark.parametrize("rule, config, expected", [
    ("vnoj", None, (130, 600 + 1000 + 2 * 300, 1000)),                 # tổng thời gian, mỗi lần sai trước đó +5 phút
    ("vnoj", {"penalty": 10, "LSO": True}, (130, 1000 + 2 * 600, 1000)),              # LSO: chỉ tính lần tăng điểm cuối
    ("icpc", None, (100, 10 + 2 * 20, 10)),                            # tính bằng phút, bài chưa trọn điểm không được gì
    ("atcoder", None, (130, 1000 + 2 * 300, 0)),
    ("ioi", None, (130, 0, 0)),                                        # không phân định bằng thời gian
    ("ioi", {"cumtime": True}, (130, 1600, 0)),
    ("ioi", {"last_score_altering": True}, (130, 0, 1000)),
    ("default", None, (130, 700 + 1000, 0)),                           # tính lần nộp cuối, kể cả lần không tăng điểm
    ("luat_moi_cua_vnoi", None, (130, 1700, 0)),
    ("ecoo", {"time_bonus": 100}, (50 + 2 + 30 + 2, 0, 0)),            # lần nộp cuối, cộng thưởng nộp sớm
])
def test_every_scoring_rule(rule, config, expected):
    assert score(rule, SUBS, config) == expected


def test_ecoo_rewards_a_first_try():
    assert score("ecoo", [(1, 100, 18000)]) == (110, 0, 0)


def test_new_ioi_adds_the_best_of_each_subtask():
    subs = [(1, 30, 60, {"1": 30, "2": 0}), (1, 70, 90, {"1": 0, "2": 70})]
    assert score("ioi16", subs)[0] == 100


def test_equal_people_share_a_rank_and_the_disqualified_come_last():
    rows = [row(1, "a", 50, 9), row(2, "b", 70, 5), row(3, "c", 70, 5), row(4, "d", 99, is_disqualified=True),
            row(5, "e", 10, is_disqualified=True), row(6, "f", 70, 6)]
    assert [(r["user"]["username"], r["rank"]) for r in rank(rows)] == [("b", 1), ("c", 1), ("f", 3), ("a", 4), ("d", 5), ("e", 5)]


def test_virtual_run_is_compared_at_the_same_minute(site):
    own = person(9, "me", real_start=10_000 - 3600, virtual=1, subs=[[1, 100, 1200], [2, 100, 3700]])
    data = history([[1, 1, 100, 600], [2, 1, 50, 900], [2, 1, 100, 3601], [3, 1, 100, 1200]],
                   person(1, "an"), person(2, "binh"), person(3, "chi"))
    s = site(page(own=own, replay_url="/contest/c/replay/0/"), data, user=INSIDE)
    text = get_ranking(s)                                              # không truyền mã: lấy contest đang ở trong
    assert "lúc 1:00:00 / 5:00:00 của lượt thi ảo: 3 người thi thật và bạn" in text
    assert "1. an | 100 điểm | 0:10:00 | A: 100 (0:10:00)" in text
    assert "2. me (BẠN) | 100 điểm | 0:20:00 | A: 100 (0:20:00)\n" in text             # lượt ở giây 3700 chưa tới
    assert "2. chi |" in text and "4. binh | 50 điểm" in text          # binh chỉ trọn điểm sau phút 60
    assert "A | c_a | Alpha | 100đ | 2 người trọn điểm, 1 người có điểm một phần" in text              # không tính bạn


def test_virtual_run_without_replay_says_so(site):
    s = site(page(own=person(9, "me", real_start=0, subs=[])))
    with pytest.raises(VnoiError, match="không đưa dữ liệu"):
        get_ranking(s, "c")
    s = site(page(own=person(9, "me", real_start=0, subs=[]), replay_url="https://evil.example/contest/"))
    with pytest.raises(VnoiError, match="không đưa dữ liệu"):
        get_ranking(s, "c")
    assert not any("evil" in url for url in s.gets)


def test_running_contest_shows_me_my_neighbours_and_friends(site):
    rows = [row(i, f"u{i}", 100 - i, 60 * i) for i in range(1, 30)]
    rows[14]["user"] = {"username": "me", "display_name": "me"}
    text = get_ranking(site(page(rows, ended=False)), "c", users=["U25", "nobody"], top=2)
    assert text.startswith("Bảng xếp hạng c (ĐANG DIỄN RA): 29 người\n")
    ranks = [line.split(".")[0] for line in text.split("\n\nTừng bài")[0].splitlines()[2:] if " | " in line]
    assert ranks == ["1", "2", "13", "14", "15", "16", "17", "25"] and text.count("\n...\n") == 2
    assert "15. me (BẠN) | 85 điểm" in text and "Không có trong bảng: nobody" in text


def test_ranks_ignore_virtual_rows(site):
    """Ai từng bật "Show virtual participation" trên web thì VNOI gửi lẫn cả các lượt thi ảo"""
    rows = [row(1, "ghost", 100, virtual=1), row(2, "me", 90), row(3, "an", 80)]
    text = get_ranking(site(page(rows)), "c")
    assert "1. me (BẠN)" in text and "2. an" in text and "ghost" not in text and "2 người" in text


def test_finished_virtual_run_is_placed_without_touching_my_settings(site):
    live = [row(1, "an", 100), row(2, "binh", 50), row(3, "chi", 10)]
    mine = [row(5, "me", 60, virtual=2), row(4, "me", 50, virtual=1), row(6, "other", 99, virtual=1)]
    s = site(page(live), anonymous=page(live + mine))
    text = get_ranking(s, "c")
    assert "Lượt thi ảo 1 của bạn (me): 50 điểm | A: 50 → ngang hạng 2" in text
    assert "Lượt thi ảo 2 của bạn (me): 60 điểm | A: 60 → ngang hạng 2" in text and "other" not in text
    assert not any("show_virtual" in (params or {}) for params in s.params)
    assert s.anonymous.params == [{"data": "", "show_virtual": "true"}]
    assert "Tài khoản me không có trong bảng" in get_ranking(site(page(live)), "c")                    # contest riêng tư


def test_onsite_teams_are_included(site):
    team = person(8, "team_084", ghost=True)
    team["user"]["display_name"] = "CCXX"
    s = site(page([], rule="icpc", replay_url="/contest/c/replay/0/"), history([[8, 1, 100, 643], [8, 2, 0, 700]], team))
    text = get_ranking(s, "c")
    assert "Gồm cả 1 người/đội thi tại chỗ" in text
    assert "1. team_084 (CCXX) | 100 điểm | 10 phút | A: 100 (0:10:43) | B: 0 (sai 1 lần)" in text


def test_missing_replay_only_costs_the_onsite_teams(site):
    s = site(page([row(1, "an", 55)], replay_url="/contest/c/replay/0/"))
    for failure in ((404, "<h1>Not found</h1>"), requests.ConnectionError("x")):
        s.routes["/contest/c/replay/0/"] = failure
        text = get_ranking(s, "c")
        assert "1. an | 55 điểm" in text and "Không tải được bản phát lại" in text


@pytest.mark.parametrize("subtasks, warned", [([], True), ([{"1": 60}], False)])
def test_onsite_scores_without_subtasks_are_flagged(site, subtasks, warned):
    s = site(page([], rule="ioi16", replay_url="/contest/c/replay/0/"),
             history([[8, 1, 60, 10, *subtasks]], person(8, "team", ghost=True)))
    assert ("có thể thấp hơn thật" in get_ranking(s, "c")) == warned


def test_official_ranking_is_kept_when_nobody_was_onsite(site):
    s = site(page([row(1, "an", 55)], replay_url="/contest/c/replay/0/"), history([[1, 1, 100, 60]], person(1, "an")))
    assert "1. an | 55 điểm" in get_ranking(s, "c")


def test_hidden_frozen_and_pretest_rankings_are_explained(site):
    hidden = row(1, "me", 70) | {"rank": "???"}
    text = get_ranking(site(page([hidden], ended=False)), "c")
    assert "đang bị ban tổ chức ẩn" in text and "???. me (BẠN) | 70 điểm" in text and "Từng bài" not in text
    assert "đang ẩn bảng" in get_ranking(site(page([], ended=False)), "c")
    frozen = row(1, "an", 0)
    frozen["format_data"]["1"]["pending"] = 2
    text = get_ranking(site(page([frozen], ended=False, is_frozen=True, run_pretests_only=True)), "c")
    assert "đóng băng" in text and "pretest" in text and "A: 0 (có lượt nộp chưa công bố)" in text


def test_what_cannot_be_read_is_reported(site, fake):
    with pytest.raises(VnoiError, match="không ở trong contest nào"):
        get_ranking(site(page([])))
    with pytest.raises(VnoiError, match="không cho xem"):
        get_ranking(site((404, "")), "c")
    with pytest.raises(VnoiError, match="No such contest"):
        get_ranking(site("<h1>No such contest</h1>"), "c")
    for strange in ("[]", "{}", '{"contest": {}, "problems": []}'):
        with pytest.raises(VnoiError, match="dạng lạ"):
            get_ranking(site(strange), "c")


def test_public_ranking_works_logged_out(site, monkeypatch):
    s = site(page([row(1, "an", 100)]), user="LOGIN")                  # cookie hết hạn
    assert "1. an" in get_ranking(s, "c")
    with pytest.raises(VnoiError, match="vnoi_login"):
        get_ranking(s)
    monkeypatch.setattr(ranking, "session_cookie", lambda: "")
    s = site(page([row(1, "an", 100)]))
    monkeypatch.setattr(server, "make_session", lambda login: s if not login else pytest.fail("không cần đăng nhập"))
    text = server.vnoi_get_ranking("c")
    assert "1. an" in text and "Tài khoản" not in text and "/user" not in s.gets
