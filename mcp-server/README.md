# Quorvid MCP server

Lets an AI assistant (Claude Desktop, Claude Code, or any app that supports MCP connectors) use a Quorvid account:
make videos, shorts, audio, images and thumbnails by asking. It is one file, [quorvid_mcp.py](quorvid_mcp.py), a thin
client of the Quorvid HTTP API. Users download the copy served at `https://quorvid.com/downloads/quorvid_mcp.py`
(`website-tools/build.py` copies this file there on every build).

## How it fits together

```
Claude  <--MCP over stdio-->  quorvid_mcp.py  <--HTTPS + "Authorization: Bearer qv_..."-->  Quorvid backend
```

* **API keys** live in the backend (`api_keys` table, `routers/api_keys.py`). Only a SHA-256 hash is stored; the key is
  shown once. Keys are created and managed in the app (Connect to Claude) with a real browser sign-in, never with a key.
* **What a key may do** is an allowlist in `backend/app/services/auth.py` (`_API_KEY_RULES`): creating and reading
  videos/images/audio/shorts/translations, price quotes, balance and voices. Not allowed: buying credits, refunds,
  deleting, voice cloning, the admin area, managing keys.
* **Spending limit.** Each key has a daily credit limit (default 50). It is enforced in `check_and_deduct_credits`
  using the jobs the key started (`api_key_id` on each job), so credits refunded for failed jobs free the limit again.
  Work covered by the free daily credits doesn't count against it.
* **Pricing** is the same as the app (`/api/billing/quote` is what the quote tools call).

## Tools

| Tool | What it does |
|---|---|
| `check_account` | email, credit balance, free daily credits left |
| `price_list` | what each action costs |
| `list_voices` | standard voices for a language (`ur`, `hi`, `ar`, `en`, ...) |
| `quote_video` | price a video without making it |
| `create_video` | make a video from a topic or script (`max_credits` refuses pricier requests) |
| `get_video` | status / download link; `wait_seconds` (max 50) waits for the render |
| `list_videos` | recent videos |
| `create_audio`, `get_audio` | narration MP3 |
| `generate_image`, `get_image` | AI image |
| `make_shorts` | cut a finished video into 1-10 vertical Shorts |
| `translate_video` | dub a finished video into another language |
| `make_thumbnail` | thumbnail from the best frame (free) or an AI background |

## Run it

```
pip install mcp httpx
QUORVID_API_KEY=qv_... QUORVID_API_URL=https://app.quorvid.com python quorvid_mcp.py --check   # prints the account
```

Claude Desktop (`Settings -> Developer -> Edit Config`):

```json
{
  "mcpServers": {
    "quorvid": {
      "command": "python",
      "args": ["C:\\path\\to\\quorvid_mcp.py"],
      "env": { "QUORVID_API_KEY": "qv_...", "QUORVID_API_URL": "https://app.quorvid.com" }
    }
  }
}
```

Claude Code:

```
claude mcp add quorvid --env QUORVID_API_KEY=qv_... --env QUORVID_API_URL=https://app.quorvid.com -- python /path/to/quorvid_mcp.py
```

Works with `mcp` 1.x and 2.x (it imports whichever server class exists).

## Tests

`test_apikeys.py` (keys, permissions, limits) and `test_mcp.py` (real MCP protocol over stdio against a throwaway live
backend) were run with the project venv; see TODO.md for the date. Run `test_mcp.py` after any change to the tools.

## Not built yet

A hosted connector that users add inside Claude with a sign-in button (a remote MCP server with OAuth) and a
published package (`pip install quorvid-mcp` / `uvx`). Both need the app to be deployed first.

Claude is a product of Anthropic. Quorvid is independent and is not affiliated with or endorsed by Anthropic.
