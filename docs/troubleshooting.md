# Troubleshooting

[← Back to the README](../README.md)

## Messages

| Message | What to do |
|---|---|
| `Chưa đăng nhập VNOI` | [Log in](configuration.md#logging-in) first |
| `Chưa đăng nhập hoặc cookie hết hạn` | Your login expired. Log in again |
| `Máy này không có màn hình để mở trình duyệt` | [Log in from a terminal](configuration.md#logging-in-from-a-terminal) |
| `VNOI không nhận cookie này` | Copy the whole `sessionid` value again, while logged in to VNOI |
| `Không thấy danh sách bài của contest` | The contest hasn't started, or you haven't joined it |
| `ĐÃ CHẶN, chưa nộp` | You are competing in a running contest, see [Contest rules](../README.md#contest-rules) |
| `Không xem được bảng xếp hạng` | The contest code is wrong, the contest hasn't started, or its ranking is private |
| `VẪN ĐANG CHẤM` | Still judging. Ask for the result again later; don't resubmit |
| `Một lượt kiểm tra khác của manifest này đang chạy` | The previous check is still submitting. Wait a minute, then call it again |
| `chưa nộp lại để tránh trùng` | A reply from VNOI was lost. Call the check again after the number of seconds it gives |
| `Cookie VNOI_SESSION có ký tự lạ` | The cookie was copied wrongly. Copy it again, or remove `VNOI_SESSION` and log in |
| `KHÔNG RÕ bài đã được nộp hay chưa` | The connection dropped. Check your submissions before trying again |
| `Chưa nộp: VNOI đang không cho nộp bài này` | The problem has no test data or no judge right now. Nothing was sent |
| `(mới chấm pretest)` | The system tests haven't run yet, so an AC can still change |
| `VNOI từ chối bài nộp (HTTP 403)` | The language isn't allowed for this problem, or Cloudflare blocked the request |
| `cần mã truy cập hoặc đồng ý điều khoản` | Join that contest in your browser instead |

## Known limitations

- VNOI has no public API for this, so the tool reads its web pages. A redesign can break it; please [open an issue](https://github.com/RMQuan/vnoi-mcp/issues) if that happens. A weekly check reads the public pages, but it can't see anything that needs an account, such as results.
- It can only see and do what your account can.
- Drawings and scanned pages in PDF statements are only available as images. See [PDF statements](tools.md#pdf-statements).
- Points on VNOI follow how few people solved a problem. Some rarely solved problems still show 0.01, so a low value doesn't always mean easy.
- In a virtual contest the tool works out the ranking itself. Replayed to the end, 14 past contests (about 7,400 people) matched VNOI's final ranking except for 4 people, each one place off. The live virtual ranking has been tested with real contest data, but not from inside a virtual contest.
- Drawings are sent as they are. One that is larger than 0.7 MB, or stored outside VNOI's sites, is returned as a link.
- Statements embedded from another site, such as Google Drive, are returned as a link.
- It uses one account at a time.
- Every tool has been used on the live site. Spectating a running contest as its author or tester, and the block on submitting while you compete, have been tested on a local copy of [VNOJ](https://github.com/VNOI-Admin/OJ), the software VNOI runs. Logging in by pasting a cookie has only been tested against a fake page.
- Pretest results, problems that mix batches with single tests, closed submit forms, language-specific limits and attempt counts have only been tested with pages built from VNOJ's templates.
- It can't rejudge submissions or download a problem's tests. Use the VNOI site for that.
