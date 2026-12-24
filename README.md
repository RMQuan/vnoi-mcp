<div align="center">

# 🧑‍💻 vnoi-mcp

**Let AI read problems, write code, and submit on [VNOI Online Judge](https://oj.vnoi.info).**

An MCP server that connects Claude, LM Studio, Cursor, and other MCP clients to VNOJ: read statements, submit solutions, and get per-test verdicts, all without leaving the chat.

![Python](https://img.shields.io/badge/python-3.12%2B-blue) ![MCP](https://img.shields.io/badge/MCP-server-purple) ![uv](https://img.shields.io/badge/managed%20by-uv-orange) [![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

</div>

---

## ✨ What it does

One prompt is all it takes:

> *"Solve contest `vnoicup25_r1`: read each problem, write a C++17 solution, submit it, and if it fails, read the verdict, fix it, and resubmit."*

The model then loops on its own:

```
list_problems ─► get_problem ─► write code ─► submit
                                    ▲            │
                                    └─ WA/TLE ◄──┘
```

It's especially handy for **problem setters**: have the AI solve your problems independently and submit, to surface weak tests, wrong tests, or ambiguous statements.

## 🧰 Tools

| Tool | Arguments | Returns |
|---|---|---|
| `vnoi_get_problem` | `problem_code` | Full statement as Markdown: limits, I/O files, description, subtasks, samples, image links |
| `vnoi_list_problems` | `contest_id` | Problems in a contest: code, name, time limit, memory limit, points |
| `vnoi_search_problems` | `query`, `page` | Problems matching a name or code |
| `vnoi_submit` | `problem_code`, `file_path` **or** `code`, `language`, `wait_seconds` | Submits, waits up to `wait_seconds` (default 45), returns the result |
| `vnoi_get_result` | `submission_id`, `full`, `test`, `wait_seconds` | Result of an existing submission, or details of one test (`"7"`, or `"2.7"` = batch 2, test 7). Partial results while still judging |
| `vnoi_get_source` | `submission_id` | Source code of a submission |
| `vnoi_my_submissions` | `problem_code`, `status`, `language`, `page`, `limit` | Your submissions, newest first |
| `vnoi_abort_submission` | `submission_id` | Stops one of your submissions that is still being judged |
| `vnoi_problem_submissions` | `problem_code`, `status`, `language`, `page`, `limit` | Everyone's submissions to a problem |
| `vnoi_get_editorial` | `problem_code` | The editorial. Never submit code copied from it: VNOI may ban you |
| `vnoi_join_contest` | `contest_id` | Joins a contest: virtually if finished, as a spectator if you are its author/tester ([details](#contests)) |
| `vnoi_leave_contest` | – | Leaves the current contest |
| `vnoi_compare_submissions` | `correct_ids`, `wrong_ids` | **For setters:** which batches catch which wrong solutions |
| `vnoi_verify_solutions` | `manifest_path`, `rerun`, `wait_seconds` | **For setters:** submits a whole set of solutions and checks the expected verdicts |
| `vnoi_rejudge_submission` | `submission_id` | **For setters:** rejudges one submission |
| `vnoi_download_package` | `problem_code`, `save_dir` | **For setters:** saves the tests, checker and statement as a `.zip` |
| `vnoi_check_login` | – | Whether the cookie still works, and for which account |

Public problems, contests and search work without a cookie. Everything else needs one.

Example `vnoi_submit` output (runs of 3+ accepted tests are merged; use `full` to list them all):

```
Submission 1234567: WA | 25/50 điểm | sai đầu tiên: batch 2, test 2 (WA)
abc | C++17 | Dec. 24, 2026, 5:34 p.m.
Batch #1 (25/25 điểm)
  Test 1-14: AC | tối đa 0.010s | tối đa 680.00 KB
Batch #2 (0/25 điểm)
  Test 1: AC | 0.009s | 660.00 KB
  Test 2: WA | 0.009s | 660.00 KB
```

If your account may view the test data, the first failing test also shows its input, answer and output. Judge feedback is always included when VNOI shows it, and compiler warnings are added when the verdict is not AC.

### Finding weak tests

List your solutions and the verdicts you expect in a file such as `solutions.toml`:

```toml
problem = "abc"

[solutions]
"std.cpp"    = "AC"
"brute.cpp"  = {B1 = "AC", B2 = "TLE"}                       # per batch
"greedy.cpp" = "!AC"                                         # any wrong verdict
"slow.py"    = {expect = ["TLE", "MLE"], language = "pypy3"}
```

`vnoi_verify_solutions` submits them one at a time (VNOJ limits how many can wait at once), then reports every mismatch and a comparison table. Progress is saved in `solutions.state.json`, so an interrupted run continues without submitting twice. After changing the tests, run it again with `rerun`.

```
| Submission | Loại | Verdict | B1 | B2 | Test sai | Chậm nhất |
|---|---|---|---|---|---|---|
| 101 | đúng | AC | AC | AC | 0/20 | 0.812s |
| 102 | sai | TLE | AC | TLE | 9/20 | >TL |
| 103 | sai | AC | AC | AC | 0/20 | 0.310s |

⚠ Lời giải sai 103 vẫn AC: cần thêm test để loại nó.
```

### Prompts

Clients that support MCP prompts also get `giai_bai` (solve a problem) and `kiem_tra_de` (review a problem as a tester).

<details>
<summary>Languages (<code>language</code>)</summary>

Use a short name (`cpp17`, `cpp20`, `cpp23`, `c`, `python3`, `pypy3`, `java`, `rust`), the name shown on VNOI, or its ID. Leave it empty to guess from the file extension (`cpp17` when submitting with `code`).

| Language | ID | | Language | ID |
|---|---|---|---|---|
| **C++17** (default) | `4` | | Python 3 | `9` |
| C++20 | `14` | | PyPy 3 | `17` |
| C++23 | `23` | | Java 25 | `18` |
| C | `5` | | Rust | `22` |

</details>

## 🚀 Quick start

**Requirements:** Python 3.12+ and [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
git clone https://github.com/RMQuan/vnoi-mcp.git
cd vnoi-mcp
uv sync
cp .env.example .env
```

### 1. Get your session cookie

1. Log in to [oj.vnoi.info](https://oj.vnoi.info) in your browser.
2. Open DevTools (`Cmd + Option + I` / `F12`) → **Application** → **Cookies** → `https://oj.vnoi.info`.
3. Copy the value of `sessionid` into `.env`:

```env
VNOI_SESSION=paste_your_sessionid_here
```

> [!WARNING]
> `sessionid` grants **full access to your VNOI account**, just like a password. Never share or commit it. `.env` is already in `.gitignore`.

### 2. Test it

```bash
uv run mcp dev server.py
```

The MCP Inspector opens in your browser → **Connect** → **Tools** → try `vnoi_get_problem` with `problem_code = post`.

### 3. Connect a client

**Without cloning** (any client, using `uvx`):

```json
{
  "mcpServers": {
    "vnoi": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/RMQuan/vnoi-mcp", "vnoi-mcp"],
      "env": { "VNOI_SESSION": "paste_your_sessionid_here" }
    }
  }
}
```

The two setups below use your local clone and its `.env`.

**Claude Code**

```bash
claude mcp add vnoi -- uv --directory /path/to/vnoi-mcp run server.py
```

**LM Studio / Cursor / Claude Desktop** (`mcp.json`)

```json
{
  "mcpServers": {
    "vnoi": {
      "command": "uv",
      "args": ["--directory", "/path/to/vnoi-mcp", "run", "server.py"]
    }
  }
}
```

> [!TIP]
> If a macOS app can't find `uv`, replace `"uv"` with its full path from `which uv` (e.g. `/opt/homebrew/bin/uv`).

### Contests

The tool only blocks you while you are **officially competing** in a contest that has not ended:

| Your account is… | Submit, leave | Join |
|---|---|---|
| in no contest, or in a virtual one | ✅ | ✅ (finished contests, virtually) |
| spectating as the contest's author/tester | ✅ | ✅ |
| competing in a running contest | ❌ unless listed in `VNOI_ALLOW_CONTEST` | ❌ unless listed in `VNOI_ALLOW_CONTEST` |

To test a running contest with an ordinary account, add `VNOI_ALLOW_CONTEST=<contest code>` to `.env`.

### Optional settings

Set these in `.env` or in the client's `env` block. `.env` is re-read on every call, so no restart is needed.

| Variable | Effect |
|---|---|
| `VNOI_ALLOW_CONTEST` | Comma-separated codes of running contests where the tool may join, submit and leave (`*` = all) |
| `VNOI_SUBMIT_DIR` | Only allow `file_path` inside this folder |

## ⚙️ How it works

VNOJ (a fork of [DMOJ](https://github.com/DMOJ/online-judge)) has no submission API, so the server **acts like a browser**:

```
GET  /problem/<code>/submit  → grab csrfmiddlewaretoken (HTML) + csrftoken cookie
POST /problem/<code>/submit  → source, language, token → 302 → /submission/<id>
GET  /submission/<id>        → poll until grading ends, then parse the results table
```

| File | Role |
|---|---|
| `server.py` | Declares the MCP tools and prompts, turns errors into readable messages for the model |
| `vnoi_session.py` | Settings, logged-in session, timeouts, expired-cookie detection |
| `vnoi_read_problem.py` | Contest problem lists and search |
| `vnoi_read_statement.py` | Converts statements and editorials to Markdown |
| `vnoi_submit.py` | Submits, recovers the ID if the connection drops, aborts |
| `vnoi_contest.py` | Blocks submitting while competing, joins and leaves contests |
| `vnoi_result.py` | Waits for judging, parses and summarises results |
| `vnoi_history.py` | Submission lists and source code |
| `vnoi_compare.py` | Compares several submissions of one problem |
| `vnoi_verify.py` | Submits a set of solutions and checks the expected verdicts |
| `vnoi_setter.py` | Rejudges, downloads the test package |

### Tests

```bash
uv run pytest
```

Tests never touch the network. They use trimmed copies of public VNOI pages (`tests/fixtures`) and submission pages rebuilt from [VNOJ's templates](https://github.com/VNOI-Admin/OJ) (`tests/pages.py`).

## 🩺 Troubleshooting

| Error | Fix |
|---|---|
| `Chưa có VNOI_SESSION trong .env` (no session cookie) | Create `.env` and fill in your cookie (step 1) |
| `Chưa đăng nhập hoặc cookie hết hạn` (cookie expired) | Log in again in your browser and copy the new `sessionid` |
| `Không thấy danh sách bài của contest…` (contest problems not found) | Make sure the contest has started and you have **joined** it |
| `ĐÃ CHẶN, chưa nộp…` (blocked) | You are competing in a contest that is still running, see [Contests](#contests) |
| `VẪN ĐANG CHẤM` (still judging) | Call `vnoi_get_result` with that ID a bit later. Don't resubmit |
| `KHÔNG RÕ bài đã được nộp hay chưa` (unknown) | The connection dropped while submitting. Check `vnoi_my_submissions` before resubmitting |
| `VNOI từ chối bài nộp (HTTP 403)` (rejected) | The language may not be allowed, or Cloudflare blocked the request; retry later |

## 🔒 Limitations

The server acts **as your VNOI account**, so it can only see and do what you can in your browser:

- **Joining:** contests that need an access code or terms agreement must be joined in the browser.
- **Contests:** you must have **joined** a contest before `vnoi_list_problems` and `vnoi_get_problem` can read its problems. Contests that haven't started, or whose problems are hidden from you, return an error.
- **Hidden / private problems:** only accessible if your account has author, tester, or curator permissions on them.
- **Submissions:** subject to the same rules as manual submissions: per-problem submission limits, allowed languages, and the contest's time window.
- **Results:** `vnoi_get_result` can only read submissions your account is allowed to view.
- **Session lifetime:** the cookie expires when you log out or after a period of inactivity; you'll need to refresh `VNOI_SESSION` then.
- **One account:** the server uses a single cookie from `.env`; there is no multi-account support.
- **No official API:** results come from parsing VNOJ's HTML. Compile-error output and unusual verdict layouts are handled on a best-effort basis.

## ⚠️ Use responsibly

- **Do not use this in live rated contests.** Letting an AI solve problems for you is cheating and violates VNOI's rules. `vnoi_submit` refuses while you are officially competing; only override this for practice contests or contests you are testing.
- Intended for practice, virtual contests, and **testing problem sets as a setter**.
- Don't spam submissions: VNOI's judges are a shared community resource.
- The tool parses HTML, so it may break if VNOI changes its layout. Please open an issue if it does.

## 📄 License

[MIT](LICENSE) © 2026 RMQuan. Provided "as is", without warranty of any kind; use at your own risk.

---

<div align="center">
Made with ☕ by <a href="https://github.com/RMQuan">RMQuan</a>
</div>
