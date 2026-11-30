"""Integration tests for NEXORA AI backend, RAG, DAG engine, and REST API."""

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

# Use a temporary SQLite DB for isolated testing
TMP_DB = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TMP_DB.close()
os.environ["NEXORA_DB_PATH"] = TMP_DB.name

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db import init_db
from server import NexoraHandler


class NexoraIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), NexoraHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        if os.path.exists(TMP_DB.name):
            os.unlink(TMP_DB.name)

    def _req(self, path: str, method: str = "GET", body: dict | None = None) -> tuple[int, dict]:
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_01_health_and_overview(self) -> None:
        code, health = self._req("/api/health")
        self.assertEqual(code, 200)
        self.assertEqual(health["status"], "ok")

        code, ov = self._req("/api/overview")
        self.assertEqual(code, 200)
        self.assertTrue(ov["has_demo_data"])
        self.assertGreaterEqual(ov["kpis"]["active_pipelines"], 3)
        self.assertGreaterEqual(ov["kpis"]["connected_models"], 5)

    def test_02_rag_ingest_and_hybrid_search(self) -> None:
        code, doc = self._req(
            "/api/knowledge-bases/kb-nexora-docs/documents",
            method="POST",
            body={"filename": "quantum_notes.md", "content": "Quantum vector caching reduces RAG p95 latency to 45ms."},
        )
        self.assertEqual(code, 201)
        self.assertGreaterEqual(doc["chunk_count"], 1)

        code, res = self._req(
            "/api/knowledge-bases/kb-nexora-docs/search",
            method="POST",
            body={"query": "quantum vector caching latency", "mode": "hybrid", "top_k": 3},
        )
        self.assertEqual(code, 200)
        self.assertTrue(any("quantum_notes.md" == h["filename"] for h in res["hits"]))

    def test_03_pipeline_execution_and_single_node(self) -> None:
        code, run = self._req("/api/pipelines/pip-rag-qa/run", method="POST", body={"input": "How does Nexora handle RAG?"})
        self.assertEqual(code, 200)
        self.assertEqual(run["status"], "success")
        self.assertGreaterEqual(len(run["traces"]), 5)

        code, node_res = self._req("/api/pipelines/pip-rag-qa/node/n-ret-1/run", method="POST", body={"input": "hybrid retrieval"})
        self.assertEqual(code, 200)
        self.assertEqual(node_res["status"], "success")
        self.assertIn("chunks", node_res["output"])

    def test_04_ai_workflow_generator_and_playground(self) -> None:
        code, gen = self._req(
            "/api/pipelines/generate",
            method="POST",
            body={"goal": "Build a RAG webhook workflow using Gemini that sends a Slack alert"},
        )
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(gen["graph"]["nodes"]), 4)
        self.assertGreaterEqual(len(gen["graph"]["edges"]), 3)

        code, pg = self._req(
            "/api/playground/chat",
            method="POST",
            body={"prompt": "Summarize Nexora", "model_ids": ["mdl-gpt4o", "mdl-claude35"], "kb_id": "kb-nexora-docs"},
        )
        self.assertEqual(code, 200)
        self.assertEqual(len(pg["responses"]), 2)

    def test_05_agents_evaluations_and_deployment(self) -> None:
        code, agt = self._req("/api/agents/agt-researcher/run", method="POST", body={"task": "Inspect RAG architecture"})
        self.assertEqual(code, 200)
        self.assertEqual(len(agt["steps"]), 3)

        code, ev = self._req(
            "/api/evaluations/run",
            method="POST",
            body={"name": "Test Suite", "pipeline_id": "pip-rag-qa", "dataset": [{"input": "RAG", "expected": "hybrid"}]},
        )
        self.assertEqual(code, 201)
        self.assertGreater(ev["avg_score"], 0)

        code, dep = self._req("/api/deploy/rag-assistant", method="POST", body={"input": "Test deployed endpoint"})
        self.assertEqual(code, 200)
        self.assertEqual(dep["status"], "success")


if __name__ == "__main__":
    unittest.main(verbosity=2)
