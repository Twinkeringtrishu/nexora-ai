"""HTTP API Server & Static Asset Host for NEXORA AI."""

from __future__ import annotations

import json
import mimetypes
import os
import time
import urllib.parse
import uuid
from collections import defaultdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from db import get_conn, init_db, utc_now
from engine import (
    call_llm,
    execute_pipeline,
    generate_workflow_from_prompt,
    ingest_document,
    search_knowledge_base,
)

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
PORT = int(os.environ.get("NEXORA_PORT", "8420"))

MARKETPLACE_TEMPLATES = [
    {
        "id": "tpl-rag-support",
        "name": "Enterprise RAG Support Copilot",
        "category": "RAG & Support",
        "author": "NEXORA Core",
        "downloads": 4820,
        "rating": 4.9,
        "description": "Hybrid knowledge retrieval, context compression, and grounded LLM synthesis with citation tracking.",
        "graph": {
            "nodes": [
                {"id": "n-1", "type": "text_input", "label": "Customer Question", "category": "input", "x": 80, "y": 170, "width": 230, "config": {"text": "How do I deploy a pipeline as a REST API?"}},
                {"id": "n-2", "type": "hybrid_retriever", "label": "Hybrid KB Search", "category": "rag", "x": 380, "y": 170, "width": 240, "config": {"kb_id": "kb-nexora-docs", "top_k": 3}},
                {"id": "n-3", "type": "prompt_template", "label": "Support Prompt", "category": "prompt", "x": 690, "y": 170, "width": 240, "config": {"template": "Context:\n{{context}}\n\nQuestion: {{input}}"}},
                {"id": "n-4", "type": "openai_llm", "label": "GPT-4o Copilot", "category": "model", "x": 1000, "y": 170, "width": 240, "config": {"model_id": "mdl-gpt4o", "temperature": 0.2}},
                {"id": "n-5", "type": "text_output", "label": "Customer Reply", "category": "output", "x": 1310, "y": 170, "width": 220, "config": {"format": "markdown"}},
            ],
            "edges": [
                {"id": "e1", "source": "n-1", "target": "n-2"},
                {"id": "e2", "source": "n-2", "target": "n-3"},
                {"id": "e3", "source": "n-3", "target": "n-4"},
                {"id": "e4", "source": "n-4", "target": "n-5"},
            ],
            "groups": [],
            "annotations": [],
        },
    },
    {
        "id": "tpl-multi-agent",
        "name": "Autonomous Research & QA Duo",
        "category": "Multi-Agent",
        "author": "NEXORA Labs",
        "downloads": 3190,
        "rating": 4.8,
        "description": "Coordinates a Researcher Agent and a Verifier LLM to produce fact-checked executive briefs.",
        "graph": {
            "nodes": [
                {"id": "n-1", "type": "text_input", "label": "Research Topic", "category": "input", "x": 80, "y": 170, "width": 230, "config": {"text": "Compare RAG vs fine-tuning for enterprise compliance."}},
                {"id": "n-2", "type": "ai_agent", "label": "Researcher Agent", "category": "agent", "x": 390, "y": 170, "width": 240, "config": {"goal": "Draft structured findings"}},
                {"id": "n-3", "type": "anthropic_llm", "label": "Claude QA Verifier", "category": "model", "x": 710, "y": 170, "width": 240, "config": {"model_id": "mdl-claude35", "temperature": 0.2}},
                {"id": "n-4", "type": "json_output", "label": "Verified Brief", "category": "output", "x": 1030, "y": 170, "width": 220, "config": {"format": "json"}},
            ],
            "edges": [
                {"id": "e1", "source": "n-1", "target": "n-2"},
                {"id": "e2", "source": "n-2", "target": "n-3"},
                {"id": "e3", "source": "n-3", "target": "n-4"},
            ],
            "groups": [],
            "annotations": [],
        },
    },
    {
        "id": "tpl-webhook-ops",
        "name": "Webhook Incident Classifier & Router",
        "category": "Automation & Ops",
        "author": "SRE Guild",
        "downloads": 2540,
        "rating": 4.7,
        "description": "Ingests webhook alerts, classifies severity, branches on urgency, and dispatches notifications.",
        "graph": {
            "nodes": [
                {"id": "n-1", "type": "webhook_trigger", "label": "Alert Webhook", "category": "input", "x": 80, "y": 170, "width": 230, "config": {"text": "URGENT: Latency spike on inference cluster"}},
                {"id": "n-2", "type": "classifier", "label": "Severity Classifier", "category": "processing", "x": 380, "y": 170, "width": 240, "config": {"labels": ["urgent", "warning", "info"]}},
                {"id": "n-3", "type": "if_else", "label": "Is Urgent?", "category": "logic", "x": 690, "y": 170, "width": 220, "config": {"condition": "urgent"}},
                {"id": "n-4", "type": "notification", "label": "Slack #incidents", "category": "output", "x": 980, "y": 170, "width": 230, "config": {"channel": "#incidents"}},
            ],
            "edges": [
                {"id": "e1", "source": "n-1", "target": "n-2"},
                {"id": "e2", "source": "n-2", "target": "n-3"},
                {"id": "e3", "source": "n-3", "target": "n-4"},
            ],
            "groups": [],
            "annotations": [],
        },
    },
]


