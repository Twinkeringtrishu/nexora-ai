import { api, esc, openModal, closeModal, state, toast } from "./api.js";
import { renderBarChart, renderHorizontalBars, renderLineChart, renderStackedSuccessChart } from "./charts.js";

export async function renderOverview(root, navigate) {
  const data = await api("/api/overview");
  const k = data.kpis;
  document.getElementById("demo-pill")?.classList.toggle("hidden", !data.has_demo_data);

  root.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">Command Overview ${data.has_demo_data ? `<span class="badge badge-warning">DEMO TELEMETRY INCLUDED</span>` : ""}</h1>
        <p class="page-subtitle">Real-time orchestration, model consumption, and execution health across your workspace.</p>
      </div>
      <div class="flex-row">
        <button class="btn btn-sm btn-primary" data-qa="new-pip">+ Create Pipeline</button>
        <button class="btn btn-sm btn-cyan" data-qa="ai-gen">✨ Generate with AI</button>
        <button class="btn btn-sm" data-qa="new-agt">+ AI Agent</button>
        <button class="btn btn-sm" data-qa="playground">Playground</button>
        <button class="btn btn-sm" data-qa="upload-doc">Upload Docs</button>
        <button class="btn btn-sm" data-qa="connect-mdl">Connect Model</button>
      </div>
    </div>

    <div class="grid-4">
      <div class="kpi-card"><div class="kpi-label">Total Executions</div><div class="kpi-value">${k.total_executions}</div><div class="kpi-meta">${k.success_rate}% success rate</div></div>
      <div class="kpi-card"><div class="kpi-label">Active Pipelines</div><div class="kpi-value">${k.active_pipelines}</div><div class="kpi-meta">${k.available_agents} agents ready</div></div>
      <div class="kpi-card"><div class="kpi-label">Token Consumption</div><div class="kpi-value">${k.total_tokens.toLocaleString()}</div><div class="kpi-meta">${k.connected_models} connected models</div></div>
      <div class="kpi-card"><div class="kpi-label">Est. API Expenditure</div><div class="kpi-value">$${k.estimated_cost.toFixed(4)}</div><div class="kpi-meta">Avg latency: ${k.avg_execution_ms}ms</div></div>
    </div>

    <div class="grid-3 mt-16">
      <div class="card"><div class="card-title">Daily Executions</div>${renderLineChart(data.daily_series, "executions", "#8B5CF6")}</div>
      <div class="card"><div class="card-title">Token Consumption</div>${renderBarChart(data.daily_series, "tokens", "#06B6D4")}</div>
      <div class="card"><div class="card-title">API Expenditure ($)</div>${renderLineChart(data.daily_series, "cost", "#EC4899")}</div>
      <div class="card"><div class="card-title">Execution Latency (ms)</div>${renderLineChart(data.daily_series, "avg_latency", "#3B82F6", "ms")}</div>
      <div class="card"><div class="card-title">Success vs Failure</div>${renderStackedSuccessChart(data.daily_series)}</div>
      <div class="card"><div class="card-title">Model Usage</div>${renderHorizontalBars(data.model_usage, "name", "calls", "#8B5CF6")}</div>
    </div>

    <div class="grid-3 mt-16">
      <div class="card">
        <div class="card-title">Popular Workflows</div>
        ${renderHorizontalBars(data.popular_workflows, "name", "runs", "#06B6D4")}
      </div>
      <div class="card">
        <div class="card-title">Recent Activity</div>
        ${data.recent_activity.slice(0, 5).map((e) => `
          <div style="display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid rgba(255,255,255,0.05);font-size:12px;">
            <span>${esc(e.pipeline_name)} ${e.is_demo ? '<span class="muted">(demo)</span>' : ""}</span>
            <span class="badge ${e.status === "success" ? "badge-success" : "badge-danger"}">${esc(e.status)}</span>
          </div>
        `).join("")}
      </div>
      <div class="card">
        <div class="card-title">Recent Failures &amp; Recovery</div>
        ${data.recent_failures.length ? data.recent_failures.map((f) => `
          <div style="padding:7px 0;border-bottom:1px solid rgba(255,255,255,0.05);font-size:12px;">
            <div style="color:#F87171;font-weight:600;">${esc(f.pipeline_name)}</div>
            <div class="muted">${esc(f.error_message)}</div>
            <div style="color:#67E8F9;font-size:11px;margin-top:2px;">💡 ${esc(f.recovery_suggestion)}</div>
          </div>
        `).join("") : `<div class="muted">No recent failures!</div>`}
      </div>
    </div>
  `;

  root.querySelectorAll("[data-qa]").forEach((btn) => {
    btn.onclick = () => {
      const qa = btn.dataset.qa;
      if (qa === "new-pip" || qa === "ai-gen") navigate("studio");
      else if (qa === "new-agt") navigate("agents");
      else if (qa === "playground") navigate("playground");
      else if (qa === "upload-doc") navigate("knowledge");
      else if (qa === "connect-mdl") navigate("models");
    };
  });
}

export async function renderPlayground(root) {
  const [{ models }, { knowledge_bases }] = await Promise.all([api("/api/models"), api("/api/knowledge-bases")]);
  root.innerHTML = `
    <div class="page-header">
      <div><h1 class="page-title">AI Playground</h1><p class="page-subtitle">Chat, compare multiple LLMs side-by-side, and ground answers with Knowledge Hub RAG.</p></div>
    </div>
    <div class="grid-3">
      <div class="card">
        <div class="card-title">Configuration</div>
        <div class="field"><label>Select Model(s) (Ctrl/Cmd+Click to compare)</label>
          <select id="pg-models" class="select" multiple style="height:110px;">
            ${models.map((m, i) => `<option value="${esc(m.id)}" ${i === 0 ? "selected" : ""}>${esc(m.name)} (${esc(m.provider)})</option>`).join("")}
          </select>
        </div>
        <div class="field"><label>RAG Knowledge Base (Optional)</label>
          <select id="pg-kb" class="select">
            <option value="">None (Direct LLM)</option>
            ${knowledge_bases.map((k) => `<option value="${esc(k.id)}">${esc(k.name)} (${k.chunk_count} chunks)</option>`).join("")}
          </select>
        </div>
        <div class="field"><label>System Prompt</label><textarea id="pg-sys" class="textarea" style="min-height:70px;">You are NEXORA AI, an expert technical assistant.</textarea></div>
        <div class="grid-2">
          <div class="field"><label>Temperature</label><input id="pg-temp" type="number" step="0.1" min="0" max="1.5" class="input" value="0.3" /></div>
          <div class="field"><label>Max Tokens</label><input id="pg-max" type="number" class="input" value="600" /></div>
        </div>
      </div>

      <div class="card" style="grid-column:span 2;display:flex;flex-direction:column;">
        <div class="card-title">Conversational &amp; Comparison Output</div>
        <div id="pg-out" style="flex:1;min-height:280px;max-height:440px;overflow-y:auto;display:flex;flex-direction:column;gap:12px;margin-bottom:12px;">
          <div class="muted">Enter a prompt below to run single-model chat or multi-model comparison.</div>
        </div>
        <div class="flex-row">
          <textarea id="pg-prompt" class="textarea" style="flex:1;min-height:58px;" placeholder="Ask anything or test a prompt across multiple models..."></textarea>
          <button id="pg-send" class="btn btn-primary" style="height:58px;">Send ▶</button>
        </div>
      </div>
    </div>
  `;

  document.getElementById("pg-send").onclick = async () => {
    const prompt = document.getElementById("pg-prompt").value.trim();
    if (!prompt) return;
    const selModels = Array.from(document.getElementById("pg-models").selectedOptions).map((o) => o.value);
    const kb_id = document.getElementById("pg-kb").value || null;
    const out = document.getElementById("pg-out");
    out.innerHTML = `<div class="muted">Running inference across ${selModels.length || 1} model(s)...</div>`;
    try {
      const res = await api("/api/playground/chat", {
        method: "POST",
        body: JSON.stringify({
          prompt,
          system_prompt: document.getElementById("pg-sys").value,
          temperature: parseFloat(document.getElementById("pg-temp").value || "0.3"),
          max_tokens: parseInt(document.getElementById("pg-max").value || "600", 10),
          model_ids: selModels,
          kb_id,
        }),
      });
      out.innerHTML = `
        ${res.rag_hits?.length ? `<div class="badge badge-cyan">RAG Grounded: ${res.rag_hits.length} chunks retrieved</div>` : ""}
        <div class="${res.responses.length > 1 ? "grid-2" : ""}">
          ${res.responses.map((r) => `
            <div class="card" style="background:rgba(8,10,24,0.7);">
              <div class="card-title">
                <span>${esc(r.model)}</span>
                <span class="badge ${r.mode === "live" ? "badge-success" : "badge-warning"}">${esc(r.mode)}</span>
              </div>
              <pre class="code-box" style="border:none;padding:0;background:transparent;">${esc(r.text)}</pre>
              <div class="muted mt-12" style="font-size:11px;">${r.total_tokens} tokens • $${r.cost} • ${r.latency_ms}ms</div>
            </div>
          `).join("")}
        </div>
      `;
    } catch (err) {
      out.innerHTML = `<div class="badge badge-danger">${esc(err.message)}</div>`;
    }
  };
}

export async function renderAgents(root) {
  const [{ agents }, { models }] = await Promise.all([api("/api/agents"), api("/api/models")]);
  root.innerHTML = `
    <div class="page-header">
      <div><h1 class="page-title">Agent Laboratory</h1><p class="page-subtitle">Design autonomous AI agents with tools, memory, and multi-agent collaboration.</p></div>
      <div class="flex-row">
        <button id="agt-collab-btn" class="btn btn-cyan">🕸️ Multi-Agent Collaboration</button>
        <button id="agt-new-btn" class="btn btn-primary">+ Create Agent</button>
      </div>
    </div>
    <div class="grid-3">
      ${agents.map((a) => `
        <div class="card">
          <div class="card-title">
            <span>🤖 ${esc(a.name)}</span>
            <span class="badge badge-violet">${esc(a.role)}</span>
          </div>
          <p class="muted" style="font-size:12.5px;margin-bottom:10px;">${esc(a.goal)}</p>
          <div class="flex-row mb-12">
            ${(a.tools || []).map((t) => `<span class="badge badge-cyan">${esc(t)}</span>`).join("")}
          </div>
          <div class="flex-row">
            <button class="btn btn-sm btn-primary" data-run-agt="${esc(a.id)}">▶ Run Agent</button>
            <button class="btn btn-sm btn-danger" data-del-agt="${esc(a.id)}">Delete</button>
          </div>
        </div>
      `).join("")}
    </div>
    <div id="agt-run-panel" class="card mt-16 hidden"></div>
  `;

  root.querySelectorAll("[data-run-agt]").forEach((btn) => {
    btn.onclick = () => {
      openModal("Run Autonomous Agent", `<div class="field"><label>Task / Objective</label><textarea id="agt-task" class="textarea" placeholder="What should this agent accomplish?"></textarea></div><button id="agt-go" class="btn btn-primary">Execute Agent</button>`, () => {
        document.getElementById("agt-go").onclick = async () => {
          const task = document.getElementById("agt-task").value.trim() || "Analyze platform health";
          closeModal();
          const panel = document.getElementById("agt-run-panel");
          panel.classList.remove("hidden");
          panel.innerHTML = `<div class="muted">Agent executing reasoning &amp; tool loop...</div>`;
          const res = await api(`/api/agents/${btn.dataset.runAgt}/run`, { method: "POST", body: JSON.stringify({ task }) });
          panel.innerHTML = `
            <div class="card-title">Agent Execution: ${esc(res.agent)}</div>
            <div class="mb-12">${res.steps.map((s) => `<div style="font-size:12px;margin-bottom:4px;"><span class="badge badge-violet">Step ${s.step}</span> <strong>${esc(s.action)}</strong> — <span class="muted">${esc(s.detail)}</span></div>`).join("")}</div>
            <pre class="code-box">${esc(res.result.text)}</pre>
          `;
        };
      });
    };
  });

  root.querySelectorAll("[data-del-agt]").forEach((btn) => {
    btn.onclick = async () => { await api(`/api/agents/${btn.dataset.delAgt}`, { method: "DELETE" }); toast("Agent deleted"); renderAgents(root); };
  });

  document.getElementById("agt-new-btn").onclick = () => {
    openModal("Create AI Agent", `
      <div class="field"><label>Name</label><input id="na-name" class="input" placeholder="e.g. Data Analyst Agent" /></div>
      <div class="field"><label>Role</label><input id="na-role" class="input" placeholder="e.g. SQL & BI Specialist" /></div>
      <div class="field"><label>Goal</label><textarea id="na-goal" class="textarea"></textarea></div>
      <div class="field"><label>Model</label><select id="na-mdl" class="select">${models.map((m) => `<option value="${esc(m.id)}">${esc(m.name)}</option>`).join("")}</select></div>
      <button id="na-save" class="btn btn-primary">Create Agent</button>
    `, () => {
      document.getElementById("na-save").onclick = async () => {
        await api("/api/agents", {
          method: "POST",
          body: JSON.stringify({
            name: document.getElementById("na-name").value.trim() || "Custom Agent",
            role: document.getElementById("na-role").value.trim() || "Specialist",
            goal: document.getElementById("na-goal").value.trim() || "Assist user",
            model_id: document.getElementById("na-mdl").value,
          }),
        });
        closeModal();
        toast("Agent created");
        renderAgents(root);
      };
    });
  };

  document.getElementById("agt-collab-btn").onclick = () => {
    openModal("Multi-Agent Collaboration", `<div class="field"><label>Shared Mission / Topic</label><textarea id="col-topic" class="textarea" placeholder="e.g. Design a zero-downtime RAG migration plan"></textarea></div><button id="col-go" class="btn btn-cyan">Start Collaboration</button>`, () => {
      document.getElementById("col-go").onclick = async () => {
        const topic = document.getElementById("col-topic").value.trim() || "Enterprise AI Architecture";
        closeModal();
        const panel = document.getElementById("agt-run-panel");
        panel.classList.remove("hidden");
        panel.innerHTML = `<div class="muted">Running multi-agent handoff...</div>`;
        const res = await api("/api/agents/collaborate", { method: "POST", body: JSON.stringify({ topic }) });
        panel.innerHTML = `
          <div class="card-title">Multi-Agent Transcript: ${esc(res.topic)}</div>
          ${res.transcript.map((t) => `<div class="card mb-12"><div class="card-title"><span>🤖 ${esc(t.agent)}</span><span class="badge badge-cyan">${esc(t.role)}</span></div><pre class="code-box">${esc(t.message)}</pre></div>`).join("")}
        `;
      };
    });
  };
}

export async function renderKnowledge(root) {
  const { knowledge_bases } = await api("/api/knowledge-bases");
  const activeKb = knowledge_bases[0];
  root.innerHTML = `
    <div class="page-header">
      <div><h1 class="page-title">Knowledge Hub (RAG)</h1><p class="page-subtitle">Manage vector knowledge bases, ingest documents, and test hybrid semantic retrieval.</p></div>
      <button id="kb-new" class="btn btn-primary">+ New Knowledge Base</button>
    </div>
    <div class="grid-2">
      <div class="card">
        <div class="card-title">Knowledge Bases</div>
        ${knowledge_bases.map((k) => `
          <div class="card mb-12" style="background:rgba(8,10,24,0.65);">
            <div class="card-title"><span>📚 ${esc(k.name)}</span><span class="badge badge-cyan">${k.doc_count} docs • ${k.chunk_count} chunks</span></div>
            <p class="muted" style="font-size:12px;margin-bottom:8px;">${esc(k.description)}</p>
            <div class="flex-row">
              <button class="btn btn-sm btn-primary" data-up-kb="${esc(k.id)}">+ Upload / Paste Document</button>
            </div>
            <div class="mt-12" style="font-size:11.5px;">
              ${(k.documents || []).map((d) => `<div class="muted">• ${esc(d.filename)} (${d.chunk_count} chunks, ${d.char_count} chars)</div>`).join("")}
            </div>
          </div>
        `).join("")}
      </div>

      <div class="card">
        <div class="card-title">Live Semantic &amp; Hybrid Search Tester</div>
        <div class="field"><label>Target Knowledge Base</label>
          <select id="kb-search-id" class="select">${knowledge_bases.map((k) => `<option value="${esc(k.id)}">${esc(k.name)}</option>`).join("")}</select>
        </div>
        <div class="field"><label>Retrieval Mode</label>
          <select id="kb-search-mode" class="select"><option value="hybrid">Hybrid (TF-IDF Cosine + Keyword Boost)</option><option value="semantic">Semantic Cosine</option></select>
        </div>
        <div class="flex-row mb-12">
          <input id="kb-q" class="input" style="flex:1;" placeholder="Search knowledge base..." value="How does Nexora handle error recovery?" />
          <button id="kb-go" class="btn btn-cyan">Search</button>
        </div>
        <div id="kb-hits"></div>
      </div>
    </div>
  `;

  document.getElementById("kb-new").onclick = () => {
    openModal("Create Knowledge Base", `<div class="field"><label>Name</label><input id="nkb-name" class="input" /></div><div class="field"><label>Description</label><input id="nkb-desc" class="input" /></div><button id="nkb-save" class="btn btn-primary">Create</button>`, () => {
      document.getElementById("nkb-save").onclick = async () => {
        await api("/api/knowledge-bases", { method: "POST", body: JSON.stringify({ name: document.getElementById("nkb-name").value || "New KB", description: document.getElementById("nkb-desc").value }) });
        closeModal(); toast("Knowledge Base created"); renderKnowledge(root);
      };
    });
  };

  root.querySelectorAll("[data-up-kb]").forEach((b) => {
    b.onclick = () => {
      openModal("Ingest Document", `
        <div class="field"><label>Filename</label><input id="doc-fn" class="input" value="custom_notes.md" /></div>
        <div class="field"><label>Or Choose Local File</label><input id="doc-file" type="file" class="input" /></div>
        <div class="field"><label>Document Content</label><textarea id="doc-txt" class="textarea" style="min-height:140px;" placeholder="Paste text or markdown to chunk & index..."></textarea></div>
        <button id="doc-save" class="btn btn-primary">Chunk &amp; Index</button>
      `, () => {
        document.getElementById("doc-file").onchange = async (e) => {
          const f = e.target.files[0];
          if (f) {
            document.getElementById("doc-fn").value = f.name;
            document.getElementById("doc-txt").value = await f.text();
          }
        };
        document.getElementById("doc-save").onclick = async () => {
          const res = await api(`/api/knowledge-bases/${b.dataset.upKb}/documents`, {
            method: "POST",
            body: JSON.stringify({ filename: document.getElementById("doc-fn").value, content: document.getElementById("doc-txt").value }),
          });
          closeModal(); toast(`Indexed ${res.chunk_count} chunks from ${res.filename}`); renderKnowledge(root);
        };
      });
    };
  });

  const runSearch = async () => {
    const kid = document.getElementById("kb-search-id").value;
    if (!kid) return;
    const res = await api(`/api/knowledge-bases/${kid}/search`, {
      method: "POST",
      body: JSON.stringify({ query: document.getElementById("kb-q").value, mode: document.getElementById("kb-search-mode").value, top_k: 4 }),
    });
    document.getElementById("kb-hits").innerHTML = (res.hits || []).map((h) => `
      <div class="card mb-12" style="background:rgba(8,10,24,0.75);">
        <div class="card-title"><span class="mono" style="font-size:12px;">${esc(h.filename)} #${h.chunk_index}</span><span class="badge badge-success">Score: ${h.score}</span></div>
        <div style="font-size:12px;color:var(--text-secondary);">${esc(h.content)}</div>
      </div>
    `).join("") || `<div class="muted">No matching chunks found.</div>`;
  };
  document.getElementById("kb-go").onclick = runSearch;
  if (activeKb) runSearch();
}

export async function renderPrompts(root) {
  const [{ prompts }, { models }] = await Promise.all([api("/api/prompts"), api("/api/models")]);
  root.innerHTML = `
    <div class="page-header">
      <div><h1 class="page-title">Prompt Studio</h1><p class="page-subtitle">Versioned prompt engineering, dynamic variable binding, and live model testing.</p></div>
      <button id="prm-new" class="btn btn-primary">+ New Prompt Template</button>
    </div>
    <div class="grid-2">
      ${prompts.map((p) => `
        <div class="card">
          <div class="card-title"><span>✍️ ${esc(p.name)}</span><span class="badge badge-violet">v${p.version} • ${esc(p.category)}</span></div>
          <pre class="code-box mb-12">${esc(p.template)}</pre>
          <div class="flex-row">
            <button class="btn btn-sm btn-cyan" data-test-prm="${esc(p.id)}">▶ Test Prompt</button>
            <button class="btn btn-sm btn-danger" data-del-prm="${esc(p.id)}">Delete</button>
          </div>
        </div>
      `).join("")}
    </div>
  `;

  document.getElementById("prm-new").onclick = () => {
    openModal("New Prompt Template", `
      <div class="field"><label>Name</label><input id="np-n" class="input" /></div>
      <div class="field"><label>Category</label><input id="np-c" class="input" value="General" /></div>
      <div class="field"><label>Template (use {{var}})</label><textarea id="np-t" class="textarea">Summarize the following:\n\n{{text}}</textarea></div>
      <button id="np-s" class="btn btn-primary">Save Prompt</button>
    `, () => {
      document.getElementById("np-s").onclick = async () => {
        const tmpl = document.getElementById("np-t").value;
        const vars = Array.from(tmpl.matchAll(/\{\{(\w+)\}\}/g)).map((m) => m[1]);
        await api("/api/prompts", { method: "POST", body: JSON.stringify({ name: document.getElementById("np-n").value || "Untitled Prompt", category: document.getElementById("np-c").value, template: tmpl, variables: vars }) });
        closeModal(); toast("Prompt saved"); renderPrompts(root);
      };
    });
  };

  root.querySelectorAll("[data-test-prm]").forEach((b) => {
    b.onclick = () => {
      const p = prompts.find((x) => x.id === b.dataset.testPrm);
      openModal(`Test: ${p.name}`, `
        <div class="field"><label>Model</label><select id="tp-mdl" class="select">${models.map((m) => `<option value="${esc(m.id)}">${esc(m.name)}</option>`).join("")}</select></div>
        ${(p.variables || []).map((v) => `<div class="field"><label>${esc(v)}</label><input class="input tp-var" data-var="${esc(v)}" value="Sample ${esc(v)}" /></div>`).join("")}
        <button id="tp-go" class="btn btn-primary mb-12">Run Test</button>
        <div id="tp-res"></div>
      `, () => {
        document.getElementById("tp-go").onclick = async () => {
          const vars = {};
          document.querySelectorAll(".tp-var").forEach((inp) => { vars[inp.dataset.var] = inp.value; });
          const res = await api(`/api/prompts/${p.id}/test`, { method: "POST", body: JSON.stringify({ model_id: document.getElementById("tp-mdl").value, variables: vars }) });
          document.getElementById("tp-res").innerHTML = `<pre class="code-box">${esc(res.result.text)}</pre>`;
        };
      });
    };
  });

  root.querySelectorAll("[data-del-prm]").forEach((b) => {
    b.onclick = async () => { await api(`/api/prompts/${b.dataset.delPrm}`, { method: "DELETE" }); renderPrompts(root); };
  });
}
