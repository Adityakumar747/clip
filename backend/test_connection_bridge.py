import json
from pathlib import Path
import subprocess
import sys
import tomllib
import unittest
from unittest.mock import patch

from app import connection_bridge as bridge


class BridgeSetupTests(unittest.TestCase):
    def test_snippets(self):
        exe = Path(sys.executable).parent / "Demo Folder" / "python.exe"
        with patch.object(sys, "executable", str(exe)), patch.object(bridge.settings, "PORT", 8173):
            clients = bridge.assistants()
        self.assertEqual({a["name"] for a in clients},
                         {"Claude Desktop","Claude Code","Codex","Gemini CLI","Antigravity"})
        for a in clients:
            for mode in ["read","edit"]:
                with self.subTest(client=a["id"],mode=mode):
                    raw = a[mode]
                    entry = (tomllib.loads(raw)["mcp_servers"] if a["id"]=="codex"
                             else json.loads(raw)["mcpServers"])["clipstudio"]
                    self.assertEqual(Path(entry["command"]),exe)
                    args = entry["args"]
                    self.assertEqual(args[0],"-B")
                    self.assertEqual(Path(args[1]),Path(__file__).resolve().with_name("clipstudio_mcp.py"))
                    self.assertEqual(args[2:], ["--port","8173"] + (["--read-only"] if mode=="read" else []))
                    self.assertNotIn("env",entry)

    def test_real_local_bridge(self):
        result = bridge.check()
        self.assertTrue(result["ok"])
        self.assertEqual(result["tools"],bridge.tools())
        self.assertIn("render_variant",result["tools"])
        self.assertIn("read_timeline",result["tools"])

    def test_failure_messages_do_not_leak(self):
        for err in [FileNotFoundError("private"),subprocess.TimeoutExpired("private",10)]:
            with patch.object(subprocess,"run",side_effect=err):
                with self.assertRaises(ValueError) as ctx:
                    bridge.check()
                self.assertNotIn("private",str(ctx.exception))

    def test_edit_mode_in_read_probe_rejected(self):
        output = subprocess.run(bridge._command(False),
            input='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}\n'
                  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n',
            check=True,capture_output=True,encoding="utf8",timeout=10)
        with patch.object(subprocess,"run",return_value=output):
            with self.assertRaisesRegex(ValueError,"Bridge check failed"):
                bridge.check()
