import { api, esc, openModal, closeModal, state, toast } from "./api.js";
import { renderStudio } from "./studio.js";
import { renderAgents, renderKnowledge, renderOverview, renderPlayground, renderPrompts } from "./views-core.js";
import { renderAnalytics, renderAutomations, renderDeployment, renderEvaluations, renderExecutions, renderIntegrations, renderMarketplace, renderModels, renderSettings } from "./views-ops.js";

const NAV_ITEMS = [
  { id: "overview", label: "Overview", icon: "◈" },
  { id: "playground", label: "AI Playground", icon: "💬" },
  { id: "studio", label: "Pipeline Studio", icon: "⬡" },
  { id: "agents", label: "Agent Laboratory", icon: "🤖" },
  { id: "knowledge", label: "Knowledge Hub", icon: "📚" },
  { id: "prompts", label: "Prompt Studio", icon: "✍️" },
  { id: "models", label: "Model Center", icon: "🧠" },
  { id: "automations", label: "Automation Center", icon: "⏰" },
  { id: "evaluations", label: "Evaluation Lab", icon: "🧪" },
  { id: "executions", label: "Execution Monitor", icon: "📡" },
  { id: "analytics", label: "Analytics & Costs", icon: "📊" },
  { id: "integrations", label: "Integrations", icon: "🔌" },
  { id: "marketplace", label: "Workflow Marketplace", icon: "🧩" },
  { id: "deployment", label: "API & Deployment", icon: "🚀" },
  { id: "settings", label: "Settings", icon: "⚙️" },
];

export async function navigate(route) {
  state.currentRoute = route;
  document.querySelectorAll(".nav-item").forEach((el) => {
    el.classList.toggle("active", el.dataset.route === route);
  });
  const root = document.getElementById("view-root");
  root.classList.remove("studio-mode");
  root.innerHTML = `<div class="muted">Loading ${esc(route)}...</div>`;

  try {
    if (route === "overview") await renderOverview(root, navigate);
    else if (route === "playground") await renderPlayground(root);
    else if (route === "studio") await renderStudio(root);
    else if (route === "agents") await renderAgents(root);
    else if (route === "knowledge") await renderKnowledge(root);
    else if (route === "prompts") await renderPrompts(root);
    else if (route === "models") await renderModels(root);
    else if (route === "automations") await renderAutomations(root);
    else if (route === "evaluations") await renderEvaluations(root);
    else if (route === "executions") await renderExecutions(root);
    else if (route === "analytics") await renderAnalytics(root);
    else if (route === "integrations") await renderIntegrations(root);
    else if (route === "marketplace") await renderMarketplace(root, navigate);
    else if (route === "deployment") await renderDeployment(root);
    else if (route === "settings") await renderSettings(root);
  } catch (err) {
    root.innerHTML = `<div class="card"><div class="badge badge-danger">Error loading view</div><pre class="code-box mt-12">${esc(err.message)}</pre></div>`;
  }
}

