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

The code is in `vnoi_mcp/`, grouped by what you do on VNOI. Tests are in `tests/`, one file per module or feature.

| Path | Role |
|---|---|
| `server.py` | MCP tools, prompts and the command line |
| `account/` | Logging in: finding the default browser, the login window, the page for pasting a cookie |
| `problems/` | Search, statements, samples and drawings. `page.py` holds what they share |
| `pdf/` | PDF statements: `layout.py` rebuilds lines and tables, `statement.py` picks out the problem and its samples, `render.py` draws pages |
| `contests/` | Contest lists, contest rules with joining and leaving, rankings |
| `submissions/` | Submitting, results and submission lists |
| `setters/` | Comparing and verifying solutions |
| `session.py` | Settings, saved login, requests and error messages |
| `filters.py`, `markdown.py` | Shared by the lists and by everything that shows a statement |

Imports go one way: `setters` → `submissions`, `problems` → `contests` → the shared files. Keep it that way to avoid import cycles.

The `server.py` at the root only starts the package. Existing setups run it with `uv run server.py`, so keep it.

## Changing a parser

The parsers are tested with trimmed copies of public VNOI pages in `tests/fixtures`, and with pages built from [VNOJ's templates](https://github.com/VNOI-Admin/OJ/tree/master/templates) in `tests/pages.py`. When a page changes, update its fixture first, then the parser.

Be careful when testing against the live site: every submission is real, and judging capacity is shared.

`uv run python scripts/live_check.py` reads about a dozen public VNOI pages without logging in, and tells you which parsers no longer work. Run it before a release, from your own computer: VNOI's Cloudflare blocks GitHub's machines, so it can't run in GitHub Actions.

## Releasing

1. Change `__version__` in `vnoi_mcp/__init__.py`, run `uv lock`, and merge.
2. Tag that commit with the same version and push the tag:

   ```bash
   git tag v0.2.0
   git push origin v0.2.0
   ```

GitHub then runs the tests, publishes the package to PyPI and creates the release. PyPI trusts the `publish.yml` workflow of this repository directly ([Trusted Publishing](https://docs.pypi.org/trusted-publishers/)), so there is no token to store.
