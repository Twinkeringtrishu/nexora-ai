"""SQLite database layer and demo data seeder for NEXORA AI."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

DB_PATH = os.environ.get(
    "NEXORA_DB_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "nexora.db"),
)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS workspaces (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            environment TEXT DEFAULT 'production',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS models (
            id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL,
            name TEXT NOT NULL,
            provider TEXT NOT NULL,
            model_id TEXT NOT NULL,
            endpoint_url TEXT DEFAULT '',
            api_key TEXT DEFAULT '',
            status TEXT DEFAULT 'connected',
            cost_per_1k_input REAL DEFAULT 0.001,
            cost_per_1k_output REAL DEFAULT 0.002,
            max_tokens INTEGER DEFAULT 4096,
            is_default INTEGER DEFAULT 0,
            is_demo INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS pipelines (
            id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            status TEXT DEFAULT 'active',
            graph_json TEXT NOT NULL,
            version INTEGER DEFAULT 1,
            is_deployed INTEGER DEFAULT 0,
            api_slug TEXT DEFAULT '',
            is_demo INTEGER DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS executions (
            id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL,
            pipeline_id TEXT,
            pipeline_name TEXT NOT NULL,
            status TEXT NOT NULL,
            trigger_type TEXT DEFAULT 'manual',
            input_json TEXT DEFAULT '{}',
            output_json TEXT DEFAULT '{}',
            node_traces_json TEXT DEFAULT '[]',
            total_tokens INTEGER DEFAULT 0,
            total_cost REAL DEFAULT 0.0,
            duration_ms INTEGER DEFAULT 0,
            error_message TEXT DEFAULT '',
            recovery_suggestion TEXT DEFAULT '',
            is_demo INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS agents (
            id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL,
            name TEXT NOT NULL,
            role TEXT NOT NULL,
            goal TEXT NOT NULL,
            system_prompt TEXT DEFAULT '',
            model_id TEXT DEFAULT '',
            tools_json TEXT DEFAULT '[]',
            memory_enabled INTEGER DEFAULT 1,
            max_iterations INTEGER DEFAULT 5,
            status TEXT DEFAULT 'ready',
            is_demo INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS knowledge_bases (
            id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            embedding_model TEXT DEFAULT 'nexora-tfidf-hybrid-v1',
            chunk_size INTEGER DEFAULT 450,
            chunk_overlap INTEGER DEFAULT 60,
            doc_count INTEGER DEFAULT 0,
            chunk_count INTEGER DEFAULT 0,
            is_demo INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            kb_id TEXT NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
            filename TEXT NOT NULL,
            content TEXT NOT NULL,
            mime_type TEXT DEFAULT 'text/plain',
            char_count INTEGER DEFAULT 0,
            chunk_count INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS chunks (
            id TEXT PRIMARY KEY,
            kb_id TEXT NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
            document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            chunk_index INTEGER NOT NULL,
            content TEXT NOT NULL,
            tokens_json TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS prompts (
            id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL,
            name TEXT NOT NULL,
            category TEXT DEFAULT 'General',
            template TEXT NOT NULL,
            system_prompt TEXT DEFAULT '',
            variables_json TEXT DEFAULT '[]',
            version INTEGER DEFAULT 1,
            model_id TEXT DEFAULT '',
            is_demo INTEGER DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS automations (
            id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL,
            name TEXT NOT NULL,
            trigger_type TEXT NOT NULL,
            schedule_cron TEXT DEFAULT '',
            webhook_secret TEXT DEFAULT '',
            pipeline_id TEXT NOT NULL,
            payload_json TEXT DEFAULT '{}',
            enabled INTEGER DEFAULT 1,
            last_run_at TEXT DEFAULT '',
            run_count INTEGER DEFAULT 0,
            is_demo INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS evaluations (
            id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL,
            name TEXT NOT NULL,
            pipeline_id TEXT DEFAULT '',
            dataset_json TEXT NOT NULL,
            results_json TEXT DEFAULT '[]',
            avg_score REAL DEFAULT 0.0,
            avg_latency_ms INTEGER DEFAULT 0,
            total_cost REAL DEFAULT 0.0,
            status TEXT DEFAULT 'completed',
            is_demo INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS integrations (
            id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            provider TEXT NOT NULL,
            config_json TEXT DEFAULT '{}',
            status TEXT DEFAULT 'connected',
            last_tested_at TEXT DEFAULT '',
            is_demo INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS notifications (
            id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            level TEXT DEFAULT 'info',
            read INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    )
    conn.commit()
    row = cur.execute("SELECT COUNT(*) AS cnt FROM workspaces").fetchone()
    if row["cnt"] == 0:
        seed_demo_data(conn)
    conn.close()


def _tokenize_simple(text: str) -> list[str]:
    import re
    return re.findall(r"[a-z0-9_]+", text.lower())


def _chunk_text(text: str, chunk_size: int = 450, overlap: int = 60) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]
    chunks: list[str] = []
    start = 0
    step = max(80, chunk_size - overlap)
    while start < len(text):
        end = min(len(text), start + chunk_size)
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start += step
    return chunks


def seed_demo_data(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    now = datetime.now(timezone.utc)
    now_str = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    ws_prod = "ws-prod-core"
    ws_lab = "ws-rnd-lab"
    cur.executemany(
        "INSERT INTO workspaces (id, name, description, environment, created_at) VALUES (?, ?, ?, ?, ?)",
        [
            (ws_prod, "Core AI Production", "Primary orchestration & customer-facing pipelines", "production", now_str),
            (ws_lab, "R&D Agent Lab", "Experimental multi-agent & RAG benchmarks", "staging", now_str),
        ],
    )

    models = [
        ("mdl-gpt4o", ws_prod, "GPT-4o Omni", "openai", "gpt-4o", "https://api.openai.com/v1/chat/completions", "", "demo_ready", 0.0025, 0.010, 8192, 1, 1, now_str),
        ("mdl-claude35", ws_prod, "Claude 3.5 Sonnet", "anthropic", "claude-3-5-sonnet-latest", "https://api.anthropic.com/v1/messages", "", "demo_ready", 0.003, 0.015, 8192, 0, 1, now_str),
        ("mdl-gemini25", ws_prod, "Gemini 2.5 Flash", "gemini", "gemini-2.5-flash", "https://generativelanguage.googleapis.com/v1beta", "", "demo_ready", 0.00015, 0.0006, 8192, 0, 1, now_str),
        ("mdl-ollama", ws_prod, "Local Llama 3.2 (Ollama)", "local", "llama3.2", "http://localhost:11434/api/chat", "", "standby", 0.0, 0.0, 4096, 0, 1, now_str),
        ("mdl-hf-mixtral", ws_prod, "Mistral 7B Instruct (HF)", "huggingface", "mistralai/Mistral-7B-Instruct-v0.3", "https://api-inference.huggingface.co/models", "", "demo_ready", 0.0002, 0.0002, 4096, 0, 1, now_str),
    ]
    cur.executemany(
        """INSERT INTO models (id, workspace_id, name, provider, model_id, endpoint_url, api_key, status,
           cost_per_1k_input, cost_per_1k_output, max_tokens, is_default, is_demo, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        models,
    )

    rag_graph = {
        "nodes": [
            {"id": "n-in-1", "type": "text_input", "label": "User Query", "category": "input", "x": 80, "y": 170, "width": 230, "config": {"text": "How does Nexora AI handle RAG hybrid retrieval and error recovery?"}},
            {"id": "n-ret-1", "type": "hybrid_retriever", "label": "Hybrid Knowledge Retriever", "category": "rag", "x": 370, "y": 110, "width": 250, "config": {"kb_id": "kb-nexora-docs", "top_k": 3}},
            {"id": "n-ctx-1", "type": "context_builder", "label": "Context Builder", "category": "rag", "x": 370, "y": 280, "width": 240, "config": {"max_chars": 1800}},
            {"id": "n-prm-1", "type": "prompt_template", "label": "Grounded QA Prompt", "category": "prompt", "x": 680, "y": 170, "width": 250, "config": {"template": "Use the retrieved context to answer accurately.\n\nContext:\n{{context}}\n\nQuestion: {{input}}"}},
            {"id": "n-llm-1", "type": "openai_llm", "label": "GPT-4o Synthesizer", "category": "model", "x": 990, "y": 170, "width": 250, "config": {"model_id": "mdl-gpt4o", "temperature": 0.2, "max_tokens": 600}},
            {"id": "n-out-1", "type": "text_output", "label": "Final Answer", "category": "output", "x": 1300, "y": 170, "width": 230, "config": {"format": "markdown"}},
        ],
        "edges": [
            {"id": "e-1", "source": "n-in-1", "target": "n-ret-1"},
            {"id": "e-2", "source": "n-ret-1", "target": "n-ctx-1"},
            {"id": "e-3", "source": "n-ctx-1", "target": "n-prm-1"},
            {"id": "e-4", "source": "n-in-1", "target": "n-prm-1"},
            {"id": "e-5", "source": "n-prm-1", "target": "n-llm-1"},
            {"id": "e-6", "source": "n-llm-1", "target": "n-out-1"},
        ],
        "groups": [
            {"id": "grp-rag", "label": "RAG Retrieval Stage", "x": 345, "y": 75, "width": 300, "height": 330, "color": "#06B6D4"}
        ],
        "annotations": [
            {"id": "ann-1", "text": "Hybrid retriever combines TF-IDF cosine + keyword boost", "x": 360, "y": 30}
        ],
    }

    agent_graph = {
        "nodes": [
            {"id": "n-a-in", "type": "api_trigger", "label": "Research Brief Trigger", "category": "input", "x": 80, "y": 180, "width": 230, "config": {"text": "Analyze enterprise LLM observability trends for 2026."}},
            {"id": "n-a-coord", "type": "multi_agent_coordinator", "label": "Agent Orchestrator", "category": "agent", "x": 380, "y": 180, "width": 260, "config": {"strategy": "sequential_handoff", "agents": ["Researcher", "Verifier"]}},
            {"id": "n-a-llm", "type": "anthropic_llm", "label": "Claude 3.5 Strategist", "category": "model", "x": 710, "y": 180, "width": 250, "config": {"model_id": "mdl-claude35", "temperature": 0.3}},
            {"id": "n-a-out", "type": "json_output", "label": "Structured Report", "category": "output", "x": 1030, "y": 180, "width": 230, "config": {"schema": "research_brief_v1"}},
        ],
        "edges": [
            {"id": "ea-1", "source": "n-a-in", "target": "n-a-coord"},
            {"id": "ea-2", "source": "n-a-coord", "target": "n-a-llm"},
            {"id": "ea-3", "source": "n-a-llm", "target": "n-a-out"},
        ],
        "groups": [],
        "annotations": [],
    }

    triage_graph = {
        "nodes": [
            {"id": "n-t-in", "type": "webhook_trigger", "label": "Support Ticket Webhook", "category": "input", "x": 80, "y": 180, "width": 230, "config": {"text": "URGENT: Production API returning 502 Bad Gateway after deploy."}},
            {"id": "n-t-cls", "type": "classifier", "label": "Priority Classifier", "category": "processing", "x": 380, "y": 180, "width": 240, "config": {"labels": ["urgent", "billing", "general"]}},
            {"id": "n-t-if", "type": "if_else", "label": "Urgent Route?", "category": "logic", "x": 690, "y": 180, "width": 220, "config": {"condition": "urgent"}},
            {"id": "n-t-not", "type": "notification", "label": "PagerDuty / Slack Alert", "category": "output", "x": 980, "y": 180, "width": 240, "config": {"channel": "#incidents"}},
        ],
        "edges": [
            {"id": "et-1", "source": "n-t-in", "target": "n-t-cls"},
            {"id": "et-2", "source": "n-t-cls", "target": "n-t-if"},
            {"id": "et-3", "source": "n-t-if", "target": "n-t-not"},
        ],
        "groups": [],
        "annotations": [],
    }

    pipelines = [
        ("pip-rag-qa", ws_prod, "Enterprise RAG Knowledge Assistant", "Hybrid retrieval + grounded synthesis with citation tracking", "active", json.dumps(rag_graph), 3, 1, "rag-assistant", 1, now_str, now_str),
        ("pip-agent-research", ws_prod, "Multi-Agent Research & Synthesis", "Coordinates autonomous researcher and verifier agents", "active", json.dumps(agent_graph), 2, 1, "agent-research", 1, now_str, now_str),
        ("pip-support-triage", ws_prod, "Automated Incident & Support Triage", "Classifies incoming webhooks and routes urgent incidents", "active", json.dumps(triage_graph), 1, 0, "support-triage", 1, now_str, now_str),
    ]
    cur.executemany(
        """INSERT INTO pipelines (id, workspace_id, name, description, status, graph_json, version, is_deployed, api_slug, is_demo, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        pipelines,
    )

    # Knowledge Base + real documents + chunks
    kb_id = "kb-nexora-docs"
    cur.execute(
        """INSERT INTO knowledge_bases (id, workspace_id, name, description, embedding_model, chunk_size, chunk_overlap, doc_count, chunk_count, is_demo, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (kb_id, ws_prod, "NEXORA Architecture & Ops Docs", "Core platform documentation, RAG specs, and incident runbooks", "nexora-tfidf-hybrid-v1", 450, 60, 2, 0, 1, now_str),
    )
    docs = [
        (
            "doc-arch-01",
            kb_id,
            "nexora_architecture.md",
            (
                "NEXORA AI is a unified LLM orchestration, automation, and observability platform. "
                "The Visual Pipeline Studio executes directed acyclic graphs (DAGs) with topological sorting, "
                "per-node isolation, input/output payload inspection, and automatic retry policies.\n\n"
                "Hybrid Retrieval-Augmented Generation (RAG) combines semantic cosine similarity over normalized "
                "token vectors with keyword overlap boosting and relevance reranking. Context builders assemble "
                "top-k chunks within strict token budgets before passing prompts to OpenAI, Anthropic, Gemini, "
                "Hugging Face, or local Ollama models.\n\n"
                "Intelligent error detection monitors every node execution span. When a rate limit (HTTP 429), "
                "authentication error (401), or timeout occurs, NEXORA surfaces actionable recovery suggestions "
                "and supports single-node re-execution without re-running upstream steps."
            ),
            "text/markdown",
        ),
        (
            "doc-sec-02",
            kb_id,
            "deployment_and_cost_governance.md",
            (
                "Deployed workflows expose versioned REST endpoints under /api/deploy/<slug> with bearer token "
                "validation and real-time latency telemetry. Cost analytics track prompt and completion tokens "
                "per model provider, enabling side-by-side benchmarking in the Evaluation Lab.\n\n"
                "Automation Center supports cron schedules and signed webhook triggers so teams can run "
                "nightly document indexing, scheduled evaluations, and incident triage pipelines."
            ),
            "text/markdown",
        ),
    ]
    total_chunks = 0
    for doc_id, k_id, fname, content, mime in docs:
        c_list = _chunk_text(content, 450, 60)
        cur.execute(
            "INSERT INTO documents (id, kb_id, filename, content, mime_type, char_count, chunk_count, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (doc_id, k_id, fname, content, mime, len(content), len(c_list), now_str),
        )
        for idx, ch in enumerate(c_list):
            cur.execute(
                "INSERT INTO chunks (id, kb_id, document_id, chunk_index, content, tokens_json) VALUES (?, ?, ?, ?, ?, ?)",
                (f"chk-{uuid.uuid4().hex[:10]}", k_id, doc_id, idx, ch, json.dumps(_tokenize_simple(ch))),
            )
            total_chunks += 1
    cur.execute("UPDATE knowledge_bases SET chunk_count = ? WHERE id = ?", (total_chunks, kb_id))

    # Agents
    cur.executemany(
        """INSERT INTO agents (id, workspace_id, name, role, goal, system_prompt, model_id, tools_json, memory_enabled, max_iterations, status, is_demo, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            ("agt-researcher", ws_prod, "Atlas Research Agent", "Principal Research Analyst", "Synthesize technical findings from knowledge bases and web sources with citations.", "You are Atlas, a rigorous AI research agent. Verify claims against retrieved context.", "mdl-gpt4o", json.dumps(["knowledge_search", "web_search", "json_extractor"]), 1, 6, "ready", 1, now_str),
            ("agt-reviewer", ws_prod, "Sentinel QA Verifier", "Quality & Policy Auditor", "Audit LLM outputs for factual grounding, PII safety, and schema compliance.", "You are Sentinel. Score responses for accuracy, completeness, and policy compliance.", "mdl-claude35", json.dumps(["schema_validator", "fact_checker"]), 1, 4, "ready", 1, now_str),
            ("agt-ops", ws_prod, "Chronos Ops Automator", "Infrastructure & Incident Responder", "Triage alerts, inspect execution traces, and propose recovery actions.", "You are Chronos. Diagnose pipeline failures and recommend concrete remediation steps.", "mdl-gemini25", json.dumps(["trace_inspector", "webhook_dispatch", "http_request"]), 1, 5, "ready", 1, now_str),
        ],
    )

    # Prompts
    cur.executemany(
        """INSERT INTO prompts (id, workspace_id, name, category, template, system_prompt, variables_json, version, model_id, is_demo, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            ("prm-rag-qa", ws_prod, "Grounded RAG Synthesizer", "RAG", "Context:\n{{context}}\n\nUser Question: {{question}}\n\nProvide a concise, cited answer.", "You are a precise enterprise assistant. Only state facts supported by Context.", json.dumps(["context", "question"]), 3, "mdl-gpt4o", 1, now_str, now_str),
            ("prm-json-extract", ws_prod, "Strict JSON Entity Extractor", "Extraction", "Extract entities (name, org, priority, summary) as valid JSON from:\n\n{{text}}", "Return strictly valid JSON with no markdown fences.", json.dumps(["text"]), 2, "mdl-gemini25", 1, now_str, now_str),
            ("prm-eval-judge", ws_prod, "LLM-as-a-Judge Grader", "Evaluation", "Expected: {{expected}}\nActual: {{actual}}\n\nScore 0-100 and explain briefly.", "You are an impartial evaluation judge.", json.dumps(["expected", "actual"]), 1, "mdl-claude35", 1, now_str, now_str),
        ],
    )

    # Automations
    cur.executemany(
        """INSERT INTO automations (id, workspace_id, name, trigger_type, schedule_cron, webhook_secret, pipeline_id, payload_json, enabled, last_run_at, run_count, is_demo, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            ("aut-nightly-rag", ws_prod, "Nightly Knowledge Verification", "schedule", "0 2 * * *", "", "pip-rag-qa", json.dumps({"text": "Verify RAG retrieval latency and grounding."}), 1, now_str, 14, 1, now_str),
            ("aut-webhook-triage", ws_prod, "Zendesk / PagerDuty Triage Hook", "webhook", "", "whsec_nexora_demo_9f2a", "pip-support-triage", json.dumps({"text": "Incoming webhook ticket"}), 1, now_str, 42, 1, now_str),
        ],
    )

    # Evaluations
    eval_ds = [
        {"input": "How does Nexora handle RAG?", "expected": "Hybrid retrieval combining cosine similarity and keyword boost"},
        {"input": "What happens on HTTP 429 rate limit?", "expected": "Error detection surfaces recovery suggestions and single-node retry"},
    ]
    eval_res = [
        {"input": eval_ds[0]["input"], "actual": "Nexora uses hybrid retrieval with TF-IDF cosine similarity and keyword boosting.", "score": 94, "latency_ms": 420, "cost": 0.0012},
        {"input": eval_ds[1]["input"], "actual": "Nexora detects HTTP 429 and provides recovery suggestions with node-level retry.", "score": 91, "latency_ms": 385, "cost": 0.0010},
    ]
    cur.execute(
        """INSERT INTO evaluations (id, workspace_id, name, pipeline_id, dataset_json, results_json, avg_score, avg_latency_ms, total_cost, status, is_demo, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        ("evl-rag-v3", ws_prod, "RAG Grounding & Recovery Benchmark", "pip-rag-qa", json.dumps(eval_ds), json.dumps(eval_res), 92.5, 402, 0.0022, "completed", 1, now_str),
    )

    # Integrations
    cur.executemany(
        """INSERT INTO integrations (id, workspace_id, name, category, provider, config_json, status, last_tested_at, is_demo, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            ("int-slack", ws_prod, "Slack Incident Alerts", "Messaging", "slack", json.dumps({"channel": "#ai-ops", "mode": "webhook"}), "connected", now_str, 1, now_str),
            ("int-pg", ws_prod, "PostgreSQL Analytics Store", "Database", "postgresql", json.dumps({"host": "db.internal", "database": "nexora_events"}), "connected", now_str, 1, now_str),
            ("int-github", ws_prod, "GitHub Repo Sync", "Developer", "github", json.dumps({"repo": "acme/ai-workflows"}), "connected", now_str, 1, now_str),
            ("int-webhook", ws_prod, "Custom REST Webhook", "API", "webhook", json.dumps({"endpoint": "https://hooks.example.com/nexora"}), "standby", "", 1, now_str),
        ],
    )

    # Seed 14 days of realistic executions (including 2 failures with recovery suggestions)
    exec_rows = []
    pipeline_choices = [
        ("pip-rag-qa", "Enterprise RAG Knowledge Assistant"),
        ("pip-agent-research", "Multi-Agent Research & Synthesis"),
        ("pip-support-triage", "Automated Incident & Support Triage"),
    ]
    for day_offset in range(13, -1, -1):
        day_dt = now - timedelta(days=day_offset)
        runs_today = 3 if day_offset % 3 != 0 else 4
        for j in range(runs_today):
            p_id, p_name = pipeline_choices[(day_offset + j) % len(pipeline_choices)]
            is_fail = (day_offset == 2 and j == 1) or (day_offset == 0 and j == 0)
            status = "failed" if is_fail else "success"
            tokens = 1240 + ((day_offset * 173 + j * 311) % 2400)
            cost = round(tokens * 0.0000045, 5)
            dur = 480 + ((day_offset * 97 + j * 213) % 1350)
            err = "Upstream model timeout after 15000ms (HTTP 504)" if is_fail else ""
            rec = "Switch fallback to Gemini 2.5 Flash or enable Retry node (max_retries=2, backoff=exponential)." if is_fail else ""
            ts = (day_dt - timedelta(hours=j * 2)).strftime("%Y-%m-%dT%H:%M:%SZ")
            traces = [
                {"node_id": "n-in-1", "label": "Input Trigger", "status": "success", "duration_ms": 12, "tokens": 0, "output": {"text": "Sample query"}},
                {"node_id": "n-llm-1", "label": "LLM Execution", "status": status, "duration_ms": dur - 12, "tokens": tokens, "error": err},
            ]
            exec_rows.append(
                (
                    f"exec-{uuid.uuid4().hex[:10]}",
                    ws_prod,
                    p_id,
                    p_name,
                    status,
                    "schedule" if j == 0 else "manual",
                    json.dumps({"query": "Demo execution payload"}),
                    json.dumps({"answer": "Demo synthesized response"} if not is_fail else {}),
                    json.dumps(traces),
                    tokens,
                    cost,
                    dur,
                    err,
                    rec,
                    1,
                    ts,
                )
            )
    cur.executemany(
        """INSERT INTO executions (id, workspace_id, pipeline_id, pipeline_name, status, trigger_type,
           input_json, output_json, node_traces_json, total_tokens, total_cost, duration_ms,
           error_message, recovery_suggestion, is_demo, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        exec_rows,
    )

    # Notifications
    cur.executemany(
        "INSERT INTO notifications (id, workspace_id, title, message, level, read, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            ("ntf-1", ws_prod, "Demo Environment Active", "Sample telemetry is loaded and marked DEMO. Add an API key in Model Center for live LLM calls.", "info", 0, now_str),
            ("ntf-2", ws_prod, "Pipeline Failure Detected", "Automated Incident & Support Triage encountered HTTP 504. Recovery suggestion available.", "warning", 0, now_str),
        ],
    )

    cur.executemany(
        "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
        [
            ("demo_mode", "true"),
            ("default_temperature", "0.3"),
            ("telemetry_retention_days", "30"),
            ("auto_recovery_hints", "true"),
        ],
    )
    conn.commit()
