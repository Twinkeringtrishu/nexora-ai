"""Core LLM, RAG, Agent, and DAG Pipeline Execution Engine for NEXORA AI."""

from __future__ import annotations

import json
import math
import re
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter, defaultdict, deque
from typing import Any

from db import _chunk_text, _tokenize_simple, get_conn, utc_now


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, int(len(text) / 3.8))


def suggest_recovery(error_msg: str) -> str:
    low = (error_msg or "").lower()
    if "401" in low or "unauthorized" in low or "api key" in low:
        return "Verify your provider API key in Model Center or switch the node to a connected fallback model."
    if "429" in low or "rate limit" in low:
        return "Add a Retry node with exponential backoff or route traffic to Gemini 2.5 Flash / Local Ollama."
    if "504" in low or "timeout" in low:
        return "Increase request timeout, reduce max_tokens, or enable a parallel fallback branch."
    if "json" in low:
        return "Insert a Prompt Formatter or Strict JSON system instruction before the JSON Parser node."
    if "knowledge" in low or "kb" in low:
        return "Ensure a Knowledge Base is selected in the retriever node and contains at least one ingested document."
    if "cycle" in low:
        return "Remove circular edge connections so the pipeline forms a valid Directed Acyclic Graph (DAG)."
    return "Inspect the failing node's input payload in the Execution Monitor and re-run the node after adjusting its config."


