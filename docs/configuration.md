# Configuration

[← Back to the README](../README.md)

## Logging in

Ask your assistant to *"log in to VNOI"*. It opens your default browser, and what happens next depends on which one that is:

| Default browser | What you do |
|---|---|
| Chrome, Edge, Brave, Vivaldi, Chromium, or Cốc Cốc on Windows | Log in to VNOI in the separate window that opens. That's all |
| Firefox, Safari, Arc, Dia and others | Follow the page that opens: copy one cookie from VNOI and paste it there. If you also have a browser from the first row, the page offers its window instead |

The separate window starts signed out, because it doesn't touch your normal browser profile. To confirm that it worked, ask your assistant to *"check my VNOI login"*: it should answer with your username.

If Google refuses to sign you in there, or the computer has no screen, log in from a terminal instead.

### Logging in from a terminal

```bash
uvx --from git+https://github.com/RMQuan/vnoi-mcp vnoi-mcp login --paste
```

It asks for your `sessionid` cookie, which stays hidden while you paste it. To find it, log in to [oj.vnoi.info](https://oj.vnoi.info), open DevTools (`F12`, or `Cmd + Option + I` on macOS) → **Application** (**Storage** in Firefox and Safari) → **Cookies** → `https://oj.vnoi.info`.

> [!WARNING]
> This cookie gives **full access to your VNOI account**, like a password. Don't share it, commit it, or paste it into a chat.

Without `--paste`, the same command opens your default browser as described above.

### Logging out

```bash
uvx --from git+https://github.com/RMQuan/vnoi-mcp vnoi-mcp logout
```

This removes the saved login from your computer. The login is kept in `~/.config/vnoi-mcp/session.json`.

## Settings

Put these in the `env` block of your client's configuration, or in `.env` if you run a local clone. Changes to `.env` apply immediately, without a restart.

| Variable | Purpose |
|---|---|
| `VNOI_SESSION` | A `sessionid` cookie, if you prefer to configure it yourself. A later login through `vnoi_login` replaces it until you change this value |
| `VNOI_BROWSER` | Full path of a Chromium-based browser to use for the login window, instead of your default browser. It must support `--user-data-dir` |
| `VNOI_ALLOW_CONTEST` | Codes of running contests where the tool may act, separated by commas (`*` for all) |
| `VNOI_SUBMIT_DIR` | If set, only files inside this folder can be submitted |

For example, in a JSON configuration:

```json
{
  "mcpServers": {
    "vnoi": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/RMQuan/vnoi-mcp", "vnoi-mcp"],
      "env": { "VNOI_SUBMIT_DIR": "/Users/me/contests" }
    }
  }
}
```

## Allowing a running contest

The tool refuses to join, submit to or leave a running contest that you compete in officially. Sometimes that is too strict: you are testing a contest with an ordinary account, or it is a long-running practice set. In that case, allow it by its code:

```env
VNOI_ALLOW_CONTEST=my_contest
```

> [!WARNING]
> Joining a running contest this way is an official participation and may affect your rating. The tool also stops reminding you about the [contest rules](../README.md#contest-rules) there.

## Updating

`uvx` looks for the latest version on GitHub every time it starts, so restarting your client is enough. To stay on one version, add a commit to the address:

```text
git+https://github.com/RMQuan/vnoi-mcp@<commit>
```
