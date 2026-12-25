# Contributing

Thanks for helping out. Bug reports, fixes and ideas are all welcome.

## Reporting a problem

[Open an issue](https://github.com/RMQuan/vnoi-mcp/issues) with the tool you used, the problem or contest code, and the message you got.

> [!WARNING]
> Never include your `sessionid` cookie, `.env` or `session.json`. They give full access to your VNOI account.

## Running it locally

```bash
git clone https://github.com/RMQuan/vnoi-mcp
cd vnoi-mcp
uv run pytest               # offline: no cookie or network needed
uv run mcp dev server.py    # try the tools in MCP Inspector
```

One more test logs in to a fake VNOI on your machine with a real, hidden browser. It is skipped unless you ask for it:

```bash
VNOI_TEST_REAL_BROWSER=1 uv run pytest tests/test_real_browser.py
```

GitHub Actions runs both on Linux, macOS and Windows for every pull request.

## Where things are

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

## Changing a parser

The parsers are tested with trimmed copies of public VNOI pages in `tests/fixtures`, and with pages built from [VNOJ's templates](https://github.com/VNOI-Admin/OJ/tree/master/templates) in `tests/pages.py`. When a page changes, update its fixture first, then the parser.

Be careful when testing against the live site: every submission is real, and judging capacity is shared.