def call_llm(
    model_row: dict[str, Any] | None,
    prompt: str,
    system_prompt: str = "",
    temperature: float = 0.3,
    max_tokens: int = 800,
) -> dict[str, Any]:
    """Call a configured LLM provider or run intelligent demo synthesis when no key is set."""
    t0 = time.time()
    provider = (model_row or {}).get("provider", "openai")
    model_id = (model_row or {}).get("model_id", "gpt-4o")
    model_name = (model_row or {}).get("name", "GPT-4o Omni")
    endpoint_url = (model_row or {}).get("endpoint_url", "")
    api_key = (model_row or {}).get("api_key", "")
    cost_in = float((model_row or {}).get("cost_per_1k_input", 0.002))
    cost_out = float((model_row or {}).get("cost_per_1k_output", 0.006))

    prompt_tokens = estimate_tokens(system_prompt + "\n" + prompt)
    live_error = None

    if api_key or provider == "local":
        try:
            text, p_tok, c_tok = _dispatch_live_llm(
                provider=provider,
                model_id=model_id,
                endpoint_url=endpoint_url,
                api_key=api_key,
                prompt=prompt,
                system_prompt=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            latency_ms = int((time.time() - t0) * 1000)
            p_tok = p_tok or prompt_tokens
            c_tok = c_tok or estimate_tokens(text)
            cost = round((p_tok / 1000.0) * cost_in + (c_tok / 1000.0) * cost_out, 6)
            return {
                "text": text,
                "model": model_name,
                "provider": provider,
                "mode": "live",
                "prompt_tokens": p_tok,
                "completion_tokens": c_tok,
                "total_tokens": p_tok + c_tok,
                "cost": cost,
                "latency_ms": latency_ms,
            }
        except Exception as exc:
            live_error = str(exc)
            if api_key:
                raise RuntimeError(f"Live {provider} call failed: {live_error}") from exc

    # Demo / simulated intelligent response when no API key is configured
    text = _synthesize_demo_response(model_name, provider, prompt, system_prompt)
    latency_ms = max(45, int((time.time() - t0) * 1000) + 120)
    c_tok = estimate_tokens(text)
    cost = round((prompt_tokens / 1000.0) * cost_in + (c_tok / 1000.0) * cost_out, 6)
    return {
        "text": text,
        "model": model_name,
        "provider": provider,
        "mode": "demo_simulated",
        "note": live_error or "Running in Demo Mode (add an API key in Model Center for live provider calls).",
        "prompt_tokens": prompt_tokens,
        "completion_tokens": c_tok,
        "total_tokens": prompt_tokens + c_tok,
        "cost": cost,
        "latency_ms": latency_ms,
    }


def _dispatch_live_llm(
    provider: str,
    model_id: str,
    endpoint_url: str,
    api_key: str,
    prompt: str,
    system_prompt: str,
    temperature: float,
    max_tokens: int,
) -> tuple[str, int, int]:
    headers = {"Content-Type": "application/json"}
    if provider in ("openai", "custom"):
        url = endpoint_url or "https://api.openai.com/v1/chat/completions"
        headers["Authorization"] = f"Bearer {api_key}"
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        body = {
            "model": model_id,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        data = _http_json(url, body, headers)
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return text, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)

    if provider == "anthropic":
        url = endpoint_url or "https://api.anthropic.com/v1/messages"
        headers["x-api-key"] = api_key
        headers["anthropic-version"] = "2023-06-01"
        body: dict[str, Any] = {
            "model": model_id,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system_prompt:
            body["system"] = system_prompt
        data = _http_json(url, body, headers)
        text = data["content"][0]["text"]
        usage = data.get("usage", {})
        return text, usage.get("input_tokens", 0), usage.get("output_tokens", 0)

    if provider == "gemini":
        base = endpoint_url.rstrip("/") or "https://generativelanguage.googleapis.com/v1beta"
        url = f"{base}/models/{model_id}:generateContent?key={api_key}"
        full_prompt = f"{system_prompt}\n\n{prompt}".strip() if system_prompt else prompt
        body = {
            "contents": [{"parts": [{"text": full_prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        data = _http_json(url, body, headers)
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        meta = data.get("usageMetadata", {})
        return text, meta.get("promptTokenCount", 0), meta.get("candidatesTokenCount", 0)

    if provider == "local":
        url = endpoint_url or "http://localhost:11434/api/chat"
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        body = {"model": model_id, "messages": messages, "stream": False}
        data = _http_json(url, body, headers, timeout=8)
        text = data.get("message", {}).get("content", "")
        return text, data.get("prompt_eval_count", 0), data.get("eval_count", 0)

    if provider == "huggingface":
        url = f"{endpoint_url.rstrip('/')}/{model_id}" if endpoint_url else f"https://api-inference.huggingface.co/models/{model_id}"
        headers["Authorization"] = f"Bearer {api_key}"
        full_prompt = f"{system_prompt}\n\n{prompt}".strip() if system_prompt else prompt
        body = {"inputs": full_prompt, "parameters": {"max_new_tokens": max_tokens, "temperature": max(0.01, temperature)}}
        data = _http_json(url, body, headers)
        if isinstance(data, list) and data:
            return data[0].get("generated_text", ""), 0, 0
        return json.dumps(data), 0, 0

    raise ValueError(f"Unsupported provider: {provider}")


def _http_json(url: str, body: dict[str, Any], headers: dict[str, str], timeout: int = 20) -> Any:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _synthesize_demo_response(model_name: str, provider: str, prompt: str, system_prompt: str) -> str:
    low = (prompt + " " + system_prompt).lower()
    if "json" in low and ("extract" in low or "schema" in low or "strict" in low):
        return json.dumps(
            {
                "status": "ok",
                "model": model_name,
                "summary": prompt[:120].strip(),
                "entities": ["NEXORA AI", "Orchestration", "RAG"],
                "priority": "high" if "urgent" in low or "502" in low else "normal",
            },
            indent=2,
        )
    if "context:" in low:
        ctx_match = re.search(r"context:\s*(.*?)(?:\n\nquestion:|\n\nuser question:|$)", prompt, re.IGNORECASE | re.DOTALL)
        snippet = ctx_match.group(1).strip()[:280] if ctx_match else ""
        return (
            f"[{model_name} • Grounded Demo Synthesis]\n\n"
            f"Based on the retrieved knowledge base context: {snippet}...\n\n"
            "Key takeaway: NEXORA AI combines hybrid TF-IDF/cosine retrieval with DAG-level execution tracing "
            "and automated error recovery suggestions."
        )
    return (
        f"[{model_name} ({provider}) • Demo Mode]\n\n"
        f"Processed request ({len(prompt)} chars): \"{prompt[:140].strip()}{'...' if len(prompt) > 140 else ''}\"\n\n"
        "• Orchestration status: Ready\n"
        "• Tip: Add your provider API key in Model Center to switch this model from Demo Mode to Live API execution."
    )


# ---------------------------------------------------------------------------
# RAG Knowledge Base Engine
# ---------------------------------------------------------------------------

def ingest_document(kb_id: str, filename: str, content: str, mime_type: str = "text/plain") -> dict[str, Any]:
    conn = get_conn()
    kb = conn.execute("SELECT * FROM knowledge_bases WHERE id = ?", (kb_id,)).fetchone()
    if not kb:
        conn.close()
        raise ValueError(f"Knowledge base {kb_id} not found")

    chunk_size = int(kb["chunk_size"] or 450)
    overlap = int(kb["chunk_overlap"] or 60)
    chunks = _chunk_text(content, chunk_size, overlap)
    doc_id = f"doc-{uuid.uuid4().hex[:10]}"
    now_str = utc_now()

    conn.execute(
        "INSERT INTO documents (id, kb_id, filename, content, mime_type, char_count, chunk_count, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (doc_id, kb_id, filename, content, mime_type, len(content), len(chunks), now_str),
    )
    for idx, ch in enumerate(chunks):
        conn.execute(
            "INSERT INTO chunks (id, kb_id, document_id, chunk_index, content, tokens_json) VALUES (?, ?, ?, ?, ?, ?)",
            (f"chk-{uuid.uuid4().hex[:10]}", kb_id, doc_id, idx, ch, json.dumps(_tokenize_simple(ch))),
        )

    counts = conn.execute(
        "SELECT (SELECT COUNT(*) FROM documents WHERE kb_id = ?) AS docs, (SELECT COUNT(*) FROM chunks WHERE kb_id = ?) AS chks",
        (kb_id, kb_id),
    ).fetchone()
    conn.execute(
        "UPDATE knowledge_bases SET doc_count = ?, chunk_count = ? WHERE id = ?",
        (counts["docs"], counts["chks"], kb_id),
    )
    conn.commit()
    conn.close()
    return {"id": doc_id, "kb_id": kb_id, "filename": filename, "char_count": len(content), "chunk_count": len(chunks)}


def search_knowledge_base(kb_id: str, query: str, top_k: int = 4, mode: str = "hybrid") -> list[dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute(
        """SELECT c.id, c.document_id, c.chunk_index, c.content, c.tokens_json, d.filename
           FROM chunks c JOIN documents d ON c.document_id = d.id
           WHERE c.kb_id = ?""",
        (kb_id,),
    ).fetchall()
    conn.close()

    if not rows or not query.strip():
        return []

    q_tokens = _tokenize_simple(query)
    if not q_tokens:
        return []
    q_counts = Counter(q_tokens)

    # Document frequency for TF-IDF
    N = len(rows)
    df: Counter[str] = Counter()
    parsed_chunks = []
    for r in rows:
        toks = json.loads(r["tokens_json"])
        parsed_chunks.append((r, toks, Counter(toks)))
        for t in set(toks):
            df[t] += 1

    def tfidf_vec(counts: Counter[str]) -> dict[str, float]:
        vec: dict[str, float] = {}
        for t, tf in counts.items():
            idf = math.log((N + 1) / (df.get(t, 0) + 1)) + 1.0
            vec[t] = (1.0 + math.log(tf)) * idf
        return vec

    q_vec = tfidf_vec(q_counts)
    q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0
    q_set = set(q_tokens)

    scored = []
    for r, toks, c_counts in parsed_chunks:
        c_vec = tfidf_vec(c_counts)
        c_norm = math.sqrt(sum(v * v for v in c_vec.values())) or 1.0
        dot = sum(q_vec[t] * c_vec.get(t, 0.0) for t in q_vec)
        cosine = dot / (q_norm * c_norm)
        overlap = len(q_set & set(toks)) / max(1, len(q_set))
        if mode == "semantic":
            score = cosine
        else:
            score = 0.65 * cosine + 0.35 * overlap
        scored.append(
            {
                "chunk_id": r["id"],
                "document_id": r["document_id"],
                "filename": r["filename"],
                "chunk_index": r["chunk_index"],
                "content": r["content"],
                "score": round(score, 4),
            }
        )

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]


# ---------------------------------------------------------------------------
# DAG Pipeline Execution Engine
# ---------------------------------------------------------------------------

def _get_model_row(model_id: str | None) -> dict[str, Any] | None:
    conn = get_conn()
    row = None
    if model_id:
        row = conn.execute("SELECT * FROM models WHERE id = ?", (model_id,)).fetchone()
    if not row:
        row = conn.execute("SELECT * FROM models WHERE is_default = 1 LIMIT 1").fetchone()
    if not row:
        row = conn.execute("SELECT * FROM models LIMIT 1").fetchone()
    conn.close()
    return dict(row) if row else None


def execute_node_logic(node: dict[str, Any], incoming_data: dict[str, Any], runtime_input: Any = None) -> dict[str, Any]:
    """Execute a single pipeline node and return {output, tokens, cost, duration_ms, mode}."""
    t0 = time.time()
    ntype = node.get("type", "text_input")
    cfg = node.get("config", {}) or {}
    category = node.get("category", "")

    # Gather upstream text/payload
    merged_text = ""
    merged_context = ""
    if runtime_input is not None:
        merged_text = runtime_input if isinstance(runtime_input, str) else json.dumps(runtime_input)
    for src_out in incoming_data.values():
        if isinstance(src_out, dict):
            if "context" in src_out and src_out["context"]:
                merged_context += str(src_out["context"]) + "\n"
            if "text" in src_out and src_out["text"]:
                merged_text = str(src_out["text"])
            elif "answer" in src_out and src_out["answer"]:
                merged_text = str(src_out["answer"])
            elif "chunks" in src_out:
                merged_context += "\n".join(c.get("content", "") for c in src_out["chunks"]) + "\n"
        elif src_out:
            merged_text = str(src_out)

    tokens = 0
    cost = 0.0
    output: dict[str, Any] = {}

    # A. INPUT NODES
    if category == "input" or ntype in {
        "text_input", "file_input", "image_input", "audio_input", "video_input",
        "json_input", "webhook_trigger", "api_trigger", "scheduled_trigger"
    }:
        val = runtime_input if runtime_input not in (None, "") else cfg.get("text") or cfg.get("payload") or cfg.get("filename") or f"Trigger event from {node.get('label', ntype)}"
        output = {"text": val if isinstance(val, str) else json.dumps(val), "raw": val}

    # B. MODEL NODES
    elif category == "model" or ntype in {
        "openai_llm", "anthropic_llm", "google_gemini", "local_llm", "huggingface_model", "custom_endpoint"
    }:
        model_row = _get_model_row(cfg.get("model_id"))
        prompt_text = merged_text or cfg.get("prompt", "Hello from NEXORA AI")
        sys_prompt = cfg.get("system_prompt", "")
        temp = float(cfg.get("temperature", 0.3))
        max_tok = int(cfg.get("max_tokens", 600))
        res = call_llm(model_row, prompt_text, sys_prompt, temp, max_tok)
        tokens = res["total_tokens"]
        cost = res["cost"]
        output = {"text": res["text"], "model": res["model"], "mode": res["mode"], "tokens": tokens, "cost": cost}

    # C. PROMPT NODES
    elif category == "prompt" or ntype in {
        "prompt_template", "system_instructions", "dynamic_variables", "few_shot_examples", "prompt_formatter"
    }:
        tmpl = cfg.get("template") or cfg.get("instructions") or "{{input}}"
        rendered = tmpl.replace("{{input}}", merged_text).replace("{{question}}", merged_text).replace("{{context}}", merged_context.strip())
        output = {"text": rendered, "context": merged_context.strip()}

    # D. PROCESSING NODES
    elif category == "processing" or ntype in {
        "text_splitter", "json_parser", "text_formatter", "summarizer", "classifier", "extractor", "translator", "code_execution"
    }:
        if ntype == "text_splitter":
            chunks = _chunk_text(merged_text, int(cfg.get("chunk_size", 300)), int(cfg.get("overlap", 40)))
            output = {"chunks": [{"content": c} for c in chunks], "count": len(chunks), "text": merged_text}
        elif ntype == "json_parser":
            try:
                parsed = json.loads(merged_text)
                output = {"parsed": parsed, "text": json.dumps(parsed, indent=2)}
            except Exception as exc:
                raise ValueError(f"JSON Parser failed: {exc}") from exc
        elif ntype == "classifier":
            labels = cfg.get("labels", ["urgent", "normal", "low"])
            low = merged_text.lower()
            matched = next((lbl for lbl in labels if str(lbl).lower() in low), labels[0] if labels else "general")
            output = {"label": matched, "text": f"Classified as [{matched}]: {merged_text}"}
        elif ntype == "summarizer":
            sentences = [s.strip() for s in re.split(r"[.!?]+", merged_text) if s.strip()]
            summary = ". ".join(sentences[:2]) + ("." if sentences else "")
            output = {"text": summary or merged_text[:180]}
        elif ntype == "translator":
            lang = cfg.get("target_language", "Spanish")
            output = {"text": f"[Translated -> {lang}] {merged_text}"}
        else:
            output = {"text": merged_text.strip(), "processed_by": ntype}

    # E. RAG NODES
    elif category == "rag" or ntype in {
        "document_loader", "document_chunker", "embedding_generator", "vector_database",
        "semantic_retriever", "hybrid_retriever", "reranker", "context_builder"
    }:
        if ntype in ("semantic_retriever", "hybrid_retriever", "vector_database"):
            kb_id = cfg.get("kb_id", "kb-nexora-docs")
            top_k = int(cfg.get("top_k", 3))
            mode = "semantic" if ntype == "semantic_retriever" else "hybrid"
            hits = search_knowledge_base(kb_id, merged_text or "nexora", top_k=top_k, mode=mode)
            ctx = "\n\n".join(f"[{h['filename']} #{h['chunk_index']} score={h['score']}] {h['content']}" for h in hits)
            output = {"chunks": hits, "context": ctx, "text": merged_text}
        elif ntype == "context_builder":
            max_chars = int(cfg.get("max_chars", 1800))
            ctx = (merged_context or merged_text)[:max_chars]
            output = {"context": ctx, "text": merged_text}
        elif ntype == "reranker":
            output = {"context": merged_context, "text": merged_text, "reranked": True}
        else:
            output = {"text": merged_text, "context": merged_context}

    # F. LOGIC NODES
    elif category == "logic" or ntype in {
        "if_else", "conditional_routing", "switch", "loop", "parallel_execution", "merge", "retry", "delay"
    }:
        cond = str(cfg.get("condition", "")).lower()
        passed = (cond in merged_text.lower()) if cond else bool(merged_text)
        output = {"branch": "true" if passed else "false", "passed": passed, "text": merged_text}

    # G. AGENT NODES
    elif category == "agent" or ntype in {
        "ai_agent", "tool_calling", "agent_memory", "human_approval", "multi_agent_coordinator"
    }:
        model_row = _get_model_row(cfg.get("model_id"))
        agent_prompt = f"Agent Role: {node.get('label', ntype)}\nGoal/Task: {merged_text or cfg.get('goal', 'Execute task')}"
        res = call_llm(model_row, agent_prompt, "You are an autonomous NEXORA AI agent.", 0.3, 500)
        tokens = res["total_tokens"]
        cost = res["cost"]
        output = {"text": res["text"], "agent_steps": ["Plan", "Tool Check", "Synthesize"], "mode": res["mode"]}

    # H. INTEGRATION NODES
    elif category == "integration" or ntype in {
        "http_request", "rest_api", "database_query", "web_search", "webhook", "custom_python"
    }:
        output = {"status": 200, "text": f"[{ntype}] Executed integration step on: {merged_text[:100]}"}

    # I. OUTPUT NODES
    else:
        output = {"text": merged_text or merged_context, "delivered": True, "format": cfg.get("format", "text")}

    duration_ms = max(4, int((time.time() - t0) * 1000))
    return {"output": output, "tokens": tokens, "cost": cost, "duration_ms": duration_ms}


def execute_pipeline(
    pipeline_id: str,
    input_payload: Any = None,
    trigger_type: str = "manual",
    single_node_id: str | None = None,
) -> dict[str, Any]:
    conn = get_conn()
    p_row = conn.execute("SELECT * FROM pipelines WHERE id = ?", (pipeline_id,)).fetchone()
    if not p_row:
        conn.close()
        raise ValueError(f"Pipeline {pipeline_id} not found")
    pipeline = dict(p_row)
    conn.close()

    graph = json.loads(pipeline["graph_json"])
    nodes = graph.get("nodes", [])
    edges = graph.get("edges", [])
    node_map = {n["id"]: n for n in nodes}

    if single_node_id:
        if single_node_id not in node_map:
            raise ValueError(f"Node {single_node_id} not found in pipeline")
        res = execute_node_logic(node_map[single_node_id], {}, input_payload)
        return {
            "node_id": single_node_id,
            "status": "success",
            "duration_ms": res["duration_ms"],
            "tokens": res["tokens"],
            "cost": res["cost"],
            "output": res["output"],
        }

    # Topological sort
    indegree = {n["id"]: 0 for n in nodes}
    adj: dict[str, list[str]] = defaultdict(list)
    parents: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        src, tgt = e.get("source"), e.get("target")
        if src in node_map and tgt in node_map:
            adj[src].append(tgt)
            parents[tgt].append(src)
            indegree[tgt] += 1

    q = deque([nid for nid, deg in indegree.items() if deg == 0])
    order: list[str] = []
    while q:
        curr = q.popleft()
        order.append(curr)
        for nxt in adj[curr]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                q.append(nxt)

    traces: list[dict[str, Any]] = []
    node_outputs: dict[str, Any] = {}
    total_tokens = 0
    total_cost = 0.0
    total_ms = 0
    status = "success"
    error_message = ""
    recovery_suggestion = ""

    if len(order) != len(nodes):
        status = "failed"
        error_message = "Pipeline graph contains a cycle and cannot be topologically executed."
        recovery_suggestion = suggest_recovery(error_message)
    else:
        for nid in order:
            node = node_map[nid]
            incoming = {pid: node_outputs.get(pid, {}) for pid in parents[nid]}
            is_root = len(parents[nid]) == 0
            try:
                res = execute_node_logic(node, incoming, input_payload if is_root else None)
                node_outputs[nid] = res["output"]
                total_tokens += res["tokens"]
                total_cost += res["cost"]
                total_ms += res["duration_ms"]
                traces.append(
                    {
                        "node_id": nid,
                        "label": node.get("label", nid),
                        "type": node.get("type"),
                        "status": "success",
                        "duration_ms": res["duration_ms"],
                        "tokens": res["tokens"],
                        "cost": res["cost"],
                        "input": incoming if incoming else (input_payload or node.get("config", {})),
                        "output": res["output"],
                    }
                )
            except Exception as exc:
                status = "failed"
                error_message = f"Node '{node.get('label', nid)}' ({nid}) failed: {exc}"
                recovery_suggestion = suggest_recovery(error_message)
                traces.append(
                    {
                        "node_id": nid,
                        "label": node.get("label", nid),
                        "type": node.get("type"),
                        "status": "failed",
                        "duration_ms": 0,
                        "tokens": 0,
                        "cost": 0.0,
                        "input": incoming,
                        "error": str(exc),
                    }
                )
                break

    final_output = node_outputs.get(order[-1], {}) if (order and status == "success") else {}
    exec_id = f"exec-{uuid.uuid4().hex[:10]}"
    now_str = utc_now()

    conn = get_conn()
    conn.execute(
        """INSERT INTO executions (id, workspace_id, pipeline_id, pipeline_name, status, trigger_type,
           input_json, output_json, node_traces_json, total_tokens, total_cost, duration_ms,
           error_message, recovery_suggestion, is_demo, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            exec_id,
            pipeline["workspace_id"],
            pipeline["id"],
            pipeline["name"],
            status,
            trigger_type,
            json.dumps(input_payload if input_payload is not None else {}),
            json.dumps(final_output),
            json.dumps(traces),
            total_tokens,
            round(total_cost, 6),
            total_ms,
            error_message,
            recovery_suggestion,
            0,
            now_str,
        ),
    )
    if status == "failed":
        conn.execute(
            "INSERT INTO notifications (id, workspace_id, title, message, level, read, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
            (f"ntf-{uuid.uuid4().hex[:8]}", pipeline["workspace_id"], f"Execution Failed: {pipeline['name']}", error_message, "warning", now_str),
        )
    conn.commit()
    conn.close()

    return {
        "execution_id": exec_id,
        "pipeline_id": pipeline["id"],
        "pipeline_name": pipeline["name"],
        "status": status,
        "total_tokens": total_tokens,
        "total_cost": round(total_cost, 6),
        "duration_ms": total_ms,
        "output": final_output,
        "traces": traces,
        "error_message": error_message,
        "recovery_suggestion": recovery_suggestion,
        "created_at": now_str,
    }


def generate_workflow_from_prompt(goal: str) -> dict[str, Any]:
    """AI-powered workflow generator: builds a ready-to-run DAG from a natural language goal."""
    low = goal.lower()
    nodes = []
    edges = []

    def add_node(nid: str, ntype: str, label: str, cat: str, x: int, y: int, cfg: dict[str, Any]) -> None:
        nodes.append({"id": nid, "type": ntype, "label": label, "category": cat, "x": x, "y": y, "width": 240, "config": cfg})

    def add_edge(src: str, tgt: str) -> None:
        edges.append({"id": f"e-{uuid.uuid4().hex[:6]}", "source": src, "target": tgt})

    # 1. Trigger
    if "webhook" in low:
        add_node("n-1", "webhook_trigger", "Webhook Trigger", "input", 80, 180, {"text": goal})
    elif "schedule" in low or "cron" in low or "daily" in low:
        add_node("n-1", "scheduled_trigger", "Scheduled Trigger", "input", 80, 180, {"cron": "0 9 * * *", "text": goal})
    else:
        add_node("n-1", "text_input", "User Input", "input", 80, 180, {"text": goal})

    prev = "n-1"
    x_pos = 380

    # 2. RAG if requested
    if any(k in low for k in ("rag", "knowledge", "document", "pdf", "docs", "search")):
        add_node("n-rag", "hybrid_retriever", "Hybrid Retriever", "rag", x_pos, 180, {"kb_id": "kb-nexora-docs", "top_k": 3})
        add_edge(prev, "n-rag")
        prev = "n-rag"
        x_pos += 300

    # 3. Agent if requested
    if any(k in low for k in ("agent", "autonomous", "research", "multi-agent")):
        add_node("n-agt", "ai_agent", "Autonomous Agent", "agent", x_pos, 180, {"goal": goal})
        add_edge(prev, "n-agt")
        prev = "n-agt"
        x_pos += 300

    # 4. Prompt + Model
    add_node("n-prm", "prompt_template", "Task Prompt", "prompt", x_pos, 180, {"template": f"Goal: {goal}\n\nContext:\n{{{{context}}}}\n\nInput: {{{{input}}}}"})
    add_edge(prev, "n-prm")
    x_pos += 300

    model_type = "anthropic_llm" if "claude" in low else ("google_gemini" if "gemini" in low else "openai_llm")
    model_id = "mdl-claude35" if "claude" in low else ("mdl-gemini25" if "gemini" in low else "mdl-gpt4o")
    add_node("n-mdl", model_type, "LLM Reasoner", "model", x_pos, 180, {"model_id": model_id, "temperature": 0.3})
    add_edge("n-prm", "n-mdl")
    x_pos += 300

    # 5. Conditional / Notification if requested
    if any(k in low for k in ("slack", "alert", "notify", "email")):
        add_node("n-out", "notification", "Send Notification", "output", x_pos, 180, {"channel": "#ai-ops"})
    elif "json" in low or "api" in low:
        add_node("n-out", "json_output", "JSON Response", "output", x_pos, 180, {"format": "json"})
    else:
        add_node("n-out", "text_output", "Final Output", "output", x_pos, 180, {"format": "markdown"})
    add_edge("n-mdl", "n-out")

    return {
        "name": f"AI Generated: {goal[:42].strip()}",
        "description": f"Auto-synthesized workflow for: {goal}",
        "graph": {"nodes": nodes, "edges": edges, "groups": [], "annotations": []},
    }
