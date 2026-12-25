<div align="center">

# vnoi-mcp

**Use [VNOI Online Judge](https://oj.vnoi.info) from your AI assistant.**

Read problems, submit code, inspect verdicts, and check whether your tests are strong enough, without leaving the chat.

[![test](https://github.com/RMQuan/vnoi-mcp/actions/workflows/test.yml/badge.svg)](https://github.com/RMQuan/vnoi-mcp/actions/workflows/test.yml) ![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue) [![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[Quick start](#quick-start) · [Tools](#tools) · [For problem setters](#for-problem-setters) · [Contest rules](#contest-rules) · [Troubleshooting](#troubleshooting)

</div>

---

`vnoi-mcp` is an [MCP](https://modelcontextprotocol.io) server. It works with Claude Code, Claude Desktop, Cursor, LM Studio, and any other MCP client. Once connected, you can ask things like:

> *Read `vnoicup25_r1_a` and explain what makes it tricky.*

> *Find convex hull problems under 1 point that have an editorial and that I haven't solved yet.*

> *Why did my last submission to `post` fail? Get the source and fix it.*

> *Here are my reference, brute-force and greedy solutions for `abc`. Do the tests catch the wrong ones?*

> [!NOTE]
> The tool's own messages are in Vietnamese. AI assistants handle that fine, whichever language you chat in.

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). It installs Python 3.12 for you if necessary.

### 1. Connect your client

**Claude Code**

```bash
claude mcp add vnoi -- uvx --from git+https://github.com/RMQuan/vnoi-mcp vnoi-mcp
```

**Claude Desktop, Cursor, LM Studio** and other clients with a JSON config:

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

If a macOS app can't find `uvx`, use the full path printed by `which uvx`.

### 2. Log in

You can skip this step if you only want to read public problems.

Ask your assistant to *"log in to VNOI"*. It opens your default browser, and what happens next depends on which one that is:

| Default browser | What you do |
|---|---|
| Chrome, Edge, Brave, Vivaldi, Chromium, or Cốc Cốc on Windows | Log in to VNOI in the separate window that opens. That's all |
| Firefox, Safari, Arc, Dia and others | Follow the page that opens: copy one cookie from VNOI and paste it there. If you also have a browser from the first row, the page offers its window instead |

Either way the assistant only gets your username back. It never sees your password or your cookie.

The separate window starts signed out, because it doesn't touch your normal browser profile. If Google refuses to sign you in there, or the computer has no screen, [log in from a terminal](#logging-in-from-a-terminal).

### 3. Check that it works

Ask your assistant to *"check my VNOI login"*. It should answer with your username.

### Logging in from a terminal

```bash
uvx --from git+https://github.com/RMQuan/vnoi-mcp vnoi-mcp login --paste
```

It asks for your `sessionid` cookie, which stays hidden while you paste it. To find it, log in to [oj.vnoi.info](https://oj.vnoi.info), open DevTools (`F12`, or `Cmd + Option + I` on macOS) → **Application** (**Storage** in Firefox and Safari) → **Cookies** → `https://oj.vnoi.info`.

> [!WARNING]
> This cookie gives **full access to your VNOI account**, like a password. Don't share it, commit it, or paste it into a chat.

Without `--paste`, the same command opens your default browser as described above. `vnoi-mcp logout` removes the saved login from your computer.

## Tools

### Read

These work without logging in, as long as the page is public.

| Tool | What it does |
|---|---|
| `vnoi_search_problems` | Finds problems by name, code, topic, source and points; optionally only those with an editorial or that you haven't solved |
| `vnoi_list_contests` | Lists running, upcoming and finished contests, filtered by name or tag |
| `vnoi_list_problems` | Lists the problems of a contest with their limits and points, which ones you have solved, and the organisers' announcements |
| `vnoi_get_problem` | Returns the full statement as Markdown: limits, I/O files, formulas, samples, image links. PDF statements are read too, see [PDF statements](#pdf-statements) |
| `vnoi_view_pdf` | Shows pages of a PDF statement as images, for drawings, scans and formulas |
| `vnoi_get_samples` | Returns the samples exactly as written (in PDFs, spacing may differ), or saves them as `.in` and `.out` files so your code can be tested before submitting |
| `vnoi_get_editorial` | Returns the editorial |
| `vnoi_problem_submissions` | Lists everyone's submissions to a problem, filtered by verdict or language |

### PDF statements

Many VNOI problems, such as those from Free Contest, ICPC and the student olympiad, are only a PDF. The tool rebuilds the text from where each character sits on the page, because plain text extraction turns `10^9` into `109` and mixes up the two columns of a sample table.

- Exponents and indices come out as `10^9` and `a_i`, fractions as `(a/b)`, and tables as Markdown.
- If one file holds a whole contest, you get only the part for your problem. If the tool can't tell which part that is, it returns everything and no samples.
- `�` marks a symbol the file itself doesn't identify, common in PDFs made by Word. The assistant is told not to guess but to look at the page.
- `vnoi_view_pdf` returns the pages themselves as images, so the assistant can see drawings, scans and those formulas. It picks the pages of your problem, sends up to 5 at a time, and needs a client and a model that accept images. Images use more tokens than text, so it is only meant for the pages that need it.

### Submit and review

| Tool | What it does |
|---|---|
| `vnoi_login` | Opens your default browser so you can log in |
| `vnoi_check_login` | Shows which account is logged in |
| `vnoi_submit` | Submits a file or pasted code, waits up to 45 seconds, and returns the result |
| `vnoi_get_result` | Returns a result, partial results while judging, or the details of one test |
| `vnoi_my_submissions` | Lists your submissions, filtered by problem, verdict or language |
| `vnoi_get_source` | Returns the source code of a submission |
| `vnoi_abort_submission` | Stops one of your submissions that is still being judged |

A result looks like this. Runs of accepted tests are merged to keep it short:

```
Submission 1234567: WA | 25/50 điểm | sai đầu tiên: batch 2, test 2 (WA)
abc | C++17 | Dec. 24, 2026, 5:34 p.m.
Batch #1 (25/25 điểm)
  Test 1-14: AC | tối đa 0.010s | tối đa 680.00 KB
Batch #2 (0/25 điểm)
  Test 1: AC | 0.009s | 680.00 KB
  Test 2: WA | 0.009s | 680.00 KB
```

If VNOI lets your account see the test data, the input, answer and output of the first failing test follow. Judge feedback and compiler warnings are included when they help.

<details>
<summary><b>Languages</b></summary>

Pass a short name, the name shown on VNOI, or its ID. If you leave it out, the file extension decides, and pasted code is treated as C++17.

| Name | ID | | Name | ID |
|---|---|---|---|---|
| `cpp17` | 4 | | `python3` | 9 |
| `cpp20` | 14 | | `pypy3` | 17 |
| `cpp23` | 23 | | `java` | 18 |
| `c` | 5 | | `rust` | 22 |

</details>

### Contests

| Tool | What it does |
|---|---|
| `vnoi_join_contest` | Joins a finished contest virtually, or a running one as its author or tester |
| `vnoi_leave_contest` | Leaves the current contest |

See [Contest rules](#contest-rules) for what is blocked and why.

### Prompts

Clients that support MCP prompts also get `giai_bai` (solve a problem step by step) and `kiem_tra_de` (review a problem as a tester).

## For problem setters

A test set is only as good as the wrong solutions it rejects. Write down the verdict you expect from each solution in a `.toml` file next to them:

```toml
problem = "abc"

[solutions]
"std.cpp"    = "AC"
"brute.cpp"  = {B1 = "AC", B2 = "TLE"}                         # one verdict per batch
"greedy.cpp" = "!AC"                                           # any wrong verdict will do
"slow.py"    = {expect = ["TLE", "MLE"], language = "pypy3"}
```

Then ask your assistant to verify it. `vnoi_preview_solutions` first shows the account, the languages and how many real submissions it will take. `vnoi_verify_solutions` then submits each solution, reports every mismatch, and compares them side by side:

```
| Submission | Loại | Verdict | B1 | B2 | Test sai | Chậm nhất |
|---|---|---|---|---|---|---|
| 101 (std.cpp) | đúng | AC | AC | AC | 0/20 | 0.412s |
| 102 (brute.cpp) | sai | TLE | AC | TLE | 9/20 | >TL |
| 103 (greedy.cpp) | sai | AC | AC | AC | 0/20 | 0.310s |

⚠ Lời giải sai 103 (greedy.cpp) vẫn AC: cần thêm test để loại nó.
• Lời giải đúng chậm nhất dùng 0.412s / 2s (21% time limit).

| Test | 102 (brute.cpp) | 103 (greedy.cpp) |
|---|---|---|
| B1: 1-10 | AC | AC |
| B2: 1 | AC | AC |
| B2: 2-10 | TLE | AC |
```

Here the greedy solution is wrong but still gets AC, so the tests need another case. The last table shows which tests reject which wrong solution.

- **Every solution is a real submission.** They are sent one at a time, because VNOJ limits how many can wait in the queue.
- **It can be interrupted.** Progress is saved in a `.state.json` file next to the `.toml`, so calling it again continues where it stopped. If a reply was lost, the solution is sent again only when a minute has passed and your history shows it never arrived. Two runs of the same file can't overlap.
- **Pretests are not final.** In a contest that only runs pretests, the report says so. Call it again after the system tests to get the final result; nothing is submitted again.
- **A partial expectation is fine.** With only `{B1 = "AC"}`, the solution is checked but counted as neither correct nor wrong.
- **After changing the tests**, run it with `rerun` to submit everything again.

| Tool | What it does |
|---|---|
| `vnoi_preview_solutions` | Shows what the check would do, without submitting |
| `vnoi_verify_solutions` | Runs the check described above |
| `vnoi_compare_submissions` | Compares submissions that already exist, by ID |

## Contest rules

**Don't use AI to solve problems in a contest you are competing in.** It is cheating. The tool blocks the obvious cases, but the responsibility is yours.

| Your situation | Join, submit, leave |
|---|---|
| Practising, or in a virtual contest | Allowed |
| Author or tester, spectating a running contest | Allowed; these submissions are not ranked |
| Officially competing in a running contest | **Blocked** |

Sometimes you need to test a running contest with an ordinary account, or the contest is a long-running practice set. In that case, allow it by its code:

```env
VNOI_ALLOW_CONTEST=my_contest
```

Joining a running contest this way is an official participation and may affect your rating.

Two more things to keep in mind:

- **Editorials:** VNOI treats submitting an official solution before solving the problem yourself as a bannable offence. The tool repeats this warning when it applies.
- **Judging capacity is shared.** Don't let an assistant resubmit blindly.

## Settings

Put these in `.env` for a local clone, or in the `env` block of your client's config. Changes to `.env` apply immediately, without a restart.

| Variable | Purpose |
|---|---|
| `VNOI_SESSION` | A `sessionid` cookie, if you prefer to configure it yourself. A later login through `vnoi_login` replaces it until you change this value |
| `VNOI_BROWSER` | Full path of a Chromium-based browser to use for the login window, instead of your default browser. It must support `--user-data-dir` |
| `VNOI_ALLOW_CONTEST` | Codes of running contests where the tool may act, separated by commas (`*` for all) |
| `VNOI_SUBMIT_DIR` | If set, only files inside this folder can be submitted |

## Safety

- **Your login stays on your computer.** The login window uses a temporary browser profile that is deleted afterwards, so your other tabs and accounts are not touched. The page for pasting a cookie is served by your own computer, at a random address that stops working once you are done. Only the VNOI cookie is kept, in `~/.config/vnoi-mcp/session.json`, readable only by your user account. It is never shown to the assistant.
- **No accidental double submissions.** If the connection drops while submitting, the tool looks for your code in your history instead of sending it again. If it can't tell, it says so.
- **Your cookie only goes to `https://oj.vnoi.info`.** Redirects to any other address are not followed, and error messages never include it.
- **Only source files can be submitted**, so a stray path can't upload your `.env` or SSH keys.
- **Actions are confirmed.** Joining, leaving and aborting are checked against the page afterwards.
- **Content from VNOI is treated as data.** The assistant is told not to follow instructions hidden in a statement.

## Troubleshooting

| Message | What to do |
|---|---|
| `Chưa đăng nhập VNOI` | [Log in](#2-log-in) first |
| `Chưa đăng nhập hoặc cookie hết hạn` | Your login expired. Log in again |
| `Máy này không có màn hình để mở trình duyệt` | [Log in from a terminal](#logging-in-from-a-terminal) |
| `VNOI không nhận cookie này` | Copy the whole `sessionid` value again, while logged in to VNOI |
| `Không thấy danh sách bài của contest` | The contest hasn't started, or you haven't joined it |
| `ĐÃ CHẶN, chưa nộp` | You are competing in a running contest, see [Contest rules](#contest-rules) |
| `VẪN ĐANG CHẤM` | Still judging. Ask for the result again later; don't resubmit |
| `Một lượt kiểm tra khác của manifest này đang chạy` | The previous check is still submitting. Wait a minute, then call it again |
| `chưa nộp lại để tránh trùng` | A reply from VNOI was lost. Call the check again after the number of seconds it gives |
| `Cookie VNOI_SESSION có ký tự lạ` | The cookie was copied wrongly. Copy it again, or remove `VNOI_SESSION` and log in |
| `KHÔNG RÕ bài đã được nộp hay chưa` | The connection dropped. Check your submissions before trying again |
| `Chưa nộp: VNOI đang không cho nộp bài này` | The problem has no test data or no judge right now. Nothing was sent |
| `(mới chấm pretest)` | The system tests haven't run yet, so an AC can still change |
| `VNOI từ chối bài nộp (HTTP 403)` | The language isn't allowed for this problem, or Cloudflare blocked the request |
| `cần mã truy cập hoặc đồng ý điều khoản` | Join that contest in your browser instead |

## Limitations

- VNOI has no public API for this, so the tool reads its web pages. A redesign can break it; please [open an issue](https://github.com/RMQuan/vnoi-mcp/issues) if that happens.
- It can only see and do what your account can.
- Drawings and scanned pages in PDF statements are only available as images. See [PDF statements](#pdf-statements).
- Points on VNOI follow how few people solved a problem. Some rarely solved problems still show 0.01, so a low value doesn't always mean easy.
- Statements embedded from another site, such as Google Drive, are returned as a link.
- It uses one account at a time.
- Every tool has been used on the live site. Spectating a running contest as its author or tester, and the block on submitting while you compete, have been tested on a local copy of [VNOJ](https://github.com/VNOI-Admin/OJ), the software VNOI runs. Logging in by pasting a cookie has only been tested against a fake page.
- It can't rejudge submissions or download a problem's tests. Use the VNOI site for that.

## Development

```bash
uv run pytest               # offline: no cookie or network needed
uv run mcp dev server.py    # try the tools in MCP Inspector

# log in to a fake VNOI on your machine with a real, hidden browser
VNOI_TEST_REAL_BROWSER=1 uv run pytest tests/test_real_browser.py
```

GitHub Actions runs both kinds of tests on Linux, macOS and Windows.

| File | Role |
|---|---|
| `server.py` | MCP tools and prompts |
| `vnoi_login.py`, `vnoi_login_page.py` | Logging in through the default browser |
| `vnoi_session.py` | Settings, saved login, requests and error messages |
| `vnoi_read_problem.py`, `vnoi_read_statement.py` | Problem and contest lists, statements and editorials |
| `vnoi_pdf.py`, `vnoi_pdf_view.py` | Text, formulas and samples from PDF statements; pages as images |
| `vnoi_submit.py`, `vnoi_result.py`, `vnoi_history.py` | Submitting, results and submission lists |
| `vnoi_contest.py` | Contest rules, joining and leaving |
| `vnoi_compare.py`, `vnoi_verify.py` | Setter tools |

The parsers are tested with trimmed copies of public VNOI pages in `tests/fixtures`. When a page changes, update its fixture first, then the parser.

## License

[MIT](LICENSE) © 2026 RMQuan
