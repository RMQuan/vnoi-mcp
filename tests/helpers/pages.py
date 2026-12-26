"""Dựng HTML trang submission theo template mã nguồn mở của VNOJ (VNOI-Admin/OJ,
templates/submission/status-testcases.html), vì trang thật cần đăng nhập mới xem được."""

PENDING = '<div id="abort-button"><form><input name="csrfmiddlewaretoken" value="tok"></form></div>'
SPINNER = '<span class="fa fa-spinner fa-pulse"></span>'


INFO = ('<span class="submission-info"><span class="submission-date">\n Dec. 24, 2026, 5:34 p.m.\n <br><span>C++17</span>'
        '</span></span>')


def page(inner: str, after: str = "", problem: str = "abc") -> str:
    return (f'<html><body><main><h2>Submission of <a href="/problem/{problem}">Bài</a> by <a href="/user/me">me</a></h2>{INFO}'
            f'<div id="test-cases">{inner}</div>{after}</main></body></html>')


def case(n, status="AC", seconds="0.00912", memory="680.00\xa0KB", points="", details="", feedback=""):
    css = "_AC" if status == "PAC" else status
    note = f"&nbsp;({feedback})" if feedback else ""
    if status == "SC":
        t = m = ""
    else:
        t = "[&gt;<span>1.000s,</span>" if status == "TLE" else f'[<span title="{seconds}s">{float(seconds):.3f}s,</span>'
        m = f"{memory}]"
    row = (f'<tr id="{n}" class="case-row toggle closed"><td><b>Case #{n}:</b></td>'
           f'<td><span title="x" class="case-{css}">x</span>{note}</td><td>{t}</td><td>{m}</td>'
           + (f"<td>({points})</td>" if points else "") + "</tr>")
    if details:
        row += f'<tr class="case-feedback toggled"><td colspan="5"><div class="case-info">{details}</div></td></tr>'
    return row


def batch(n, points, *cases, status="", spinner=False):
    state = SPINNER if spinner else f"({points} points)"
    return (f'<b>Batch #{n}</b> {state} {status}<br><div class="batch-cases">'
            f'<table class="submissions-status-table">{"".join(cases)}</table></div><br>')


def graded(*parts, score="50/100", problem="abc", awarded="0.5/1.0", pretest=False):
    """awarded: điểm VNOI tính cho cả bài, khác với score là tổng điểm của các test"""
    return page(f"<h3>{'Pretest ' if pretest else ''}Execution Results</h3><br>" + "".join(parts)
                + f"<br><b>Resources:</b> <span>0.009s,</span> 1 MB<br><b>Final {'pretest ' if pretest else ''}score:</b> "
                  f"{score}\n ({awarded} points)<br>", problem=problem)


# Chép từ trang thật của một bài bị hủy trước khi chạy test: không có chữ nào nói là đã hủy
NOT_RUN = page('<h3>Execution Results</h3><br><div><div class="alert alert-warning comment-lock">Your submission is successfully '
               'stored. Currently, there are no tests available, or this is an offline task, so please consider waiting for '
               'further evaluation.</div></div>')


def submit_form(contest: str = "", closed: str = "", no_attempts_left: bool = False) -> str:
    """closed: câu VNOI ghi thay cho ô chọn ngôn ngữ và nút nộp khi không cho nộp (templates/problem/submit-form.html)"""
    info = f'<div id="contest-info"><a href="/contest/{contest}">C - <div>1:00</div></a></div>' if contest else ""
    controls = f'<hr><span style="color: red">{closed}</span>' if closed else (
        '<select id="id_language" name="language"><option value="4">C++17</option>'
        '<option value="14">C++20</option><option value="9">Python 3</option>'
        '<option value="30">Pascal</option></select><div class="submit-bar">'
        f'<input type="submit" value="Submit!" class="button" {"disabled" if no_attempts_left else ""}></div>')
    return f'<html><body>{info}<form><input name="csrfmiddlewaretoken" value="tok">{controls}</form></body></html>'


def contest_page(status: str, inside: str = "", button: str = "", label: str = "Virtual join", login: bool = True) -> str:
    """inside: contest mà tài khoản đang ở trong; button: "join" hoặc "leave"; label: chữ trên nút"""
    info = f'<div id="contest-info"><a href="/contest/{inside}">C</a><a href="/contest/{inside}/ranking/">R</a></div>' if inside else ""
    form = (f'<form action="/contest/cup/{button}" method="post"><input name="csrfmiddlewaretoken" value="tok">'
            f'<input type="submit" value="{label}"></form>'
            if button else "")
    menu = "" if login else '<span id="user-links"><a href="/accounts/login/?next=/">Log in</a></span>'
    return f'<html><body>{menu}{info}{form}<div id="banner"><a class="date" href="#">{status}</a></div></body></html>'
