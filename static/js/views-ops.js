import { api, esc, openModal, closeModal, state, toast } from "./api.js";
import { renderHorizontalBars } from "./charts.js";

export async function renderModels(root) {
  const { models } = await api("/api/models");
  root.innerHTML = `
    <div class="page-header">
      <div><h1 class="page-title">Model Center</h1><p class="page-subtitle">Connect OpenAI, Anthropic, Gemini, Hugging Face, Local Ollama, or Custom OpenAI-compatible endpoints.</p></div>
      <button id="mdl-add" class="btn btn-primary">+ Connect Model</button>
    </div>
    <div class="grid-3">
      ${models.map((m) => `
        <div class="card">
          <div class="card-title">
            <span>🧠 ${esc(m.name)}</span>
            <span class="badge ${m.has_key ? "badge-success" : "badge-warning"}">${m.has_key ? "live key" : esc(m.status)}</span>
          </div>
          <div class="muted" style="font-size:12px;margin-bottom:8px;">Provider: <strong>${esc(m.provider)}</strong> • ID: <span class="mono">${esc(m.model_id)}</span></div>
          <div class="muted" style="font-size:11.5px;margin-bottom:10px;">In: $${m.cost_per_1k_input}/1K • Out: $${m.cost_per_1k_output}/1K • Key: <span class="mono">${esc(m.api_key || "Demo Mode")}</span></div>
          <div class="flex-row">
            <button class="btn btn-sm btn-cyan" data-test-mdl="${esc(m.id)}">Test</button>
            <button class="btn btn-sm" data-key-mdl="${esc(m.id)}">Set API Key</button>
            <button class="btn btn-sm btn-danger" data-del-mdl="${esc(m.id)}">Remove</button>
          </div>
        </div>
      `).join("")}
    </div>
  `;

  document.getElementById("mdl-add").onclick = () => {
    openModal("Connect LLM Provider", `
      <div class="field"><label>Display Name</label><input id="nm-name" class="input" placeholder="e.g. Groq Llama 3.3 70B" /></div>
      <div class="field"><label>Provider</label>
        <select id="nm-prov" class="select">
          <option value="openai">OpenAI</option><option value="anthropic">Anthropic</option>
          <option value="gemini">Google Gemini</option><option value="local">Local (Ollama)</option>
          <option value="huggingface">Hugging Face</option><option value="custom">Custom OpenAI-Compatible</option>
        </select>
      </div>
      <div class="field"><label>Model ID</label><input id="nm-id" class="input" placeholder="e.g. gpt-4o" /></div>
      <div class="field"><label>Endpoint URL (optional)</label><input id="nm-url" class="input" placeholder="https://api.openai.com/v1/chat/completions" /></div>
      <div class="field"><label>API Key (optional — leave blank for Demo Mode)</label><input id="nm-key" type="password" class="input" /></div>
      <button id="nm-save" class="btn btn-primary">Connect Model</button>
    `, () => {
      document.getElementById("nm-save").onclick = async () => {
        await api("/api/models", {
          method: "POST",
          body: JSON.stringify({
            name: document.getElementById("nm-name").value || "Custom Model",
            provider: document.getElementById("nm-prov").value,
            model_id: document.getElementById("nm-id").value || "gpt-4o",
            endpoint_url: document.getElementById("nm-url").value,
            api_key: document.getElementById("nm-key").value,
          }),
        });
        closeModal(); toast("Model connected"); renderModels(root);
      };
    });
  };

  root.querySelectorAll("[data-test-mdl]").forEach((b) => {
    b.onclick = async () => {
      try {
        const res = await api(`/api/models/${b.dataset.testMdl}/test`, { method: "POST", body: JSON.stringify({}) });
        toast(`Model responded (${res.mode}) in ${res.latency_ms}ms`);
      } catch (err) { toast(err.message, true); }
    };
  });
  root.querySelectorAll("[data-key-mdl]").forEach((b) => {
    b.onclick = () => {
      openModal("Update API Key", `<div class="field"><label>API Key</label><input id="uk-val" type="password" class="input" /></div><button id="uk-save" class="btn btn-primary">Save Key</button>`, () => {
        document.getElementById("uk-save").onclick = async () => {
          await api(`/api/models/${b.dataset.keyMdl}`, { method: "PUT", body: JSON.stringify({ api_key: document.getElementById("uk-val").value }) });
          closeModal(); toast("API Key updated"); renderModels(root);
        };
      });
    };
  });
  root.querySelectorAll("[data-del-mdl]").forEach((b) => {
    b.onclick = async () => { await api(`/api/models/${b.dataset.delMdl}`, { method: "DELETE" }); renderModels(root); };
  });
}

