"""Local MCP setup. Never write client configs or pass keys to assistants."""
import json
from pathlib import Path
import subprocess
import sys

from app.config import settings
from clipstudio_mcp import TOOLS

_SCRIPT = Path(__file__).resolve().parents[1] / "clipstudio_mcp.py"
_PROTOCOL = "2025-06-18"


def _command(read_only):
    # Resolving a symlink here can silently switch out of the running venv.
    args = [Path(sys.executable).absolute().as_posix(), "-B", _SCRIPT.as_posix(),
            "--port", str(settings.PORT)]
    if read_only:
        args.append("--read-only")
    return args


def _snippet(client, read_only):
    command, *args = _command(read_only)
    if client == "codex":
        return ("[mcp_servers.clipstudio]\n"
                f"command = {json.dumps(command, ensure_ascii=False)}\n"
                f"args = {json.dumps(args, ensure_ascii=False)}\n"
                "tool_timeout_sec = 1800")
    config = {"command": command, "args": args}
    if client == "claude-code":
        config["type"] = "stdio"
    if client == "gemini":
        config["timeout"] = 1800000
    return json.dumps({"mcpServers": {"clipstudio": config}}, indent=2, ensure_ascii=False)


def assistants():
    clients = [
        ("claude-desktop", "Claude Desktop",
         "In Settings → Developer → Edit Config, merge clipstudio into mcpServers. Save and restart Claude Desktop."),
        ("claude-code", "Claude Code",
         "Merge clipstudio into mcpServers in the project's .mcp.json. Keep these machine paths private. Restart Claude Code and approve the server in /mcp."),
        ("codex", "Codex",
         "Add or replace the clipstudio table in ~/.codex/config.toml. Restart Codex and check MCP settings."),
        ("antigravity", "Antigravity",
         "In MCP Servers, choose Copy Config File Path. Merge clipstudio into mcpServers in that file, then restart the server."),
        ("gemini", "Gemini CLI",
         "Merge clipstudio into mcpServers in ~/.gemini/settings.json. Restart Gemini CLI and check /mcp."),
    ]
    return [dict(id=client, name=name, steps=steps, read=_snippet(client, True),
                 edit=_snippet(client, False)) for client, name, steps in clients]


def tools():
    return list(TOOLS)


def _probe(read_only):
    messages = [
        dict(id=1, method="initialize",
             params=dict(protocolVersion=_PROTOCOL, capabilities={},
                         clientInfo=dict(name="clipstudio-dashboard", version="1"))),
        dict(method="notifications/initialized"),
        dict(id=2, method="tools/list"),
    ]
    payload = "".join(json.dumps(dict(jsonrpc="2.0", **m))+"\n" for m in messages)
    result = subprocess.run(_command(read_only), input=payload, capture_output=True,
                            encoding="utf8", timeout=10, check=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    init, listing = [json.loads(line) for line in result.stdout.splitlines()]
    if any(r["jsonrpc"] != "2.0" or r["id"] != n for n,r in enumerate((init, listing),1)):
        raise ValueError
    hello = init["result"]
    if (hello["protocolVersion"] != _PROTOCOL or hello["serverInfo"]["name"] != "clipstudio"
            or "tools" not in hello["capabilities"]):
        raise ValueError
    entries = listing["result"]["tools"]
    expected = {name: method == "GET" for name, (_,method,_) in TOOLS.items()
                if not read_only or method == "GET"}
    if not expected or len(entries) != len(expected) or {t["name"] for t in entries} != set(expected):
        raise ValueError
    for entry in entries:
        if entry["annotations"]["readOnlyHint"] is not expected[entry["name"]]:
            raise ValueError
    return len(entries)


def check():
    try:
        count = _probe(True)
        total = _probe(False)
        if count >= total:
            raise ValueError
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError):
        raise ValueError("Bridge check failed. Check the Python environment, server script and editor port.") from None
    return dict(ok=True, message=f"Local bridge passed with {count} read-only tools and {total} tools in edit mode. "
                "Confirm the connection in your assistant by asking it to list ClipStudio templates.",
                tools=tools())
