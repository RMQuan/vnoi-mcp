<div align="center">

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
  <img alt="vnoi-mcp" src="docs/assets/logo-light.svg" height="64">
</picture>
</p>

**Solve, submit and debug [VNOI Online Judge](https://oj.vnoi.info) problems from your AI assistant.**

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776ab?style=flat-square&labelColor=24292f&logo=python&logoColor=white)](pyproject.toml) [![Runs on macOS, Linux and Windows](https://img.shields.io/badge/runs_on-macOS_%C2%B7_Linux_%C2%B7_Windows-2da44e?style=flat-square&labelColor=24292f&logo=gnometerminal&logoColor=white)](#quick-start) [![Model Context Protocol](https://img.shields.io/badge/MCP-server-6e40c9?style=flat-square&labelColor=24292f&logo=modelcontextprotocol&logoColor=white)](https://modelcontextprotocol.io) [![License: MIT](https://img.shields.io/badge/license-MIT-bf5700?style=flat-square&labelColor=24292f&logo=opensourceinitiative&logoColor=white)](LICENSE)

**English** | [Tiếng Việt](README.vi.md)

[Quick start](#quick-start) · [Tools](#tools) · [Contest rules](#contest-rules) · [Documentation](#documentation) · [Contributing](CONTRIBUTING.md)

<br>

<img alt="An assistant submits a solution, reads which test failed, fixes an integer overflow and gets accepted" src="docs/assets/demo.svg" width="800">

</div>

<br>

`vnoi-mcp` is a [Model Context Protocol](https://modelcontextprotocol.io) server that connects Claude, Codex, Cursor, VS Code and other AI clients to VNOI. Your assistant can read a problem, submit your code and tell you which test broke it, without you leaving the editor.

## Highlights

- **Statements an AI can actually read.** Clean Markdown with formulas, limits and samples, even when the problem is [only a PDF](docs/tools.md#pdf-statements). Drawings are shown as images.
- **Verdicts worth acting on.** See the first failing test, points per batch and judge feedback instead of a bare `WA`.
- **Practice with a plan.** Search by topic, source and points, and skip what you have already solved.
- **Contests and rankings.** Join a past contest virtually and see [where you would stand at this very minute](docs/tools.md#rankings), or follow a contest that is running now.
- **Tests for your tests.** Problem setters can check that [every wrong solution is really rejected](docs/problem-setters.md).
- **Careful with your account.** The assistant never sees your password or cookie, and a dropped connection never turns into a blind resubmission.

Works on macOS, Linux and Windows.

## Quick start

### 1. Install

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), which takes care of Python and every dependency.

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
<summary><b>Claude Desktop, Cursor, LM Studio and other clients</b></summary>

Add this to the client's MCP configuration. In Claude Desktop, open it from **Settings → Developer → Edit Config**.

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

</details>

<details>
<summary><b>VS Code</b></summary>

```bash
code --add-mcp '{"name":"vnoi","command":"uvx","args":["--from","git+https://github.com/RMQuan/vnoi-mcp","vnoi-mcp"]}'
```

</details>

### 2. Log in

Ask your assistant to **log in to VNOI**. A browser window opens, you sign in, and the assistant gets back only your username. Reading public problems works without this step.

Using Firefox or Safari, or a computer without a screen? See [Logging in](docs/configuration.md#logging-in).

### 3. Try it

```text
Read vnoicup25_r1_a and explain what makes it tricky.
```

```text
Find convex hull problems under 1 point that have an editorial and that I haven't solved yet.
```

```text
Why did my last submission to post fail? Get the source and fix it.
```

> [!NOTE]
> The tool's own messages are in Vietnamese. Assistants handle that fine, whichever language you chat in.

## Tools

| To | Use |
|---|---|
| **Find** | `vnoi_search_problems` · `vnoi_list_contests` · `vnoi_list_problems` |
| **Read** | `vnoi_get_problem` · `vnoi_get_samples` · `vnoi_view_images` · `vnoi_get_editorial` |
| **Submit** | `vnoi_submit` · `vnoi_get_result` · `vnoi_abort_submission` |
| **Review** | `vnoi_my_submissions` · `vnoi_problem_submissions` · `vnoi_get_source` |
| **Compete** | `vnoi_join_contest` · `vnoi_leave_contest` · `vnoi_get_ranking` |
| **Check a test set** | `vnoi_preview_solutions` · `vnoi_verify_solutions` · `vnoi_compare_submissions` |
| **Log in** | `vnoi_login` · `vnoi_check_login` |

The [tool reference](docs/tools.md) describes each one, with the languages you can submit in and how to read a result.

## Contest rules

> [!IMPORTANT]
> **Don't use AI to solve problems in a contest you are competing in.** It is cheating. The tool blocks the obvious cases, but the responsibility is yours.

| Your situation | Join, submit, leave |
|---|---|
| Practising, or in a virtual contest | Allowed |
| Author or tester, spectating a running contest | Allowed; these submissions are not ranked |
| Officially competing in a running contest | **Blocked** unless you [allow that contest](docs/configuration.md#allowing-a-running-contest) |

VNOI also treats submitting an official solution before solving the problem yourself as a bannable offence. The tool repeats this warning when it applies.

## Security

- **Your login stays on your computer.** The login window uses a temporary browser profile, and only the VNOI cookie is kept, in a file that only your user account can read.
- **Your cookie only goes to `https://oj.vnoi.info`.** Redirects elsewhere are not followed, and error messages never include it.
- **Only source files can be submitted**, so a stray path can't upload your `.env` or SSH keys.
- **No blind resubmissions.** If a reply is lost, the tool looks for your code in your history. If it can't tell, it says so.
- **Content from VNOI is treated as data.** The assistant is told not to follow instructions hidden in a statement.

## Documentation

| Guide | What's inside |
|---|---|
| [Tool reference](docs/tools.md) | Every tool, result format, languages, PDF statements, prompts |
| [For problem setters](docs/problem-setters.md) | Check a test set against correct and wrong solutions |
| [Configuration](docs/configuration.md) | Logging in, settings, running contests, updating |
| [Troubleshooting](docs/troubleshooting.md) | What each message means, and known limitations |

## Contributing

Bug reports and pull requests are welcome. VNOI has no public API for this, so the tool reads its web pages: if a redesign breaks something, please [open an issue](https://github.com/RMQuan/vnoi-mcp/issues). [CONTRIBUTING.md](CONTRIBUTING.md) explains how to run the tests and where things are.

## Acknowledgements

Thanks to [VNOI](https://vnoi.info) for the judge and its problems, and to [VNOJ](https://github.com/VNOI-Admin/OJ), the open-source software behind it. This is an independent project, not an official VNOI product.

## License

[MIT](LICENSE) © 2026 RMQuan