async function refreshShellData() {
  const [{ workspaces }, { pipelines }, { notifications }] = await Promise.all([
    api("/api/workspaces"),
    api("/api/pipelines"),
    api("/api/notifications"),
  ]);
  state.workspaces = workspaces;
  state.pipelines = pipelines;

  const wsSel = document.getElementById("workspace-select");
  wsSel.innerHTML = workspaces.map((w) => `<option value="${esc(w.id)}" ${w.id === state.workspaceId ? "selected" : ""}>${esc(w.name)}</option>`).join("");
  wsSel.onchange = (e) => {
    state.workspaceId = e.target.value;
    localStorage.setItem("nexora_ws", state.workspaceId);
    refreshShellData();
    navigate(state.currentRoute);
  };

  const rp = document.getElementById("recent-projects-list");
  rp.innerHTML = pipelines.slice(0, 4).map((p) => `<div class="rp-item" data-rp="${esc(p.id)}">⬡ ${esc(p.name)}</div>`).join("");
  rp.querySelectorAll("[data-rp]").forEach((el) => {
    el.onclick = () => { state.activePipelineId = el.dataset.rp; navigate("studio"); };
  });

  const unread = notifications.filter((n) => !n.read).length;
  const badge = document.getElementById("notif-badge");
  badge.textContent = String(unread);
  badge.classList.toggle("hidden", unread === 0);

  const nd = document.getElementById("notif-dropdown");
  nd.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <strong>Notifications</strong>
      <button id="ntf-read-all" class="btn btn-sm">Mark all read</button>
    </div>
    ${notifications.map((n) => `
      <div style="padding:7px 0;border-bottom:1px solid rgba(255,255,255,0.06);font-size:12px;">
        <div style="font-weight:600;color:${n.level === "warning" ? "#FBBF24" : "#67E8F9"};">${esc(n.title)}</div>
        <div class="muted">${esc(n.message)}</div>
      </div>
    `).join("") || `<div class="muted">No notifications.</div>`}
  `;
  document.getElementById("ntf-read-all").onclick = async () => {
    await api("/api/notifications/read-all", { method: "POST", body: JSON.stringify({}) });
    refreshShellData();
  };
}

function setupShellChrome() {
  const nav = document.getElementById("sidebar-nav");
  nav.innerHTML = NAV_ITEMS.map((item) => `
    <button class="nav-item" data-route="${item.id}">
      <span class="nav-icon">${item.icon}</span>
      <span class="nav-label">${esc(item.label)}</span>
    </button>
  `).join("");
  nav.querySelectorAll(".nav-item").forEach((btn) => {
    btn.onclick = () => navigate(btn.dataset.route);
  });

  document.getElementById("sidebar-toggle").onclick = () => {
    document.getElementById("sidebar").classList.toggle("collapsed");
  };

  // Notifications toggle
  document.getElementById("notif-btn").onclick = (e) => {
    e.stopPropagation();
    document.getElementById("notif-dropdown").classList.toggle("hidden");
  };
  window.addEventListener("click", () => {
    document.getElementById("notif-dropdown")?.classList.add("hidden");
    document.getElementById("search-results")?.classList.add("hidden");
  });

  // Global search
  const gs = document.getElementById("global-search");
  const sr = document.getElementById("search-results");
  gs.oninput = async (e) => {
    const q = e.target.value.trim();
    if (!q) { sr.classList.add("hidden"); return; }
    const res = await api(`/api/search?q=${encodeURIComponent(q)}`);
    const items = [
      ...res.pipelines.map((p) => ({ label: `Pipeline: ${p.name}`, route: "studio", pid: p.id })),
      ...res.agents.map((a) => ({ label: `Agent: ${a.name}`, route: "agents" })),
      ...res.knowledge_bases.map((k) => ({ label: `KB: ${k.name}`, route: "knowledge" })),
      ...res.prompts.map((p) => ({ label: `Prompt: ${p.name}`, route: "prompts" })),
    ];
    sr.innerHTML = items.map((it, idx) => `<div class="cmd-item" data-sidx="${idx}">${esc(it.label)}</div>`).join("") || `<div class="muted">No matches found.</div>`;
    sr.classList.remove("hidden");
    sr.querySelectorAll("[data-sidx]").forEach((el) => {
      el.onclick = () => {
        const it = items[Number(el.dataset.sidx)];
        if (it.pid) state.activePipelineId = it.pid;
        sr.classList.add("hidden");
        navigate(it.route);
      };
    });
  };

  // Quick Create
  document.getElementById("quick-create-btn").onclick = () => {
    openModal("Quick Create", `
      <div class="grid-2">
        <button class="btn btn-primary" data-qc="studio">⬡ New Pipeline</button>
        <button class="btn btn-cyan" data-qc="agents">🤖 New AI Agent</button>
        <button class="btn" data-qc="knowledge">📚 New Knowledge Base</button>
        <button class="btn" data-qc="prompts">✍️ New Prompt</button>
        <button class="btn" data-qc="models">🧠 Connect Model</button>
        <button class="btn" data-qc="automations">⏰ New Automation</button>
      </div>
    `, (card) => {
      card.querySelectorAll("[data-qc]").forEach((b) => {
        b.onclick = () => { closeModal(); navigate(b.dataset.qc); };
      });
    });
  };

  // Contextual Help
  document.getElementById("help-btn").onclick = () => {
    openModal("NEXORA AI — Contextual Help", `
      <p class="muted mb-12">Active Module: <strong>${esc(state.currentRoute.toUpperCase())}</strong></p>
      <ul style="padding-left:18px;font-size:13px;color:var(--text-secondary);display:flex;flex-direction:column;gap:8px;">
        <li><strong>Command Palette:</strong> Press <span class="mono">⌘K</span> or <span class="mono">Ctrl+K</span> anytime to jump between modules.</li>
        <li><strong>Pipeline Studio:</strong> Drag nodes from the left palette, click output → input ports to connect, and click <em>Run Pipeline</em> or <em>Run Node</em>.</li>
        <li><strong>Live vs Demo Mode:</strong> Add your OpenAI, Anthropic, or Gemini key in <em>Model Center</em> for live inference; without a key, NEXORA runs deterministic Demo Mode.</li>
      </ul>
    `);
  };

  // Command Palette
  const cmdBack = document.getElementById("cmd-backdrop");
  const cmdIn = document.getElementById("cmd-input");
  const cmdList = document.getElementById("cmd-list");
  function openCmd() {
    cmdBack.classList.remove("hidden");
    cmdIn.value = "";
    renderCmd("");
    cmdIn.focus();
  }
  function renderCmd(q) {
    const low = q.toLowerCase();
    const filtered = NAV_ITEMS.filter((n) => n.label.toLowerCase().includes(low));
    cmdList.innerHTML = filtered.map((n) => `<div class="cmd-item" data-cmd-route="${n.id}"><span>${n.icon} ${esc(n.label)}</span><span class="muted mono">Jump</span></div>`).join("");
    cmdList.querySelectorAll("[data-cmd-route]").forEach((el) => {
      el.onclick = () => { cmdBack.classList.add("hidden"); navigate(el.dataset.cmdRoute); };
    });
  }
  document.getElementById("cmd-palette-btn").onclick = openCmd;
  cmdIn.oninput = (e) => renderCmd(e.target.value);
  cmdBack.onclick = (e) => { if (e.target === cmdBack) cmdBack.classList.add("hidden"); };
  window.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      openCmd();
    } else if (e.key === "Escape") {
      cmdBack.classList.add("hidden");
      closeModal();
    }
  });
}

(async function boot() {
  setupShellChrome();
  await refreshShellData();
  await navigate("overview");
})();
