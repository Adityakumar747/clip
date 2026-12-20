import json
from pathlib import Path
import subprocess
import sys
import unittest


class HandshakeTests(unittest.TestCase):
    def test_stdio_in_both_modes(self):
        script = Path(__file__).resolve().with_name("clipstudio_mcp.py")
        messages = [
            dict(id=1,method="initialize",params=dict(protocolVersion="2025-06-18",
                capabilities={},clientInfo=dict(name="local-test",version="1"))),
            dict(method="notifications/initialized"),
            dict(id=2,method="tools/list")
        ]
        payload = "".join(json.dumps(dict(jsonrpc="2.0",**m))+"\n" for m in messages)
        for flags in ([],["--read-only"]):
            with self.subTest(flags=flags):
                out = subprocess.run([sys.executable,"-B",str(script),*flags],input=payload,
                                     capture_output=True,text=True,check=True,timeout=15)
                init,tools = [json.loads(line) for line in out.stdout.splitlines()]
                self.assertEqual(init["result"]["serverInfo"]["name"],"clipstudio")
                self.assertEqual(init["result"]["protocolVersion"],"2025-06-18")
                entries = tools["result"]["tools"]
                names = {item["name"] for item in entries}
                self.assertEqual(len(names),len(entries))
                self.assertTrue({"list_templates","read_timeline","list_projects"} <= names)
                self.assertFalse(any("publish" in n for n in names))
                if flags:
                    self.assertTrue(all(item["annotations"]["readOnlyHint"] for item in entries))
                    self.assertFalse({"start_edit","render_variant","edit_story"} & names)
                else:
                    self.assertTrue({"start_edit","render_variant","edit_story"} <= names)
                    start = next(t for t in entries if t["name"]=="start_edit")
                    self.assertIn("creative_director",start["inputSchema"]["properties"])


if __name__=="__main__":
    unittest.main()
