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

The code is in `vnoi_mcp/`.

| File | Role |
|---|---|
| `server.py` | MCP tools and prompts |
| `login.py`, `login_page.py` | Logging in through the default browser |
| `session.py` | Settings, saved login, requests and error messages |
| `read_problem.py`, `read_statement.py` | Problem and contest lists, statements, their drawings and editorials |
| `pdf.py`, `pdf_view.py` | Text, formulas and samples from PDF statements; pages as images |
| `submit.py`, `result.py`, `history.py` | Submitting, results and submission lists |
| `contest.py`, `ranking.py` | Contest rules, joining and leaving; rankings |
| `compare.py`, `verify.py` | Setter tools |

The `server.py` at the root only starts the package. Existing setups run it with `uv run server.py`, so keep it.

## Changing a parser

The parsers are tested with trimmed copies of public VNOI pages in `tests/fixtures`, and with pages built from [VNOJ's templates](https://github.com/VNOI-Admin/OJ/tree/master/templates) in `tests/pages.py`. When a page changes, update its fixture first, then the parser.

Be careful when testing against the live site: every submission is real, and judging capacity is shared.

`uv run python tests/live_check.py` reads about a dozen public VNOI pages without logging in, and tells you which parsers no longer work. GitHub runs it every Monday and opens an issue when something breaks.

## Releasing

1. Change `__version__` in `vnoi_mcp/__init__.py`, run `uv lock`, and merge.
2. Tag that commit with the same version and push the tag:

   ```bash
   git tag v0.2.0
   git push origin v0.2.0
   ```

GitHub then runs the tests, publishes the package to PyPI and creates the release. PyPI trusts the `publish.yml` workflow of this repository directly ([Trusted Publishing](https://docs.pypi.org/trusted-publishers/)), so there is no token to store.
