import json
import subprocess
import sys
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent


def rpc(method: str, params: dict | None = None, request_id: int = 1) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}


class ConnectorSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.process = subprocess.Popen(
            [sys.executable, "-m", "policy_compliance_gateway.server"],
            cwd=HERE.parent,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.process.poll() is None:
            cls.process.stdin.write(json.dumps(rpc("shutdown")) + "\n")
            cls.process.stdin.flush()
            cls.process.wait(timeout=5)

    def call(self, message: dict) -> dict:
        self.process.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        self.assertTrue(line, f"server produced no output; stderr={self.process.stderr.read()}")
        return json.loads(line)

    def test_initialize_advertises_tools_and_resources(self) -> None:
        response = self.call(rpc("initialize"))
        self.assertIn("result", response)
        self.assertEqual(response["result"]["serverInfo"]["name"], "policy-compliance-document-gateway")
        self.assertIn("tools", response["result"]["capabilities"])

    def test_tools_list_has_three_retrieval_tools(self) -> None:
        response = self.call(rpc("tools/list"))
        names = [tool["name"] for tool in response["result"]["tools"]]
        self.assertEqual(
            names,
            ["search_documents", "extract_thresholds", "resolve_source"],
        )

    def test_search_returns_anchor(self) -> None:
        response = self.call(
            rpc(
                "tools/call",
                {
                    "name": "search_documents",
                    "arguments": {"query": "小型微利企业 300万元", "limit": 3},
                },
            )
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertGreaterEqual(payload["count"], 1)
        self.assertTrue(payload["results"][0]["anchors"][0].startswith("POL-SME-001#L"))

    def test_extract_thresholds_has_300_wan_and_anchor(self) -> None:
        response = self.call(
            rpc("tools/call", {"name": "extract_thresholds", "arguments": {"doc_id": "POL-SME-001"}})
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        values = {(t["value"], t["unit"]) for t in payload["thresholds"]}
        self.assertIn(("300", "万元"), values)
        self.assertTrue(all(t["anchor"].startswith("POL-SME-001#L") for t in payload["thresholds"]))

    def test_resolve_source_returns_url_and_excerpt(self) -> None:
        response = self.call(
            rpc("tools/call", {"name": "resolve_source", "arguments": {"doc_id": "POL-SME-001", "line": 1}})
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual(payload["line"], 1)
        self.assertIn("300万元", payload["excerpt"])
        self.assertTrue(payload["url"].startswith("https://"))

    def test_unknown_method_is_jsonrpc_error(self) -> None:
        response = self.call(rpc("no/such/method"))
        self.assertIn("error", response)


if __name__ == "__main__":
    unittest.main()
