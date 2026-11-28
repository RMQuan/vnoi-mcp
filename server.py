from mcp.server import MCPServer

from vnoi_session import make_session
from vnoi_read_problem import list_problems
from vnoi_read_statement import get_problem
from vnoi_submit import submit_problem, get_result

mcp = MCPServer("vnoi")
def _safe(fn):
    """Chạy hàm, nếu lỗi thì trả về nội dung lỗi để model đọc được"""
    try:
        return fn()
    except Exception as e:
        return f"Lỗi: {type(e).__name__}: {e}"
    
@mcp.tool()
def vnoi_list_problems(contest_id: str) -> str:
    """Liệt kê các bài trong một contest VNOI (mã bài, tên, time limit, memory limit, điểm).
    contest_id: mã contest, ví dụ "vnoicup25_r1"."""
    def run():
        s = make_session()
        problems = list_problems(s, contest_id)
        return "\n".join(
            f"{p['code']} | {p['name']} | {p['time_limit']}s | {p['memory_limit']} | {p['points']}đ"
            for p in problems
        )
    return _safe(run)

@mcp.tool()
def vnoi_get_problem(problem_code: str) -> str:
    """Lấy đề bài đầy đủ (bao gồm Points, Time limit, Memory limit, loại INPUT (stdin, file), kiểu OUTPUT (stdout, file), đề bài, định dạng Input, định dạng Output, subtask, test mẫu, giải thích) dạng Markdown.
    problem_code: mã bài, ví dụ "vnoicup25_r1_a"."""
    def run():
        s = make_session()
        return get_problem(s, problem_code)
    return _safe(run)

@mcp.tool()
def vnoi_submit(problem_code: str, code: str, language: str = "4") -> str:
    """Nộp code lên VNOI, đợi chấm xong rồi trả về kết quả từng test
    (batch, trạng thái AC/WA/TLE/..., thời gian, bộ nhớ).
    problem_code: mã bài, ví dụ "vnoicup25_r1_a".
    code: mã nguồn.
    language: mã ngôn ngữ — 4 = C++17 (mặc định), 14 = C++20, 23 = C++23, 9 = Python 3, 17 = PyPy 3."""
    def run():
        s = make_session()
        sid = submit_problem(s, problem_code, code, language)
        return f"Submission ID: {sid}\n" + get_result(s, sid)
    return _safe(run)

@mcp.tool()
def vnoi_get_result(submission_id: str) -> str:
    """Xem lại kết quả của một bài đã nộp (dùng khi vnoi_submit báo hết thời gian chờ).
    submission_id: ID của submission, ví dụ "1234567"."""
    def run():
        s = make_session()
        return get_result(s, submission_id)
    return _safe(run)

if __name__ == "__main__":
    mcp.run()