export async function renderAutomations(root) {
  const [{ automations }, { pipelines }] = await Promise.all([api("/api/automations"), api("/api/pipelines")]);
  root.innerHTML = `
    <div class="page-header">
      <div><h1 class="page-title">Automation Center</h1><p class="page-subtitle">Schedule recurring cron workflows and manage signed webhook triggers.</p></div>
      <button id="aut-new" class="btn btn-primary">+ New Automation</button>
    </div>
    <div class="card table-wrap">
      <table class="data-table">
        <thead><tr><th>Name</th><th>Trigger</th><th>Schedule / Secret</th><th>Runs</th><th>Last Run</th><th>Actions</th></tr></thead>
        <tbody>
          ${automations.map((a) => `
            <tr>
              <td><strong>${esc(a.name)}</strong></td>
              <td><span class="badge badge-cyan">${esc(a.trigger_type)}</span></td>
              <td class="mono">${esc(a.schedule_cron || a.webhook_secret)}</td>
              <td>${a.run_count}</td>
              <td class="muted">${esc(a.last_run_at || "Never")}</td>
              <td class="flex-row">
                <button class="btn btn-sm btn-primary" data-trig-aut="${esc(a.id)}">▶ Trigger Now</button>
                <button class="btn btn-sm btn-danger" data-del-aut="${esc(a.id)}">Delete</button>
              </td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    </div>
  `;

  document.getElementById("aut-new").onclick = () => {
    openModal("Create Automation", `
      <div class="field"><label>Name</label><input id="na-name" class="input" placeholder="e.g. Hourly Sync" /></div>
      <div class="field"><label>Trigger Type</label><select id="na-type" class="select"><option value="schedule">Cron Schedule</option><option value="webhook">Webhook</option></select></div>
      <div class="field"><label>Cron Expression</label><input id="na-cron" class="input" value="0 * * * *" /></div>
      <div class="field"><label>Target Pipeline</label><select id="na-pip" class="select">${pipelines.map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join("")}</select></div>
      <button id="na-go" class="btn btn-primary">Create</button>
    `, () => {
      document.getElementById("na-go").onclick = async () => {
        await api("/api/automations", { method: "POST", body: JSON.stringify({ name: document.getElementById("na-name").value || "New Automation", trigger_type: document.getElementById("na-type").value, schedule_cron: document.getElementById("na-cron").value, pipeline_id: document.getElementById("na-pip").value }) });
        closeModal(); toast("Automation created"); renderAutomations(root);
      };
    });
  };
  root.querySelectorAll("[data-trig-aut]").forEach((b) => {
    b.onclick = async () => {
      const res = await api(`/api/automations/${b.dataset.trigAut}/trigger`, { method: "POST", body: JSON.stringify({}) });
      toast(`Triggered! Execution ${res.execution.execution_id} (${res.execution.status})`);
      renderAutomations(root);
    };
  });
  root.querySelectorAll("[data-del-aut]").forEach((b) => {
    b.onclick = async () => { await api(`/api/automations/${b.dataset.delAut}`, { method: "DELETE" }); renderAutomations(root); };
  });
}

export async function renderEvaluations(root) {
  const [{ evaluations }, { pipelines }] = await Promise.all([api("/api/evaluations"), api("/api/pipelines")]);
  root.innerHTML = `
    <div class="page-header">
      <div><h1 class="page-title">Evaluation Lab</h1><p class="page-subtitle">Benchmark pipelines on test datasets for accuracy, latency, and cost.</p></div>
      <button id="evl-new" class="btn btn-primary">▶ Run New Evaluation</button>
    </div>
    ${evaluations.map((ev) => `
      <div class="card mb-12">
        <div class="card-title">
          <span>🧪 ${esc(ev.name)}</span>
          <div class="flex-row">
            <span class="badge badge-success">Score: ${ev.avg_score}%</span>
            <span class="badge badge-cyan">${ev.avg_latency_ms}ms avg</span>
            <span class="badge badge-violet">$${ev.total_cost}</span>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Test Input</th><th>Expected</th><th>Actual Output</th><th>Score</th><th>Latency</th></tr></thead>
            <tbody>
              ${(ev.results || []).map((r) => `
                <tr>
                  <td>${esc(r.input)}</td>
                  <td class="muted">${esc(r.expected)}</td>
                  <td>${esc(r.actual)}</td>
                  <td><span class="badge ${r.score >= 80 ? "badge-success" : "badge-warning"}">${r.score}%</span></td>
                  <td class="mono">${r.latency_ms}ms</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `).join("")}
  `;

  document.getElementById("evl-new").onclick = () => {
    openModal("Run Pipeline Evaluation", `
      <div class="field"><label>Benchmark Name</label><input id="ev-name" class="input" value="Accuracy & Latency Suite" /></div>
      <div class="field"><label>Pipeline</label><select id="ev-pip" class="select">${pipelines.map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join("")}</select></div>
      <div class="field"><label>Test Cases (JSON Array of {input, expected})</label>
        <textarea id="ev-ds" class="textarea" style="min-height:120px;">${esc(JSON.stringify([{ input: "How does Nexora handle RAG?", expected: "hybrid retrieval" }, { input: "What happens on rate limit?", expected: "retry" }], null, 2))}</textarea>
      </div>
      <button id="ev-go" class="btn btn-primary">Execute Benchmark</button>
    `, () => {
      document.getElementById("ev-go").onclick = async () => {
        const dataset = JSON.parse(document.getElementById("ev-ds").value);
        await api("/api/evaluations/run", { method: "POST", body: JSON.stringify({ name: document.getElementById("ev-name").value, pipeline_id: document.getElementById("ev-pip").value, dataset }) });
        closeModal(); toast("Evaluation completed"); renderEvaluations(root);
      };
    });
  };
}

export async function renderExecutions(root) {
  const { executions } = await api("/api/executions");
  root.innerHTML = `
    <div class="page-header">
      <div><h1 class="page-title">Execution Monitor</h1><p class="page-subtitle">Langfuse-style real-time trace spans, node I/O inspection, and intelligent failure recovery.</p></div>
    </div>
    <div class="card table-wrap">
      <table class="data-table">
        <thead><tr><th>Execution ID</th><th>Pipeline</th><th>Trigger</th><th>Status</th><th>Tokens</th><th>Cost</th><th>Duration</th><th>Inspect</th></tr></thead>
        <tbody>
          ${executions.map((e) => `
            <tr>
              <td class="mono">${esc(e.id)}</td>
              <td>${esc(e.pipeline_name)} ${e.is_demo ? '<span class="badge badge-warning">demo</span>' : ""}</td>
              <td><span class="badge badge-violet">${esc(e.trigger_type)}</span></td>
              <td><span class="badge ${e.status === "success" ? "badge-success" : "badge-danger"}">${esc(e.status)}</span></td>
              <td class="mono">${e.total_tokens}</td>
              <td class="mono">$${e.total_cost}</td>
              <td class="mono">${e.duration_ms}ms</td>
              <td><button class="btn btn-sm btn-cyan" data-trace="${esc(e.id)}">Trace</button></td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    </div>
  `;
  root.querySelectorAll("[data-trace]").forEach((b) => {
    b.onclick = () => {
      const ex = executions.find((x) => x.id === b.dataset.trace);
      openModal(`Trace: ${ex.id}`, `
        <div class="mb-12"><span class="badge ${ex.status === "success" ? "badge-success" : "badge-danger"}">${esc(ex.status)}</span> <span class="muted">${ex.duration_ms}ms • ${ex.total_tokens} tokens</span></div>
        ${ex.error_message ? `<div class="card mb-12" style="border-color:var(--danger);"><div style="color:#F87171;font-weight:600;">${esc(ex.error_message)}</div><div style="color:#67E8F9;font-size:12px;margin-top:4px;">💡 Recovery: ${esc(ex.recovery_suggestion)}</div></div>` : ""}
        <div class="field"><label>Node Execution Spans</label><pre class="code-box">${esc(JSON.stringify(ex.traces, null, 2))}</pre></div>
      `);
    };
  });
}

export async function renderAnalytics(root) {
  const data = await api("/api/analytics");
  root.innerHTML = `
    <div class="page-header">
      <div><h1 class="page-title">Analytics &amp; Costs</h1><p class="page-subtitle">Token economics, expenditure breakdown, and latency attribution by pipeline.</p></div>
    </div>
    <div class="grid-3 mb-12">
      <div class="kpi-card"><div class="kpi-label">Total Runs</div><div class="kpi-value">${data.total_runs}</div></div>
      <div class="kpi-card"><div class="kpi-label">Total Tokens</div><div class="kpi-value">${data.total_tokens.toLocaleString()}</div></div>
      <div class="kpi-card"><div class="kpi-label">Total Expenditure</div><div class="kpi-value">$${data.total_cost.toFixed(4)}</div></div>
    </div>
    <div class="grid-2">
      <div class="card"><div class="card-title">Tokens by Pipeline</div>${renderHorizontalBars(data.by_pipeline, "name", "tokens", "#06B6D4")}</div>
      <div class="card"><div class="card-title">Cost by Pipeline ($)</div>${renderHorizontalBars(data.by_pipeline, "name", "cost", "#EC4899")}</div>
    </div>
  `;
}

export async function renderIntegrations(root) {
  const { integrations } = await api("/api/integrations");
  root.innerHTML = `
    <div class="page-header">
      <div><h1 class="page-title">Integrations</h1><p class="page-subtitle">Connect Slack, PostgreSQL, GitHub, REST webhooks, and external services.</p></div>
      <button id="int-new" class="btn btn-primary">+ Add Integration</button>
    </div>
    <div class="grid-3">
      ${integrations.map((i) => `
        <div class="card">
          <div class="card-title"><span>🔌 ${esc(i.name)}</span><span class="badge ${i.status === "connected" ? "badge-success" : "badge-warning"}">${esc(i.status)}</span></div>
          <div class="muted" style="font-size:12px;margin-bottom:10px;">${esc(i.category)} • ${esc(i.provider)}</div>
          <pre class="code-box mb-12">${esc(JSON.stringify(i.config, null, 2))}</pre>
          <div class="flex-row">
            <button class="btn btn-sm btn-cyan" data-test-int="${esc(i.id)}">Test Connection</button>
            <button class="btn btn-sm btn-danger" data-del-int="${esc(i.id)}">Remove</button>
          </div>
        </div>
      `).join("")}
    </div>
  `;
  document.getElementById("int-new").onclick = () => {
    openModal("Add Integration", `
      <div class="field"><label>Name</label><input id="ni-n" class="input" placeholder="e.g. Discord Ops Webhook" /></div>
      <div class="field"><label>Provider</label><input id="ni-p" class="input" value="webhook" /></div>
      <div class="field"><label>Endpoint / Channel</label><input id="ni-c" class="input" placeholder="https://..." /></div>
      <button id="ni-s" class="btn btn-primary">Connect</button>
    `, () => {
      document.getElementById("ni-s").onclick = async () => {
        await api("/api/integrations", { method: "POST", body: JSON.stringify({ name: document.getElementById("ni-n").value || "Webhook", provider: document.getElementById("ni-p").value, config: { endpoint: document.getElementById("ni-c").value } }) });
        closeModal(); toast("Integration added"); renderIntegrations(root);
      };
    });
  };
  root.querySelectorAll("[data-test-int]").forEach((b) => {
    b.onclick = async () => { await api(`/api/integrations/${b.dataset.testInt}/test`, { method: "POST", body: JSON.stringify({}) }); toast("Connection verified"); renderIntegrations(root); };
  });
  root.querySelectorAll("[data-del-int]").forEach((b) => {
    b.onclick = async () => { await api(`/api/integrations/${b.dataset.delInt}`, { method: "DELETE" }); renderIntegrations(root); };
  });
}

export async function renderMarketplace(root, navigate) {
  const { templates } = await api("/api/marketplace");
  root.innerHTML = `
    <div class="page-header">
      <div><h1 class="page-title">Workflow Marketplace</h1><p class="page-subtitle">One-click install production-ready RAG, Multi-Agent, and Automation templates into Pipeline Studio.</p></div>
    </div>
    <div class="grid-3">
      ${templates.map((t) => `
        <div class="card">
          <div class="card-title"><span>🧩 ${esc(t.name)}</span><span class="badge badge-cyan">${esc(t.category)}</span></div>
          <p class="muted" style="font-size:12.5px;margin-bottom:10px;">${esc(t.description)}</p>
          <div class="muted" style="font-size:11.5px;margin-bottom:12px;">★ ${t.rating} • ${t.downloads.toLocaleString()} installs • by ${esc(t.author)}</div>
          <button class="btn btn-primary btn-sm" data-inst-tpl="${esc(t.id)}">Install &amp; Open in Studio</button>
        </div>
      `).join("")}
    </div>
  `;
  root.querySelectorAll("[data-inst-tpl]").forEach((b) => {
    b.onclick = async () => {
      const res = await api("/api/marketplace/install", { method: "POST", body: JSON.stringify({ template_id: b.dataset.instTpl }) });
      state.activePipelineId = res.pipeline_id;
      toast(`Installed "${res.name}"`);
      navigate("studio");
    };
  });
}

export async function renderDeployment(root) {
  const { pipelines } = await api("/api/pipelines");
  const origin = window.location.origin;
  root.innerHTML = `
    <div class="page-header">
      <div><h1 class="page-title">API &amp; Deployment</h1><p class="page-subtitle">Publish pipelines as live REST endpoints and test them directly.</p></div>
    </div>
    <div class="grid-2">
      ${pipelines.map((p) => {
        const ep = `${origin}/api/deploy/${p.api_slug || p.id}`;
        return `
          <div class="card">
            <div class="card-title"><span>🚀 ${esc(p.name)}</span><span class="badge ${p.is_deployed ? "badge-success" : "badge-warning"}">${p.is_deployed ? "LIVE ENDPOINT" : "DRAFT"}</span></div>
            <div class="field"><label>Endpoint URL</label><input class="input mono" value="${esc(ep)}" readonly /></div>
            <pre class="code-box mb-12">curl -X POST "${esc(ep)}" \\\n  -H "Content-Type: application/json" \\\n  -d '{"input": "Hello NEXORA AI"}'</pre>
            <div class="flex-row">
              <button class="btn btn-sm btn-primary" data-dep="${esc(p.id)}">${p.is_deployed ? "Redeploy" : "Deploy Endpoint"}</button>
              ${p.is_deployed ? `<button class="btn btn-sm btn-cyan" data-call-ep="${esc(p.api_slug || p.id)}">Test Live API</button>` : ""}
            </div>
          </div>
        `;
      }).join("")}
    </div>
  `;
  root.querySelectorAll("[data-dep]").forEach((b) => {
    b.onclick = async () => {
      const res = await api(`/api/pipelines/${b.dataset.dep}/deploy`, { method: "POST", body: JSON.stringify({}) });
      toast(`Deployed at ${res.endpoint}`);
      renderDeployment(root);
    };
  });
  root.querySelectorAll("[data-call-ep]").forEach((b) => {
    b.onclick = async () => {
      const res = await api(`/api/deploy/${b.dataset.callEp}`, { method: "POST", body: JSON.stringify({ input: "Live API test call" }) });
      openModal(`Live Response (${res.execution_id})`, `<pre class="code-box">${esc(JSON.stringify(res, null, 2))}</pre>`);
    };
  });
}

export async function renderSettings(root) {
  const { settings } = await api("/api/settings");
  root.innerHTML = `
    <div class="page-header">
      <div><h1 class="page-title">Platform Settings</h1><p class="page-subtitle">Configure global defaults, telemetry retention, and error recovery behavior.</p></div>
    </div>
    <div class="card" style="max-width:560px;">
      <div class="field"><label>Default Temperature</label><input id="set-temp" class="input" value="${esc(settings.default_temperature || "0.3")}" /></div>
      <div class="field"><label>Telemetry Retention (Days)</label><input id="set-ret" class="input" value="${esc(settings.telemetry_retention_days || "30")}" /></div>
      <div class="field"><label>Auto Error Recovery Hints</label>
        <select id="set-rec" class="select"><option value="true" ${settings.auto_recovery_hints === "true" ? "selected" : ""}>Enabled</option><option value="false" ${settings.auto_recovery_hints === "false" ? "selected" : ""}>Disabled</option></select>
      </div>
      <button id="set-save" class="btn btn-primary">Save Settings</button>
    </div>
  `;
  document.getElementById("set-save").onclick = async () => {
    await api("/api/settings", {
      method: "PUT",
      body: JSON.stringify({
        default_temperature: document.getElementById("set-temp").value,
        telemetry_retention_days: document.getElementById("set-ret").value,
        auto_recovery_hints: document.getElementById("set-rec").value,
      }),
    });
    toast("Settings saved");
  };
}
