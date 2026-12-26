<div align="center">

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
  <img alt="vnoi-mcp" src="docs/assets/logo-light.svg" height="64">
</picture>
</p>

**Đọc đề, nộp bài và tìm lỗi trên [VNOI Online Judge](https://oj.vnoi.info) ngay trong trợ lý AI của bạn.**

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776ab?style=flat-square&labelColor=24292f&logo=python&logoColor=white)](pyproject.toml) [![Runs on macOS, Linux and Windows](https://img.shields.io/badge/runs_on-macOS_%C2%B7_Linux_%C2%B7_Windows-2da44e?style=flat-square&labelColor=24292f&logo=gnometerminal&logoColor=white)](#bắt-đầu) [![Model Context Protocol](https://img.shields.io/badge/MCP-server-6e40c9?style=flat-square&labelColor=24292f&logo=modelcontextprotocol&logoColor=white)](https://modelcontextprotocol.io) [![License: MIT](https://img.shields.io/badge/license-MIT-bf5700?style=flat-square&labelColor=24292f&logo=opensourceinitiative&logoColor=white)](LICENSE)

[English](README.md) | **Tiếng Việt**

[Bắt đầu](#bắt-đầu) · [Các tool](#các-tool) · [Luật contest](#luật-contest) · [Tài liệu](#tài-liệu) · [Đóng góp](CONTRIBUTING.md)

<br>

<img alt="Trợ lý AI nộp bài, đọc xem test nào sai, sửa lỗi tràn số rồi được AC" src="docs/assets/demo.vi.svg" width="800">

</div>

<br>

`vnoi-mcp` là một [MCP](https://modelcontextprotocol.io) server nối Claude, Codex, Cursor, VS Code và các ứng dụng AI khác với VNOI. Trợ lý của bạn có thể đọc đề, nộp code và chỉ ra test nào làm bài sai, còn bạn không phải rời trình soạn thảo.

## Điểm nổi bật

- **Đề bài AI đọc được.** Đề ở dạng Markdown gọn gàng, đủ công thức, giới hạn và test mẫu, kể cả khi đề [chỉ có file PDF](docs/tools.md#pdf-statements). Hình vẽ được đưa dưới dạng ảnh.
- **Kết quả đủ để sửa bài.** Thấy ngay test sai đầu tiên, điểm từng batch và phản hồi của trình chấm, không chỉ mỗi chữ `WA`.
- **Luyện tập có chọn lọc.** Tìm bài theo dạng, nguồn đề và điểm, bỏ qua những bài đã giải.
- **Contest và bảng xếp hạng.** Thi ảo contest cũ và biết [ngay phút này mình đứng thứ mấy](docs/tools.md#rankings), hoặc theo dõi contest đang diễn ra.
- **Kiểm tra chính bộ test.** Người ra đề biết được [lời giải sai nào vẫn lọt qua](docs/problem-setters.md).
- **Cẩn thận với tài khoản của bạn.** Trợ lý không bao giờ thấy mật khẩu hay cookie, và rớt mạng cũng không dẫn tới nộp lại bừa.

Chạy trên macOS, Linux và Windows.

## Bắt đầu

### 1. Cài đặt

Bạn cần có [uv](https://docs.astral.sh/uv/getting-started/installation/). Nó tự lo Python và các thư viện.

[<img alt="Install in Cursor" src="https://cursor.com/deeplink/mcp-install-dark.svg" height="28">](https://cursor.com/en/install-mcp?name=vnoi&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJnaXQraHR0cHM6Ly9naXRodWIuY29tL1JNUXVhbi92bm9pLW1jcCIsInZub2ktbWNwIl19) [<img alt="Install in VS Code" src="https://img.shields.io/badge/Install_in-VS_Code-0098ff?style=for-the-badge" height="28">](https://insiders.vscode.dev/redirect?url=vscode%3Amcp%2Finstall%3F%257B%2522name%2522%253A%2522vnoi%2522%252C%2522command%2522%253A%2522uvx%2522%252C%2522args%2522%253A%255B%2522--from%2522%252C%2522git%252Bhttps%253A%252F%252Fgithub.com%252FRMQuan%252Fvnoi-mcp%2522%252C%2522vnoi-mcp%2522%255D%257D) [<img alt="Add to LM Studio" src="https://files.lmstudio.ai/deeplink/mcp-install-light.svg" height="28">](https://lmstudio.ai/install-mcp?name=vnoi&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJnaXQraHR0cHM6Ly9naXRodWIuY29tL1JNUXVhbi92bm9pLW1jcCIsInZub2ktbWNwIl19)

<details open>
<summary><b>Claude Code</b></summary>

```bash
claude mcp add --scope user vnoi -- uvx --from git+https://github.com/RMQuan/vnoi-mcp vnoi-mcp
```

</details>

<details>
<summary><b>Codex</b></summary>

```bash
codex mcp add vnoi -- uvx --from git+https://github.com/RMQuan/vnoi-mcp vnoi-mcp
```

</details>

<details>
<summary><b>Claude Desktop, Cursor, LM Studio và các ứng dụng khác</b></summary>

Thêm đoạn này vào cấu hình MCP của ứng dụng. Với Claude Desktop, mở file cấu hình ở **Settings → Developer → Edit Config**.

```json
{
  "mcpServers": {
    "vnoi": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/RMQuan/vnoi-mcp", "vnoi-mcp"]
    }
  }
}
```

Nếu ứng dụng trên macOS báo không tìm thấy `uvx`, hãy ghi đường dẫn đầy đủ mà lệnh `which uvx` in ra.

</details>

<details>
<summary><b>VS Code</b></summary>

```bash
code --add-mcp '{"name":"vnoi","command":"uvx","args":["--from","git+https://github.com/RMQuan/vnoi-mcp","vnoi-mcp"]}'
```

</details>

### 2. Đăng nhập

Bảo trợ lý: **đăng nhập VNOI**. Một cửa sổ trình duyệt mở ra để bạn đăng nhập, còn trợ lý chỉ nhận lại tên tài khoản. Nếu chỉ đọc đề công khai thì không cần bước này.

Bạn dùng Firefox, Safari, hoặc máy không có màn hình? Xem [cách đăng nhập khác](docs/configuration.md#logging-in).

### 3. Dùng thử

```text
Đọc bài vnoicup25_r1_a rồi giải thích chỗ khó của nó.
```

```text
Tìm các bài bao lồi dưới 1 điểm, có lời giải và mình chưa làm.
```

```text
Bài nộp gần nhất của mình ở post sai chỗ nào? Lấy code về sửa giúp mình.
```

## Các tool

| Việc cần làm | Tool |
|---|---|
| **Tìm bài** | `vnoi_search_problems` · `vnoi_list_contests` · `vnoi_list_problems` |
| **Đọc đề** | `vnoi_get_problem` · `vnoi_get_samples` · `vnoi_view_images` · `vnoi_get_editorial` |
| **Nộp bài** | `vnoi_submit` · `vnoi_get_result` · `vnoi_abort_submission` |
| **Xem lại** | `vnoi_my_submissions` · `vnoi_problem_submissions` · `vnoi_get_source` |
| **Thi** | `vnoi_join_contest` · `vnoi_leave_contest` · `vnoi_get_ranking` |
| **Kiểm tra bộ test** | `vnoi_preview_solutions` · `vnoi_verify_solutions` · `vnoi_compare_submissions` |
| **Đăng nhập** | `vnoi_login` · `vnoi_check_login` |

Trang [tra cứu tool](docs/tools.md) mô tả từng tool, các ngôn ngữ nộp được và cách đọc kết quả.

## Luật contest

> [!IMPORTANT]
> **Đừng dùng AI để giải bài trong contest bạn đang thi.** Đó là gian lận. Tool chặn các trường hợp rõ ràng, nhưng trách nhiệm vẫn là của bạn.

| Bạn đang | Vào, nộp bài, rời |
|---|---|
| Luyện tập, hoặc thi ảo | Được |
| Là tác giả hay tester, vào xem contest đang diễn ra | Được; bài nộp không tính vào bảng xếp hạng |
| Thi chính thức trong contest đang diễn ra | **Bị chặn**, trừ khi bạn [cho phép contest đó](docs/configuration.md#allowing-a-running-contest) |

VNOI cũng có thể cấm tài khoản nộp lời giải chính thức khi chưa tự giải được bài. Tool sẽ nhắc lại điều này khi cần.

## Bảo mật

- **Thông tin đăng nhập chỉ nằm trên máy bạn.** Cửa sổ đăng nhập dùng hồ sơ trình duyệt tạm. Tool chỉ giữ cookie của VNOI, trong một file mà chỉ tài khoản máy của bạn đọc được.
- **Cookie chỉ được gửi tới `https://oj.vnoi.info`.** Tool không đi theo chuyển hướng sang nơi khác, và thông báo lỗi không bao giờ chứa cookie.
- **Chỉ nộp được file mã nguồn**, nên gõ nhầm đường dẫn cũng không làm lộ `.env` hay khóa SSH.
- **Không nộp lại bừa.** Nếu mất phản hồi, tool tìm code của bạn trong lịch sử nộp. Không chắc thì nó nói rõ là không chắc.
- **Nội dung lấy từ VNOI chỉ là dữ liệu.** Trợ lý được dặn không làm theo chỉ dẫn giấu trong đề bài.

## Tài liệu

Các trang này hiện chỉ có tiếng Anh.

| Trang | Nội dung |
|---|---|
| [Tool reference](docs/tools.md) | Từng tool, cách đọc kết quả, ngôn ngữ, đề PDF, prompt |
| [For problem setters](docs/problem-setters.md) | Kiểm tra bộ test bằng lời giải đúng và lời giải sai |
| [Configuration](docs/configuration.md) | Đăng nhập, cài đặt, contest đang diễn ra, cập nhật |
| [Troubleshooting](docs/troubleshooting.md) | Ý nghĩa các thông báo và những giới hạn đã biết |

## Đóng góp

Rất hoan nghênh báo lỗi và pull request. VNOI không có API công khai cho việc này nên tool phải đọc trang web: nếu VNOI đổi giao diện làm tool hỏng, hãy [mở issue](https://github.com/RMQuan/vnoi-mcp/issues). [CONTRIBUTING.md](CONTRIBUTING.md) hướng dẫn cách chạy test và cấu trúc code.

## Lời cảm ơn

Cảm ơn [VNOI](https://vnoi.info) vì hệ thống chấm và kho bài, cảm ơn [VNOJ](https://github.com/VNOI-Admin/OJ), phần mềm mã nguồn mở phía sau. Đây là dự án độc lập, không phải sản phẩm chính thức của VNOI.

## Giấy phép

[MIT](LICENSE) © 2026 RMQuan
