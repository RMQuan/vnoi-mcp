import pytest
from bs4 import BeautifulSoup

from vnoi_mcp.problems.samples import get_samples, parse_samples
from vnoi_mcp.session import VnoiError


# ---- ví dụ

def samples(body):
    return parse_samples(BeautifulSoup(f"<div>{body}</div>", "html.parser").div)


def test_samples_both_layouts():
    flat = ("<h4>Input</h4><pre>n a b</pre><h4>Sample Input 1</h4><pre><code>1 2 \n\n3\n</code></pre>"
            "<h4>Sample Output 1</h4><pre>6\n</pre><h4>Notes</h4><pre>1+2</pre>"
            "<h4>Sample Input 2</h4><pre>4<br>5</pre><h4>Sample Output 2</h4><pre>9</pre>")
    assert samples(flat) == ([{"input": "1 2 \n\n3\n", "output": "6\n"}, {"input": "4\n5", "output": "9"}], False)
    nested = ("<h4>Ví dụ</h4><h5>Input</h5><pre>1</pre><h5>Output</h5><pre>2</pre><h5>Giải thích</h5><pre>x</pre>")
    assert samples(nested) == ([{"input": "1", "output": "2"}], False)
    assert samples("<h4>Input</h4><pre>n</pre>") == ([], False)


@pytest.mark.parametrize("left, right", [("Dữ liệu vào", "Dữ liệu ra"), ("Dữ liệu vào mẫu 1", "Dữ liệu ra mẫu 1"), ("Đầu vào", "Đầu ra"),
                                         ("Dữ liệu", "Kết quả")])
def test_vietnamese_headings(left, right):
    body = f"<h4>Ví dụ</h4><h5>{left}</h5><pre>1</pre><h5>{right}</h5><pre>2</pre>"
    assert samples(body) == ([{"input": "1", "output": "2"}], False)


@pytest.mark.parametrize("body", [
    "<h4>Sample Input</h4><pre>1</pre>",
    "<h4>Sample Output</h4><pre>1</pre>",
    "<h4>Sample Input</h4><pre>1</pre><pre>2</pre><h4>Sample Output</h4><pre>3</pre>"])
def test_samples_that_do_not_pair_up_are_flagged(body):
    assert samples(body)[1]


def test_get_samples_saves_exact_files(fake, html, tmp_path):
    s = fake({"/problem/voi23_sdev": html("problem.html")})
    out = get_samples(s, "voi23_sdev")
    assert out.startswith("1 ví dụ của bài voi23_sdev. Bài đọc từ SDEV.INP") and "```\n2 10\n1 2 3 4\n2 1 4 3\n```" in out
    for _ in range(2):                        # gọi lại thì không sao vì nội dung y hệt
        assert str(tmp_path / "voi23_sdev_1.in") in get_samples(s, "voi23_sdev", str(tmp_path))
    assert (tmp_path / "voi23_sdev_1.in").read_bytes() == b"2 10\n1 2 3 4\n2 1 4 3\n"
    assert (tmp_path / "voi23_sdev_1.out").read_bytes() == b"6\n"
    (tmp_path / "voi23_sdev_1.out").write_text("cua toi")
    with pytest.raises(VnoiError, match="không ghi đè"):
        get_samples(s, "voi23_sdev", str(tmp_path))
    assert (tmp_path / "voi23_sdev_1.out").read_text() == "cua toi"
    with pytest.raises(VnoiError, match="save_dir"):
        get_samples(s, "voi23_sdev", "tuong/doi")