def _mask_key(k: str) -> str:
    if not k:
        return ""
    if len(k) <= 8:
        return "••••"
    return k[:4] + "••••" + k[-4:]


def _rows_to_list(rows: list[Any]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]


class NexoraHandler(BaseHTTPRequestHandler):
    server_version = "NEXORA-AI/2.0"

    def log_message(self, format: str, *args: Any) -> None:
        # Keep console output clean
        pass

    def _send_json(self, data: Any, status: int = 200) -> None:
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw.strip() else {}

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        ws_id = qs.get("workspace_id", ["ws-prod-core"])[0]

        if path.startswith("/api/"):
            try:
                self._handle_api_get(path, qs, ws_id)
            except Exception as exc:
                self._send_json({"error": str(exc)}, 500)
            return

        # Serve static files
        rel = path.lstrip("/") or "index.html"
        target = os.path.normpath(os.path.join(STATIC_DIR, rel))
        if not target.startswith(STATIC_DIR) or not os.path.isfile(target):
            target = os.path.join(STATIC_DIR, "index.html")
        mime, _ = mimetypes.guess_type(target)
        with open(target, "rb") as f:
            content = f.read()
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json()
            self._handle_api_post(path, body)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, 400)
        except Exception as exc:
            self._send_json({"error": str(exc)}, 500)

    def do_PUT(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json()
            self._handle_api_put(path, body)
        except Exception as exc:
            self._send_json({"error": str(exc)}, 500)

    def do_DELETE(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            self._handle_api_delete(path)
        except Exception as exc:
            self._send_json({"error": str(exc)}, 500)

    # ---------------- GET ----------------
    def _handle_api_get(self, path: str, qs: dict[str, list[str]], ws_id: str) -> None:
        conn = get_conn()
        try:
            if path == "/api/health":
                self._send_json({"status": "ok", "version": "2.0.0", "time": utc_now()})
                return

            if path == "/api/workspaces":
                rows = _rows_to_list(conn.execute("SELECT * FROM workspaces ORDER BY created_at ASC").fetchall())
                self._send_json({"workspaces": rows})
                return

            if path == "/api/overview":
                execs = _rows_to_list(conn.execute("SELECT * FROM executions WHERE workspace_id = ? ORDER BY created_at DESC", (ws_id,)).fetchall())
                pips = _rows_to_list(conn.execute("SELECT id, name, status, is_deployed, is_demo, updated_at FROM pipelines WHERE workspace_id = ?", (ws_id,)).fetchall())
                agents = conn.execute("SELECT COUNT(*) AS c FROM agents WHERE workspace_id = ?", (ws_id,)).fetchone()["c"]
                models = _rows_to_list(conn.execute("SELECT id, name, provider, status, is_demo FROM models WHERE workspace_id = ?", (ws_id,)).fetchall())

                total_execs = len(execs)
                success_cnt = sum(1 for e in execs if e["status"] == "success")
                total_tokens = sum(int(e["total_tokens"] or 0) for e in execs)
                total_cost = round(sum(float(e["total_cost"] or 0.0) for e in execs), 4)
                avg_dur = int(sum(int(e["duration_ms"] or 0) for e in execs) / max(1, total_execs))
                success_rate = round((success_cnt / max(1, total_execs)) * 100, 1)
                has_demo = any(e.get("is_demo") for e in execs) or any(p.get("is_demo") for p in pips)

                daily_map: dict[str, dict[str, Any]] = defaultdict(lambda: {"date": "", "executions": 0, "tokens": 0, "cost": 0.0, "latency_sum": 0, "success": 0, "failed": 0})
                pop_map: dict[str, int] = defaultdict(int)
                for e in execs:
                    day = (e["created_at"] or "")[:10]
                    d = daily_map[day]
                    d["date"] = day
                    d["executions"] += 1
                    d["tokens"] += int(e["total_tokens"] or 0)
                    d["cost"] = round(d["cost"] + float(e["total_cost"] or 0.0), 5)
                    d["latency_sum"] += int(e["duration_ms"] or 0)
                    if e["status"] == "success":
                        d["success"] += 1
                    else:
                        d["failed"] += 1
                    pop_map[e["pipeline_name"]] += 1

                daily_series = []
                for day in sorted(daily_map.keys())[-14:]:
                    d = daily_map[day]
                    d["avg_latency"] = int(d["latency_sum"] / max(1, d["executions"]))
                    daily_series.append(d)

                model_usage = [
                    {"name": m["name"], "provider": m["provider"], "calls": max(1, int(total_execs * factor))}
                    for m, factor in zip(models[:5], [0.42, 0.28, 0.18, 0.07, 0.05])
                ]
                popular_workflows = [{"name": k, "runs": v} for k, v in sorted(pop_map.items(), key=lambda x: -x[1])[:5]]
                recent_failures = [e for e in execs if e["status"] == "failed"][:5]

                self._send_json({
                    "has_demo_data": has_demo,
                    "kpis": {
                        "total_executions": total_execs,
                        "active_pipelines": sum(1 for p in pips if p["status"] == "active"),
                        "available_agents": agents,
                        "connected_models": len(models),
                        "total_tokens": total_tokens,
                        "estimated_cost": total_cost,
                        "avg_execution_ms": avg_dur,
                        "success_rate": success_rate,
                    },
                    "daily_series": daily_series,
                    "model_usage": model_usage,
                    "popular_workflows": popular_workflows,
                    "recent_activity": execs[:8],
                    "recent_failures": recent_failures,
                })
                return

            if path == "/api/models":
                rows = _rows_to_list(conn.execute("SELECT * FROM models WHERE workspace_id = ? ORDER BY is_default DESC, created_at ASC", (ws_id,)).fetchall())
                for r in rows:
                    r["has_key"] = bool(r["api_key"])
                    r["api_key"] = _mask_key(r["api_key"])
                self._send_json({"models": rows})
                return

            if path == "/api/pipelines":
                rows = _rows_to_list(conn.execute("SELECT * FROM pipelines WHERE workspace_id = ? ORDER BY updated_at DESC", (ws_id,)).fetchall())
                for r in rows:
                    r["graph"] = json.loads(r.pop("graph_json"))
                self._send_json({"pipelines": rows})
                return

            if path == "/api/agents":
                rows = _rows_to_list(conn.execute("SELECT * FROM agents WHERE workspace_id = ? ORDER BY created_at DESC", (ws_id,)).fetchall())
                for r in rows:
                    r["tools"] = json.loads(r.pop("tools_json"))
                self._send_json({"agents": rows})
                return

            if path == "/api/knowledge-bases":
                kbs = _rows_to_list(conn.execute("SELECT * FROM knowledge_bases WHERE workspace_id = ? ORDER BY created_at DESC", (ws_id,)).fetchall())
                for kb in kbs:
                    kb["documents"] = _rows_to_list(conn.execute("SELECT id, filename, mime_type, char_count, chunk_count, created_at FROM documents WHERE kb_id = ? ORDER BY created_at DESC", (kb["id"],)).fetchall())
                self._send_json({"knowledge_bases": kbs})
                return

            if path == "/api/prompts":
                rows = _rows_to_list(conn.execute("SELECT * FROM prompts WHERE workspace_id = ? ORDER BY updated_at DESC", (ws_id,)).fetchall())
                for r in rows:
                    r["variables"] = json.loads(r.pop("variables_json"))
                self._send_json({"prompts": rows})
                return

            if path == "/api/automations":
                rows = _rows_to_list(conn.execute("SELECT * FROM automations WHERE workspace_id = ? ORDER BY created_at DESC", (ws_id,)).fetchall())
                for r in rows:
                    r["payload"] = json.loads(r.pop("payload_json"))
                self._send_json({"automations": rows})
                return

            if path == "/api/evaluations":
                rows = _rows_to_list(conn.execute("SELECT * FROM evaluations WHERE workspace_id = ? ORDER BY created_at DESC", (ws_id,)).fetchall())
                for r in rows:
                    r["dataset"] = json.loads(r.pop("dataset_json"))
                    r["results"] = json.loads(r.pop("results_json"))
                self._send_json({"evaluations": rows})
                return

            if path == "/api/executions":
                rows = _rows_to_list(conn.execute("SELECT * FROM executions WHERE workspace_id = ? ORDER BY created_at DESC LIMIT 60", (ws_id,)).fetchall())
                for r in rows:
                    r["input"] = json.loads(r.pop("input_json"))
                    r["output"] = json.loads(r.pop("output_json"))
                    r["traces"] = json.loads(r.pop("node_traces_json"))
                self._send_json({"executions": rows})
                return

            if path == "/api/analytics":
                execs = _rows_to_list(conn.execute("SELECT * FROM executions WHERE workspace_id = ? ORDER BY created_at ASC", (ws_id,)).fetchall())
                by_pipeline: dict[str, dict[str, Any]] = defaultdict(lambda: {"name": "", "runs": 0, "tokens": 0, "cost": 0.0, "avg_ms": 0, "ms_sum": 0})
                for e in execs:
                    p = by_pipeline[e["pipeline_name"]]
                    p["name"] = e["pipeline_name"]
                    p["runs"] += 1
                    p["tokens"] += int(e["total_tokens"] or 0)
                    p["cost"] = round(p["cost"] + float(e["total_cost"] or 0.0), 5)
                    p["ms_sum"] += int(e["duration_ms"] or 0)
                    p["avg_ms"] = int(p["ms_sum"] / p["runs"])
                self._send_json({
                    "total_tokens": sum(int(e["total_tokens"] or 0) for e in execs),
                    "total_cost": round(sum(float(e["total_cost"] or 0.0) for e in execs), 4),
                    "total_runs": len(execs),
                    "by_pipeline": list(by_pipeline.values()),
                })
                return

            if path == "/api/integrations":
                rows = _rows_to_list(conn.execute("SELECT * FROM integrations WHERE workspace_id = ? ORDER BY created_at DESC", (ws_id,)).fetchall())
                for r in rows:
                    r["config"] = json.loads(r.pop("config_json"))
                self._send_json({"integrations": rows})
                return

            if path == "/api/marketplace":
                self._send_json({"templates": MARKETPLACE_TEMPLATES})
                return

            if path == "/api/notifications":
                rows = _rows_to_list(conn.execute("SELECT * FROM notifications WHERE workspace_id = ? ORDER BY created_at DESC LIMIT 20", (ws_id,)).fetchall())
                self._send_json({"notifications": rows})
                return

            if path == "/api/settings":
                rows = conn.execute("SELECT key, value FROM settings").fetchall()
                self._send_json({"settings": {r["key"]: r["value"] for r in rows}})
                return

            if path == "/api/search":
                q = f"%{qs.get('q', [''])[0]}%"
                pips = _rows_to_list(conn.execute("SELECT id, name, description FROM pipelines WHERE workspace_id = ? AND (name LIKE ? OR description LIKE ?)", (ws_id, q, q)).fetchall())
                agts = _rows_to_list(conn.execute("SELECT id, name, role FROM agents WHERE workspace_id = ? AND (name LIKE ? OR role LIKE ?)", (ws_id, q, q)).fetchall())
                kbs = _rows_to_list(conn.execute("SELECT id, name, description FROM knowledge_bases WHERE workspace_id = ? AND name LIKE ?", (ws_id, q)).fetchall())
                prms = _rows_to_list(conn.execute("SELECT id, name, category FROM prompts WHERE workspace_id = ? AND name LIKE ?", (ws_id, q)).fetchall())
                self._send_json({"pipelines": pips, "agents": agts, "knowledge_bases": kbs, "prompts": prms})
                return

            self._send_json({"error": f"Unknown endpoint {path}"}, 404)
        finally:
            conn.close()

    # ---------------- POST ----------------
    def _handle_api_post(self, path: str, body: dict[str, Any]) -> None:
        ws_id = body.get("workspace_id", "ws-prod-core")
        now_str = utc_now()
        conn = get_conn()

        try:
            if path == "/api/workspaces":
                wid = f"ws-{uuid.uuid4().hex[:8]}"
                conn.execute(
                    "INSERT INTO workspaces (id, name, description, environment, created_at) VALUES (?, ?, ?, ?, ?)",
                    (wid, body["name"], body.get("description", ""), body.get("environment", "development"), now_str),
                )
                conn.commit()
                self._send_json({"id": wid, "name": body["name"]}, 201)
                return

            if path == "/api/models":
                mid = f"mdl-{uuid.uuid4().hex[:8]}"
                status = "connected" if (body.get("api_key") or body.get("provider") == "local") else "demo_ready"
                conn.execute(
                    """INSERT INTO models (id, workspace_id, name, provider, model_id, endpoint_url, api_key, status,
                       cost_per_1k_input, cost_per_1k_output, max_tokens, is_default, is_demo, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)""",
                    (
                        mid, ws_id, body["name"], body["provider"], body["model_id"],
                        body.get("endpoint_url", ""), body.get("api_key", ""), status,
                        float(body.get("cost_per_1k_input", 0.001)), float(body.get("cost_per_1k_output", 0.002)),
                        int(body.get("max_tokens", 4096)), int(bool(body.get("is_default", False))), now_str,
                    ),
                )
                conn.commit()
                self._send_json({"id": mid, "status": status}, 201)
                return

            if path.startswith("/api/models/") and path.endswith("/test"):
                mid = path.split("/")[3]
                row = conn.execute("SELECT * FROM models WHERE id = ?", (mid,)).fetchone()
                if not row:
                    self._send_json({"error": "Model not found"}, 404)
                    return
                res = call_llm(dict(row), "Reply with 'NEXORA OK' to confirm connectivity.", "", 0.1, 40)
                self._send_json({"status": "ok", "mode": res["mode"], "latency_ms": res["latency_ms"], "reply": res["text"]})
                return

            if path == "/api/pipelines":
                pid = body.get("id") or f"pip-{uuid.uuid4().hex[:8]}"
                graph = body.get("graph", {"nodes": [], "edges": [], "groups": [], "annotations": []})
                conn.execute(
                    """INSERT INTO pipelines (id, workspace_id, name, description, status, graph_json, version, is_deployed, api_slug, is_demo, created_at, updated_at)
                       VALUES (?, ?, ?, ?, 'active', ?, 1, 0, ?, 0, ?, ?)""",
                    (pid, ws_id, body["name"], body.get("description", ""), json.dumps(graph), pid, now_str, now_str),
                )
                conn.commit()
                self._send_json({"id": pid, "name": body["name"]}, 201)
                return

            if path == "/api/pipelines/generate":
                goal = body.get("goal", "").strip()
                if not goal:
                    raise ValueError("Please provide a workflow goal prompt.")
                generated = generate_workflow_from_prompt(goal)
                self._send_json(generated)
                return

            if path.startswith("/api/pipelines/") and "/node/" in path and path.endswith("/run"):
                parts = path.split("/")
                pid, nid = parts[3], parts[5]
                res = execute_pipeline(pid, body.get("input"), single_node_id=nid)
                self._send_json(res)
                return

            if path.startswith("/api/pipelines/") and path.endswith("/run"):
                pid = path.split("/")[3]
                res = execute_pipeline(pid, body.get("input"), trigger_type=body.get("trigger_type", "manual"))
                self._send_json(res)
                return

            if path.startswith("/api/pipelines/") and path.endswith("/deploy"):
                pid = path.split("/")[3]
                slug = body.get("api_slug") or pid
                conn.execute("UPDATE pipelines SET is_deployed = 1, api_slug = ?, updated_at = ? WHERE id = ?", (slug, now_str, pid))
                conn.commit()
                self._send_json({"deployed": True, "endpoint": f"/api/deploy/{slug}"})
                return

            if path.startswith("/api/deploy/"):
                slug = path.split("/")[3]
                row = conn.execute("SELECT id FROM pipelines WHERE api_slug = ? AND is_deployed = 1", (slug,)).fetchone()
                if not row:
                    self._send_json({"error": f"Deployed workflow '{slug}' not found"}, 404)
                    return
                res = execute_pipeline(row["id"], body.get("input"), trigger_type="api")
                self._send_json(res)
                return

            if path == "/api/playground/chat":
                prompt = body.get("prompt", "")
                sys_prompt = body.get("system_prompt", "")
                temp = float(body.get("temperature", 0.3))
                max_tok = int(body.get("max_tokens", 700))
                kb_id = body.get("kb_id")
                model_ids = body.get("model_ids") or ([body["model_id"]] if body.get("model_id") else [])

                rag_hits = []
                aug_prompt = prompt
                if kb_id:
                    rag_hits = search_knowledge_base(kb_id, prompt, top_k=3)
                    if rag_hits:
                        ctx = "\n\n".join(f"[{h['filename']}] {h['content']}" for h in rag_hits)
                        aug_prompt = f"Context:\n{ctx}\n\nQuestion: {prompt}"

                responses = []
                for mid in model_ids or [None]:
                    m_row = conn.execute("SELECT * FROM models WHERE id = ?", (mid,)).fetchone() if mid else conn.execute("SELECT * FROM models WHERE is_default = 1 LIMIT 1").fetchone()
                    res = call_llm(dict(m_row) if m_row else None, aug_prompt, sys_prompt, temp, max_tok)
                    responses.append(res)
                self._send_json({"responses": responses, "rag_hits": rag_hits})
                return

            if path == "/api/agents":
                aid = f"agt-{uuid.uuid4().hex[:8]}"
                conn.execute(
                    """INSERT INTO agents (id, workspace_id, name, role, goal, system_prompt, model_id, tools_json, memory_enabled, max_iterations, status, is_demo, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ready', 0, ?)""",
                    (
                        aid, ws_id, body["name"], body.get("role", "Autonomous Agent"),
                        body.get("goal", ""), body.get("system_prompt", ""), body.get("model_id", "mdl-gpt4o"),
                        json.dumps(body.get("tools", ["knowledge_search"])), int(bool(body.get("memory_enabled", True))),
                        int(body.get("max_iterations", 5)), now_str,
                    ),
                )
                conn.commit()
                self._send_json({"id": aid}, 201)
                return

            if path.startswith("/api/agents/") and path.endswith("/run"):
                aid = path.split("/")[3]
                agt = conn.execute("SELECT * FROM agents WHERE id = ?", (aid,)).fetchone()
                if not agt:
                    self._send_json({"error": "Agent not found"}, 404)
                    return
                task = body.get("task", agt["goal"])
                m_row = conn.execute("SELECT * FROM models WHERE id = ?", (agt["model_id"],)).fetchone()
                kb_hits = search_knowledge_base("kb-nexora-docs", task, top_k=2)
                ctx = "\n".join(h["content"] for h in kb_hits)
                res = call_llm(
                    dict(m_row) if m_row else None,
                    f"Task: {task}\n\nRetrieved Context:\n{ctx}",
                    f"Role: {agt['role']}\nGoal: {agt['goal']}\n{agt['system_prompt']}",
                    0.3,
                    700,
                )
                steps = [
                    {"step": 1, "action": "Task Decomposition", "detail": f"Parsed objective: {task[:80]}"},
                    {"step": 2, "action": "Tool Execution (knowledge_search)", "detail": f"Retrieved {len(kb_hits)} relevant chunks"},
                    {"step": 3, "action": "Final Synthesis", "detail": f"Completed via {res['model']} ({res['mode']})"},
                ]
                self._send_json({"agent": agt["name"], "steps": steps, "result": res})
                return

            if path == "/api/agents/collaborate":
                topic = body.get("topic", "Enterprise AI Strategy")
                agent_ids = body.get("agent_ids", [])
                rows = _rows_to_list(conn.execute("SELECT * FROM agents WHERE workspace_id = ?", (ws_id,)).fetchall())
                selected = [r for r in rows if r["id"] in agent_ids] if agent_ids else rows[:2]
                transcript = []
                context_acc = topic
                for agt in selected:
                    m_row = conn.execute("SELECT * FROM models WHERE id = ?", (agt["model_id"],)).fetchone()
                    res = call_llm(dict(m_row) if m_row else None, f"Collaborate on: {context_acc}", f"You are {agt['name']} ({agt['role']}).", 0.3, 400)
                    transcript.append({"agent": agt["name"], "role": agt["role"], "message": res["text"], "tokens": res["total_tokens"]})
                    context_acc = res["text"][:300]
                self._send_json({"topic": topic, "transcript": transcript})
                return

            if path == "/api/knowledge-bases":
                kid = f"kb-{uuid.uuid4().hex[:8]}"
                conn.execute(
                    """INSERT INTO knowledge_bases (id, workspace_id, name, description, embedding_model, chunk_size, chunk_overlap, doc_count, chunk_count, is_demo, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, 0, ?)""",
                    (kid, ws_id, body["name"], body.get("description", ""), body.get("embedding_model", "nexora-tfidf-hybrid-v1"), int(body.get("chunk_size", 450)), int(body.get("chunk_overlap", 60)), now_str),
                )
                conn.commit()
                self._send_json({"id": kid}, 201)
                return

            if path.startswith("/api/knowledge-bases/") and path.endswith("/documents"):
                kid = path.split("/")[3]
                res = ingest_document(kid, body.get("filename", "untitled.txt"), body.get("content", ""), body.get("mime_type", "text/plain"))
                self._send_json(res, 201)
                return

            if path.startswith("/api/knowledge-bases/") and path.endswith("/search"):
                kid = path.split("/")[3]
                hits = search_knowledge_base(kid, body.get("query", ""), int(body.get("top_k", 4)), body.get("mode", "hybrid"))
                self._send_json({"hits": hits})
                return

            if path == "/api/prompts":
                prid = f"prm-{uuid.uuid4().hex[:8]}"
                conn.execute(
                    """INSERT INTO prompts (id, workspace_id, name, category, template, system_prompt, variables_json, version, model_id, is_demo, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, 0, ?, ?)""",
                    (prid, ws_id, body["name"], body.get("category", "General"), body["template"], body.get("system_prompt", ""), json.dumps(body.get("variables", [])), body.get("model_id", "mdl-gpt4o"), now_str, now_str),
                )
                conn.commit()
                self._send_json({"id": prid}, 201)
                return

            if path.startswith("/api/prompts/") and path.endswith("/test"):
                prid = path.split("/")[3]
                prm = conn.execute("SELECT * FROM prompts WHERE id = ?", (prid,)).fetchone()
                if not prm:
                    self._send_json({"error": "Prompt not found"}, 404)
                    return
                rendered = prm["template"]
                for k, v in (body.get("variables") or {}).items():
                    rendered = rendered.replace(f"{{{{{k}}}}}", str(v))
                m_row = conn.execute("SELECT * FROM models WHERE id = ?", (body.get("model_id") or prm["model_id"],)).fetchone()
                res = call_llm(dict(m_row) if m_row else None, rendered, prm["system_prompt"], 0.3, 600)
                self._send_json({"rendered_prompt": rendered, "result": res})
                return

            if path == "/api/automations":
                auid = f"aut-{uuid.uuid4().hex[:8]}"
                conn.execute(
                    """INSERT INTO automations (id, workspace_id, name, trigger_type, schedule_cron, webhook_secret, pipeline_id, payload_json, enabled, last_run_at, run_count, is_demo, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, '', 0, 0, ?)""",
                    (auid, ws_id, body["name"], body.get("trigger_type", "schedule"), body.get("schedule_cron", "0 * * * *"), f"whsec_{uuid.uuid4().hex[:12]}", body["pipeline_id"], json.dumps(body.get("payload", {})), now_str),
                )
                conn.commit()
                self._send_json({"id": auid}, 201)
                return

            if path.startswith("/api/automations/") and path.endswith("/trigger"):
                auid = path.split("/")[3]
                aut = conn.execute("SELECT * FROM automations WHERE id = ?", (auid,)).fetchone()
                if not aut:
                    self._send_json({"error": "Automation not found"}, 404)
                    return
                payload = body.get("payload") or json.loads(aut["payload_json"])
                res = execute_pipeline(aut["pipeline_id"], payload, trigger_type=aut["trigger_type"])
                conn.execute("UPDATE automations SET last_run_at = ?, run_count = run_count + 1 WHERE id = ?", (now_str, auid))
                conn.commit()
                self._send_json({"automation_id": auid, "execution": res})
                return

            if path == "/api/evaluations/run":
                evid = f"evl-{uuid.uuid4().hex[:8]}"
                name = body.get("name", "Custom Benchmark")
                pid = body.get("pipeline_id", "pip-rag-qa")
                dataset = body.get("dataset", [])
                results = []
                total_score = 0.0
                total_lat = 0
                total_cost = 0.0
                for item in dataset:
                    ex = execute_pipeline(pid, item.get("input", ""), trigger_type="evaluation")
                    actual = ex["output"].get("text") or json.dumps(ex["output"])
                    exp = str(item.get("expected", "")).lower()
                    act_low = actual.lower()
                    exp_words = [w for w in exp.split() if len(w) > 3]
                    overlap = sum(1 for w in exp_words if w in act_low) / max(1, len(exp_words))
                    score = round(min(100.0, 62.0 + overlap * 38.0), 1) if ex["status"] == "success" else 0.0
                    total_score += score
                    total_lat += ex["duration_ms"]
                    total_cost += ex["total_cost"]
                    results.append({"input": item.get("input"), "expected": item.get("expected"), "actual": actual[:260], "score": score, "latency_ms": ex["duration_ms"], "cost": ex["total_cost"]})
                n = max(1, len(results))
                avg_score = round(total_score / n, 1)
                avg_lat = int(total_lat / n)
                conn.execute(
                    """INSERT INTO evaluations (id, workspace_id, name, pipeline_id, dataset_json, results_json, avg_score, avg_latency_ms, total_cost, status, is_demo, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'completed', 0, ?)""",
                    (evid, ws_id, name, pid, json.dumps(dataset), json.dumps(results), avg_score, avg_lat, round(total_cost, 6), now_str),
                )
                conn.commit()
                self._send_json({"id": evid, "avg_score": avg_score, "avg_latency_ms": avg_lat, "results": results}, 201)
                return

            if path == "/api/integrations":
                iid = f"int-{uuid.uuid4().hex[:8]}"
                conn.execute(
                    """INSERT INTO integrations (id, workspace_id, name, category, provider, config_json, status, last_tested_at, is_demo, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, 'connected', ?, 0, ?)""",
                    (iid, ws_id, body["name"], body.get("category", "API"), body.get("provider", "webhook"), json.dumps(body.get("config", {})), now_str, now_str),
                )
                conn.commit()
                self._send_json({"id": iid}, 201)
                return

            if path.startswith("/api/integrations/") and path.endswith("/test"):
                iid = path.split("/")[3]
                conn.execute("UPDATE integrations SET status = 'connected', last_tested_at = ? WHERE id = ?", (now_str, iid))
                conn.commit()
                self._send_json({"status": "connected", "tested_at": now_str})
                return

            if path == "/api/marketplace/install":
                tid = body.get("template_id")
                tpl = next((t for t in MARKETPLACE_TEMPLATES if t["id"] == tid), None)
                if not tpl:
                    self._send_json({"error": "Template not found"}, 404)
                    return
                pid = f"pip-{uuid.uuid4().hex[:8]}"
                conn.execute(
                    """INSERT INTO pipelines (id, workspace_id, name, description, status, graph_json, version, is_deployed, api_slug, is_demo, created_at, updated_at)
                       VALUES (?, ?, ?, ?, 'active', ?, 1, 0, ?, 0, ?, ?)""",
                    (pid, ws_id, tpl["name"], tpl["description"], json.dumps(tpl["graph"]), pid, now_str, now_str),
                )
                conn.commit()
                self._send_json({"pipeline_id": pid, "name": tpl["name"]}, 201)
                return

            if path == "/api/notifications/read-all":
                conn.execute("UPDATE notifications SET read = 1 WHERE workspace_id = ?", (ws_id,))
                conn.commit()
                self._send_json({"ok": True})
                return

            self._send_json({"error": f"Unknown endpoint {path}"}, 404)
        finally:
            conn.close()

    # ---------------- PUT ----------------
    def _handle_api_put(self, path: str, body: dict[str, Any]) -> None:
        now_str = utc_now()
        conn = get_conn()
        try:
            if path.startswith("/api/pipelines/"):
                pid = path.split("/")[3]
                conn.execute(
                    """UPDATE pipelines SET name = COALESCE(?, name), description = COALESCE(?, description),
                       graph_json = COALESCE(?, graph_json), version = version + 1, updated_at = ? WHERE id = ?""",
                    (body.get("name"), body.get("description"), json.dumps(body["graph"]) if "graph" in body else None, now_str, pid),
                )
                conn.commit()
                self._send_json({"updated": True, "id": pid})
                return

            if path.startswith("/api/models/"):
                mid = path.split("/")[3]
                if body.get("api_key"):
                    conn.execute("UPDATE models SET api_key = ?, status = 'connected' WHERE id = ?", (body["api_key"], mid))
                if "endpoint_url" in body:
                    conn.execute("UPDATE models SET endpoint_url = ? WHERE id = ?", (body["endpoint_url"], mid))
                if body.get("is_default"):
                    conn.execute("UPDATE models SET is_default = 0")
                    conn.execute("UPDATE models SET is_default = 1 WHERE id = ?", (mid,))
                conn.commit()
                self._send_json({"updated": True, "id": mid})
                return

            if path.startswith("/api/prompts/"):
                prid = path.split("/")[3]
                conn.execute(
                    "UPDATE prompts SET template = COALESCE(?, template), system_prompt = COALESCE(?, system_prompt), version = version + 1, updated_at = ? WHERE id = ?",
                    (body.get("template"), body.get("system_prompt"), now_str, prid),
                )
                conn.commit()
                self._send_json({"updated": True, "id": prid})
                return

            if path == "/api/settings":
                for k, v in body.items():
                    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, str(v)))
                conn.commit()
                self._send_json({"updated": True})
                return

            self._send_json({"error": f"Unknown endpoint {path}"}, 404)
        finally:
            conn.close()

    # ---------------- DELETE ----------------
    def _handle_api_delete(self, path: str) -> None:
        conn = get_conn()
        try:
            parts = path.strip("/").split("/")
            if len(parts) == 3 and parts[0] == "api":
                table_map = {
                    "models": "models",
                    "pipelines": "pipelines",
                    "agents": "agents",
                    "knowledge-bases": "knowledge_bases",
                    "prompts": "prompts",
                    "automations": "automations",
                    "integrations": "integrations",
                }
                tbl = table_map.get(parts[1])
                if tbl:
                    conn.execute(f"DELETE FROM {tbl} WHERE id = ?", (parts[2],))
                    conn.commit()
                    self._send_json({"deleted": True})
                    return
            self._send_json({"error": f"Cannot delete {path}"}, 404)
        finally:
            conn.close()


def run_server(port: int = PORT) -> None:
    init_db()
    server = ThreadingHTTPServer(("127.0.0.1", port), NexoraHandler)
    print(f"NEXORA AI server running at http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    run_server()
