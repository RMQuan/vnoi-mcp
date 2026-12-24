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

> *Why did my last submission to `post` fail? Get the source and fix it.*

> *Here are my reference, brute-force and greedy solutions for `abc`. Do the tests catch the wrong ones?*

> [!NOTE]
> The tool's own messages are in Vietnamese. AI assistants handle that fine, whichever language you chat in.

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). It installs Python 3.12 for you if necessary.

### 1. Copy your VNOI session cookie

1. Log in to [oj.vnoi.info](https://oj.vnoi.info).
2. Open DevTools (`F12`, or `Cmd + Option + I` on macOS) → **Application** → **Cookies** → `https://oj.vnoi.info`.
3. Copy the value of `sessionid`.

> [!WARNING]
> This cookie gives **full access to your VNOI account**, like a password. Don't share it, commit it, or paste it into a chat.

You can skip this step if you only want to read public problems.

### 2. Connect your client

**Claude Desktop, Cursor, LM Studio** and other clients with a JSON config:

```json
{
  "mcpServers": {
    "vnoi": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/RMQuan/vnoi-mcp", "vnoi-mcp"],
      "env": { "VNOI_SESSION": "your_sessionid" }
    }
  }
}
```

**Claude Code**, from a local clone that keeps the cookie in `.env`:

```bash
git clone https://github.com/RMQuan/vnoi-mcp.git
cd vnoi-mcp
cp .env.example .env      # then fill in VNOI_SESSION
claude mcp add vnoi -- uv --directory "$PWD" run server.py
```

If a macOS app can't find `uv` or `uvx`, use the full path printed by `which uvx`.

### 3. Check that it works

Ask your assistant to *"check my VNOI login"*. It should answer with your username.

## Tools

### Read

These work without a cookie, as long as the page is public.

| Tool | What it does |
|---|---|
| `vnoi_search_problems` | Finds problems by name or code |
| `vnoi_list_problems` | Lists the problems of a contest with their limits and points |
| `vnoi_get_problem` | Returns the full statement as Markdown: limits, I/O files, formulas, samples, image links |
| `vnoi_get_editorial` | Returns the editorial |
| `vnoi_problem_submissions` | Lists everyone's submissions to a problem, filtered by verdict or language |

### Submit and review

| Tool | What it does |
|---|---|
| `vnoi_check_login` | Shows which account the cookie belongs to |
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

Then ask your assistant to verify it. `vnoi_verify_solutions` submits each solution, reports every mismatch, and compares them side by side:

```
| Submission | Loại | Verdict | B1 | B2 | Test sai | Chậm nhất |
|---|---|---|---|---|---|---|
| 101 (std.cpp) | đúng | AC | AC | AC | 0/20 | 0.412s |
| 102 (brute.cpp) | sai | TLE | AC | TLE | 9/20 | >TL |
| 103 (greedy.cpp) | sai | AC | AC | AC | 0/20 | 0.310s |

⚠ Lời giải sai 103 (greedy.cpp) vẫn AC: cần thêm test để loại nó.
• Lời giải đúng chậm nhất dùng 0.412s / 2s (21% time limit).
```

Here the greedy solution is wrong but still gets AC, so the tests need another case.

- **Every solution is a real submission.** They are sent one at a time, because VNOJ limits how many can wait in the queue.
- **It can be interrupted.** Progress is saved in a `.state.json` file next to the `.toml`, so calling it again continues without submitting twice.
- **After changing the tests**, run it with `rerun` to submit everything again.

| Tool | What it does |
|---|---|
| `vnoi_verify_solutions` | Runs the check described above |
| `vnoi_compare_submissions` | Compares submissions that already exist, by ID |
| `vnoi_rejudge_submission` | Rejudges one submission (needs rejudge permission) |
| `vnoi_download_package` | Saves the tests, checker and statement as a `.zip` (authors and curators only) |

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
| `VNOI_SESSION` | Your `sessionid` cookie |
| `VNOI_ALLOW_CONTEST` | Codes of running contests where the tool may act, separated by commas (`*` for all) |
| `VNOI_SUBMIT_DIR` | If set, only files inside this folder can be submitted |

## Safety

- **No accidental double submissions.** If the connection drops while submitting, the tool looks for your code in your history instead of sending it again. If it can't tell, it says so.
- **Only source files can be submitted**, so a stray path can't upload your `.env` or SSH keys.
- **Actions are confirmed.** Joining, leaving and aborting are checked against the page afterwards.
- **Content from VNOI is treated as data.** The assistant is told not to follow instructions hidden in a statement.

## Troubleshooting

| Message | What to do |
|---|---|
| `Chưa có VNOI_SESSION` | Add your cookie, see [Quick start](#1-copy-your-vnoi-session-cookie) |
| `Chưa đăng nhập hoặc cookie hết hạn` | The cookie expired. Log in again and copy the new one |
| `Không thấy danh sách bài của contest` | The contest hasn't started, or you haven't joined it |
| `ĐÃ CHẶN, chưa nộp` | You are competing in a running contest, see [Contest rules](#contest-rules) |
| `VẪN ĐANG CHẤM` | Still judging. Ask for the result again later; don't resubmit |
| `KHÔNG RÕ bài đã được nộp hay chưa` | The connection dropped. Check your submissions before trying again |
| `VNOI từ chối bài nộp (HTTP 403)` | The language isn't allowed for this problem, or Cloudflare blocked the request |
| `cần mã truy cập hoặc đồng ý điều khoản` | Join that contest in your browser instead |

## Limitations

- VNOI has no public API for this, so the tool reads its web pages. A redesign can break it; please [open an issue](https://github.com/RMQuan/vnoi-mcp/issues) if that happens.
- It can only see and do what your account can.
- It uses one account at a time.
- Features that need a login are tested against pages rebuilt from [VNOJ's source code](https://github.com/VNOI-Admin/OJ). The newer ones, especially the setter tools, have had little use on the live site so far.

## Development

```bash
uv run pytest               # offline: no cookie or network needed
uv run mcp dev server.py    # try the tools in MCP Inspector
```

| File | Role |
|---|---|
| `server.py` | MCP tools and prompts |
| `vnoi_session.py` | Settings, login, requests and error messages |
| `vnoi_read_problem.py`, `vnoi_read_statement.py` | Problem lists, statements and editorials |
| `vnoi_submit.py`, `vnoi_result.py`, `vnoi_history.py` | Submitting, results and submission lists |
| `vnoi_contest.py` | Contest rules, joining and leaving |
| `vnoi_compare.py`, `vnoi_verify.py`, `vnoi_setter.py` | Setter tools |

The parsers are tested with trimmed copies of public VNOI pages in `tests/fixtures`. When a page changes, update its fixture first, then the parser.

## License

[MIT](LICENSE) © 2026 RMQuan
