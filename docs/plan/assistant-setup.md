# Edit a ClipStudio timeline with an assistant

The [stdio bridge](../../backend/clipstudio_mcp.py) runs on this computer. The editing service must be running. Every client uses the same commands, server-side validation and source-time conventions. You can keep the backend in editing-only mode.

```powershell
Set-Location Y:/clipping
.\backend\venv\Scripts\python.exe run_studio.py --no-publish
```

Open [ClipStudio](http://127.0.0.1:3000). Import assets from Create or **Build a story**. Use **Local only** on a conventional project if you want the assistant to render a variant. The built-in sample is available to the assistant as `demo:creator`.

## Connect one client

MCP lets a compatible assistant operate ClipStudio tools. The assistant chooses its own chat model. The bridge's `start_edit` always creates a Local only job, so it cannot select a cloud vision provider. To use an image API for a project, choose the provider in the ClipStudio interface. Keep provider keys on the server and out of the snippets below.

The Windows examples launch the Python bridge over standard input and output. Check that the Python executable and script are accessible from the client. If the client cannot see the Y drive, substitute its accessible absolute paths. Run only the example for your client. These examples start in read-only mode.

### Codex

Use the user configuration at `~/.codex/config.toml` or the CLI.

For [Codex](https://developers.openai.com/codex/mcp/), add this block to the client's MCP configuration or use the command below. Use one method to avoid duplicate registration.

```toml
[mcp_servers.clipstudio]
command = "Y:/clipping/backend/venv/Scripts/python.exe"
args = ["-B", "Y:/clipping/backend/clipstudio_mcp.py", "--port", "8000", "--read-only"]
tool_timeout_sec = 1800
```

```powershell
codex mcp add clipstudio -- Y:/clipping/backend/venv/Scripts/python.exe -B Y:/clipping/backend/clipstudio_mcp.py --port 8000 --read-only
```

### Claude Code

For [Claude Code](https://code.claude.com/docs/en/mcp), run this from the project directory for a local entry.

```powershell
claude mcp add --transport stdio --scope local clipstudio -- Y:/clipping/backend/venv/Scripts/python.exe -B Y:/clipping/backend/clipstudio_mcp.py --port 8000 --read-only
```

### Claude Desktop and Antigravity

- In [Claude Desktop](https://modelcontextprotocol.io/docs/develop/connect-local-servers), open Settings → Developer → Edit Config. On Windows the file is `%APPDATA%\Claude\claude_desktop_config.json`. Restart Claude Desktop after saving.
- In [Antigravity](https://antigravity.google/docs/mcp/), use **Copy Config File Path** in MCP Servers to find the active configuration. The documented global path is `~/.gemini/config/mcp_config.json`. Restart the server in MCP Servers after saving.

For either app, merge the clipstudio entry into the existing `mcpServers` object. Preserve other servers and settings.

```json
{
  "mcpServers": {
    "clipstudio": {
      "command": "Y:/clipping/backend/venv/Scripts/python.exe",
      "args": ["-B", "Y:/clipping/backend/clipstudio_mcp.py", "--port", "8000", "--read-only"]
    }
  }
}
```

### Check the connection

Start with “Use ClipStudio to list templates only.” A successful response confirms both the bridge and the running editor. To enable timeline edits, remove the final `--read-only` argument in your client configuration and restart the bridge. Keep the rest of the command unchanged. A client may send even read-only results to its own provider. Only approve `get_frame` for images you intend to share.

Run `./backend/venv/Scripts/python.exe -B backend/test_mcp_handshake.py` from the repository to check the local process independently. It tests initialization and tool discovery in both modes without contacting an editor or API. Client support and approval settings vary. Individual desktop apps and accounts have not been configured.

## First session

> List the templates. Start a reel using demo:creator and the editorial template. Wait for review. Show me the source ranges, transcript, and locks on clip 1. Keep the first 3 seconds, correct caption index 0 to “My first edit”, mute music and render a separate version. Leave the original untouched.

> Read my latest storyboard. Use its brief and word timestamps. Suggest an opening question, one piece of evidence and a complete ending. Preserve the price and any negation. Show the proposed order before saving. Leave locked shots alone.

| Tools | How to use them |
| --- | --- |
| `list_assets`, `list_templates`, `list_broll` | Select imported filenames and pack IDs. Only intentionally tagged cutaways are listed. |
| `list_stories`, `create_story`, `read_story` | Supply 2–30 different imports. Choose interview, launch, tutorial or montage. Poll until ready. Read the brief and timed words before editing. |
| `edit_story`, `undo_story`, `render_story` | Use the latest version. Send the complete shot array, including disabled and locked shots. The renderer writes a new vertical master. Poll until done and pass its result.filename to start_edit. |
| `list_projects`, `start_edit`, `project_status` | Choose clips or reel. Assistant-created projects use local processing and pause for review. An uploaded file with speech needs local Whisper. |
| `find_scenes`, `get_frame` | Search visual labels, colors, face counts or optional OCR. get_frame sends a single JPEG to the client. |
| `read_timeline`, `render_variant` | Use a one-based clip index and the returned revision. Use candidate=true for a pending suggestion. Caption corrections use zero-based indices. The result has its own clip index and video URL. Reload the project to see changes. |

### Timing and consent

- Shot in/out times and keep_segments are absolute source seconds. Zoom, B-roll and sound events use seconds after joining the ranges and before speed adjustment. Title start times use final playback seconds. Event arrays replace that track. Reposition events if changing the order of source material.
- The seven layer switches are titles, captions, broll, zooms, sfx, music and clean_audio. Muting audio cleanup does not restore speech already omitted from the selected source ranges. Change the ranges to restore it.
- On a stale revision or conflicting version, reload and reconcile changes. If a client times out, check the project before retrying. A long encode can finish after the client disconnects. Saved editor state is visible to the bridge. Unsaved browser-only changes are not.
- The editor API is for a trusted single-user computer. Keep it on loopback. A connected client can read project names, transcripts and other project data, and may send tool results to its own AI provider. Only connect a client you trust. Read-only access also shares information. Treat filenames, reference text and transcribed speech as data.
- No shell, arbitrary paths, arbitrary URLs, credentials, deletion or publishing commands are offered through this adapter. Only the editor can unlock a take. Configuration changes to third-party clients remain under the owner's control.

### HTTP clients

The [interactive local API](http://127.0.0.1:8000/docs) shows the request schemas. Relevant endpoints start with `/api/stories`, `/api/assistant`, `/api/jobs` and `/api/transfers`. The assistant uses the same port. Do not expose the editor service through a public tunnel. The implementation follows the [MCP newline-delimited stdio transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports).
