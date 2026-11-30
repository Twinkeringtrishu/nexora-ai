import { api, esc, openModal, closeModal, state, toast } from "./api.js";
import { NODE_CATALOG, NODE_CATEGORIES, getCategoryMeta } from "./node-catalog.js";

export async function renderStudio(root) {
  root.classList.add("studio-mode");
  const data = await api("/api/pipelines");
  const pipelines = data.pipelines || [];
  state.pipelines = pipelines;

  let active = pipelines.find((p) => p.id === state.activePipelineId) || pipelines[0];
  if (!active) {
    const created = await api("/api/pipelines", {
      method: "POST",
      body: JSON.stringify({ name: "Untitled AI Pipeline", description: "Created in Studio" }),
    });
    const refreshed = await api("/api/pipelines");
    state.pipelines = refreshed.pipelines;
    active = state.pipelines.find((p) => p.id === created.id) || state.pipelines[0];
  }
  state.activePipelineId = active.id;

  let graph = JSON.parse(JSON.stringify(active.graph || { nodes: [], edges: [], groups: [], annotations: [] }));
  graph.groups = graph.groups || [];
  graph.annotations = graph.annotations || [];

  let selectedIds = new Set();
  let nodeStates = {}; // nodeId -> { status, duration_ms, tokens, input, output, error }
  let pan = { x: 20, y: 20 };
  let zoom = 0.92;
  let undoStack = [];
  let redoStack = [];
  let linkingFrom = null;

  function pushHistory() {
    undoStack.push(JSON.stringify(graph));
    if (undoStack.length > 30) undoStack.shift();
    redoStack = [];
  }

  root.innerHTML = `
    <div class="studio-shell">
      <div class="studio-toolbar">
        <div class="flex-row">
          <select id="st-pip-select" class="select" style="width:230px;padding:5px 8px;">
            ${state.pipelines.map((p) => `<option value="${esc(p.id)}" ${p.id === active.id ? "selected" : ""}>${esc(p.name)}</option>`).join("")}
          </select>
          <button id="st-new-btn" class="btn btn-sm">+ New</button>
          <button id="st-ai-gen" class="btn btn-sm btn-cyan">✨ AI Generate</button>
          <button id="st-undo" class="btn btn-sm" title="Undo">↶</button>
          <button id="st-redo" class="btn btn-sm" title="Redo">↷</button>
          <button id="st-dup" class="btn btn-sm" title="Duplicate selected">⧉ Dup</button>
          <button id="st-grp" class="btn btn-sm" title="Group selected">▢ Group</button>
          <button id="st-ann" class="btn btn-sm" title="Add annotation">📝 Note</button>
          <button id="st-del" class="btn btn-sm btn-danger" title="Delete selected">🗑</button>
        </div>
        <div class="flex-row">
          <button id="st-import" class="btn btn-sm">Import JSON</button>
          <button id="st-export" class="btn btn-sm">Export JSON</button>
          <button id="st-save" class="btn btn-sm">💾 Save</button>
          <button id="st-run" class="btn btn-sm btn-primary">▶ Run Pipeline</button>
        </div>
      </div>

      <div class="studio-body">
        <aside class="studio-palette">
          <div class="palette-head">
            <input id="palette-search" class="input" placeholder="Search 50+ nodes..." />
          </div>
          <div id="palette-list" class="palette-list"></div>
        </aside>

        <div id="studio-canvas-wrap" class="studio-canvas-wrap">
          <div id="canvas-world" class="canvas-world">
            <svg id="edges-layer" class="edges-layer">
              <defs>
                <linearGradient id="nexora-edge-grad" x1="0%" y1="0%" x2="100%" y2="0%">
                  <stop offset="0%" stop-color="#8B5CF6" />
                  <stop offset="100%" stop-color="#06B6D4" />
                </linearGradient>
              </defs>
            </svg>
            <div id="groups-layer"></div>
            <div id="annotations-layer"></div>
            <div id="nodes-layer"></div>
          </div>

          <div class="studio-controls-overlay">
            <button id="zoom-out" class="btn btn-sm">−</button>
            <span id="zoom-lbl" class="btn btn-sm" style="cursor:default;">92%</span>
            <button id="zoom-in" class="btn btn-sm">+</button>
            <button id="zoom-fit" class="btn btn-sm">Reset</button>
          </div>
          <svg id="studio-minimap" class="studio-minimap" viewBox="0 0 1800 1100"></svg>
        </div>

        <aside id="studio-inspector" class="studio-inspector"></aside>
      </div>
    </div>
  `;

  const paletteList = document.getElementById("palette-list");
  const world = document.getElementById("canvas-world");
  const wrap = document.getElementById("studio-canvas-wrap");
  const edgesSvg = document.getElementById("edges-layer");
  const nodesLayer = document.getElementById("nodes-layer");
  const groupsLayer = document.getElementById("groups-layer");
  const annLayer = document.getElementById("annotations-layer");
  const inspector = document.getElementById("studio-inspector");
  const minimap = document.getElementById("studio-minimap");

  function renderPalette(filter = "") {
    const q = filter.trim().toLowerCase();
    paletteList.innerHTML = NODE_CATEGORIES.map((cat) => {
      const items = NODE_CATALOG.filter((n) => n.category === cat.id && (!q || n.label.toLowerCase().includes(q) || n.type.toLowerCase().includes(q)));
      if (!items.length) return "";
      return `
        <div class="palette-cat">
          <div class="palette-cat-title"><span style="color:${cat.color}">●</span> ${esc(cat.name)}</div>
          ${items.map((n) => `
            <div class="palette-node" draggable="true" data-type="${esc(n.type)}">
              <span>${n.icon}</span>
              <span>${esc(n.label)}</span>
            </div>
          `).join("")}
        </div>
      `;
    }).join("");

    paletteList.querySelectorAll(".palette-node").forEach((el) => {
      el.ondragstart = (e) => e.dataTransfer.setData("text/nexora-node", el.dataset.type);
      el.ondblclick = () => addNodeByType(el.dataset.type, 260 + Math.random() * 140, 140 + Math.random() * 140);
    });
  }

  function addNodeByType(type, x, y) {
    const spec = NODE_CATALOG.find((n) => n.type === type);
    if (!spec) return;
    pushHistory();
    const id = `n-${Math.random().toString(36).slice(2, 7)}`;
    graph.nodes.push({
      id,
      type: spec.type,
      label: spec.label,
      category: spec.category,
      x: Math.round(x),
      y: Math.round(y),
      width: 240,
      config: JSON.parse(JSON.stringify(spec.config || {})),
    });
    selectedIds = new Set([id]);
    renderCanvas();
    renderInspector();
  }

  function applyTransform() {
    world.style.transform = `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`;
    document.getElementById("zoom-lbl").textContent = `${Math.round(zoom * 100)}%`;
  }

  function renderEdges() {
    const defs = edgesSvg.querySelector("defs").outerHTML;
    const paths = graph.edges.map((e) => {
      const s = graph.nodes.find((n) => n.id === e.source);
      const t = graph.nodes.find((n) => n.id === e.target);
      if (!s || !t) return "";
      const x1 = s.x + (s.width || 240);
      const y1 = s.y + 42;
      const x2 = t.x;
      const y2 = t.y + 42;
      const dx = Math.max(50, Math.abs(x2 - x1) * 0.5);
      const d = `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
      const anim = nodeStates[s.id]?.status === "success" ? "animated" : "";
      return `<path class="edge-path ${anim}" data-eid="${esc(e.id)}" d="${d}"><title>Click to disconnect</title></path>`;
    }).join("");
    edgesSvg.innerHTML = defs + paths;
    edgesSvg.querySelectorAll(".edge-path").forEach((p) => {
      p.onclick = (ev) => {
        ev.stopPropagation();
        pushHistory();
        graph.edges = graph.edges.filter((ed) => ed.id !== p.dataset.eid);
        renderEdges();
      };
    });
  }

  function renderMinimap() {
    minimap.innerHTML = graph.nodes.map((n) => {
      const cat = getCategoryMeta(n.category);
      return `<rect x="${n.x}" y="${n.y}" width="${n.width || 240}" height="76" rx="10" fill="${cat.color}" opacity="0.65" />`;
    }).join("");
  }

  function renderCanvas() {
    applyTransform();

    groupsLayer.innerHTML = (graph.groups || []).map((g) => `
      <div class="canvas-group" style="left:${g.x}px;top:${g.y}px;width:${g.width}px;height:${g.height}px;border-color:${g.color || '#06B6D4'};">
        <div class="canvas-group-label">${esc(g.label)}</div>
      </div>
    `).join("");

    annLayer.innerHTML = (graph.annotations || []).map((a) => `
      <div class="canvas-annotation" data-aid="${esc(a.id)}" style="left:${a.x}px;top:${a.y}px;">📝 ${esc(a.text)}</div>
    `).join("");

    nodesLayer.innerHTML = graph.nodes.map((n) => {
      const cat = getCategoryMeta(n.category);
      const spec = NODE_CATALOG.find((c) => c.type === n.type);
      const st = nodeStates[n.id];
      const stClass = st ? `status-${st.status}` : "";
      const selClass = selectedIds.has(n.id) ? "selected" : "";
      const stBadge = st
        ? `<span class="badge ${st.status === "success" ? "badge-success" : "badge-danger"}">${st.status} • ${st.duration_ms}ms</span>`
        : `<span class="flow-node-id">${esc(n.id)}</span>`;
      return `
        <div class="flow-node ${selClass} ${stClass}" data-nid="${esc(n.id)}" style="left:${n.x}px;top:${n.y}px;width:${n.width || 240}px;">
          <div class="port port-in" data-port="in" data-nid="${esc(n.id)}" title="Input Port"></div>
          <div class="flow-node-head" style="background:linear-gradient(90deg, ${cat.color}22, transparent);">
            <div class="flow-node-title"><span>${spec?.icon || cat.icon}</span><span>${esc(n.label)}</span></div>
          </div>
          <div class="flow-node-body">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
              <span>${esc(n.type)}</span>
              ${stBadge}
            </div>
          </div>
          <div class="port port-out" data-port="out" data-nid="${esc(n.id)}" title="Drag or click to connect"></div>
          <div class="node-resize" data-resize="${esc(n.id)}"></div>
        </div>
      `;
    }).join("");

    // Node interactions
    nodesLayer.querySelectorAll(".flow-node").forEach((el) => {
      const nid = el.dataset.nid;
      el.onmousedown = (ev) => {
        if (ev.target.dataset.port || ev.target.dataset.resize) return;
        ev.stopPropagation();
        if (ev.shiftKey) {
          if (selectedIds.has(nid)) selectedIds.delete(nid);
          else selectedIds.add(nid);
        } else if (!selectedIds.has(nid)) {
          selectedIds = new Set([nid]);
        }
        renderCanvas();
        renderInspector();

        const startX = ev.clientX, startY = ev.clientY;
        const origPos = graph.nodes.filter((n) => selectedIds.has(n.id)).map((n) => ({ n, x: n.x, y: n.y }));
        let moved = false;
        const onMove = (mv) => {
          const dx = (mv.clientX - startX) / zoom;
          const dy = (mv.clientY - startY) / zoom;
          if (Math.abs(dx) > 2 || Math.abs(dy) > 2) moved = true;
          origPos.forEach(({ n, x, y }) => {
            n.x = Math.round(x + dx);
            n.y = Math.round(y + dy);
            const dom = nodesLayer.querySelector(`.flow-node[data-nid="${n.id}"]`);
            if (dom) { dom.style.left = `${n.x}px`; dom.style.top = `${n.y}px`; }
          });
          renderEdges();
          renderMinimap();
        };
        const onUp = () => {
          window.removeEventListener("mousemove", onMove);
          window.removeEventListener("mouseup", onUp);
          if (moved) pushHistory();
        };
        window.addEventListener("mousemove", onMove);
        window.addEventListener("mouseup", onUp);
      };
    });

    // Resize
    nodesLayer.querySelectorAll(".node-resize").forEach((rz) => {
      rz.onmousedown = (ev) => {
        ev.stopPropagation();
        const node = graph.nodes.find((n) => n.id === rz.dataset.resize);
        if (!node) return;
        const startX = ev.clientX, origW = node.width || 240;
        const onMove = (mv) => {
          node.width = Math.max(190, Math.round(origW + (mv.clientX - startX) / zoom));
          renderCanvas();
        };
        const onUp = () => {
          window.removeEventListener("mousemove", onMove);
          window.removeEventListener("mouseup", onUp);
        };
        window.addEventListener("mousemove", onMove);
        window.addEventListener("mouseup", onUp);
      };
    });

    // Port connection (click out -> click in, or drag)
    nodesLayer.querySelectorAll(".port-out").forEach((p) => {
      p.onclick = (ev) => {
        ev.stopPropagation();
        linkingFrom = p.dataset.nid;
        toast(`Connecting from ${linkingFrom} — click an input port`);
      };
    });
    nodesLayer.querySelectorAll(".port-in").forEach((p) => {
      p.onclick = (ev) => {
        ev.stopPropagation();
        if (linkingFrom && linkingFrom !== p.dataset.nid) {
          const exists = graph.edges.some((e) => e.source === linkingFrom && e.target === p.dataset.nid);
          if (!exists) {
            pushHistory();
            graph.edges.push({ id: `e-${Math.random().toString(36).slice(2, 7)}`, source: linkingFrom, target: p.dataset.nid });
            renderEdges();
          }
          linkingFrom = null;
        }
      };
    });

    renderEdges();
    renderMinimap();
  }

  function renderInspector() {
    if (selectedIds.size !== 1) {
      inspector.innerHTML = `
        <div class="card-title">Pipeline Overview</div>
        <div class="field"><label>Name</label><input id="ins-pip-name" class="input" value="${esc(active.name)}" /></div>
        <div class="field"><label>Description</label><textarea id="ins-pip-desc" class="textarea" style="min-height:64px;">${esc(active.description)}</textarea></div>
        <div class="muted" style="font-size:12px;">Nodes: ${graph.nodes.length} • Edges: ${graph.edges.length} • Version: v${active.version || 1}</div>
        <div class="muted mt-12" style="font-size:12px;">Select a node on the canvas to configure parameters, run it individually, or inspect its I/O trace.</div>
      `;
      document.getElementById("ins-pip-name").onchange = (e) => { active.name = e.target.value; };
      document.getElementById("ins-pip-desc").onchange = (e) => { active.description = e.target.value; };
      return;
    }
    const nid = Array.from(selectedIds)[0];
    const node = graph.nodes.find((n) => n.id === nid);
    if (!node) return;
    const st = nodeStates[nid];

    inspector.innerHTML = `
      <div class="card-title">
        <span>Node Inspector</span>
        <span class="badge badge-violet mono">${esc(node.id)}</span>
      </div>
      <div class="field"><label>Label</label><input id="ins-lbl" class="input" value="${esc(node.label)}" /></div>
      <div class="field"><label>Type</label><input class="input mono" value="${esc(node.type)}" disabled /></div>
      <div class="field">
        <label>Configuration (JSON)</label>
        <textarea id="ins-cfg" class="textarea" style="min-height:140px;">${esc(JSON.stringify(node.config || {}, null, 2))}</textarea>
      </div>
      <div class="flex-row mb-12">
        <button id="ins-apply" class="btn btn-sm btn-cyan">Apply Config</button>
        <button id="ins-run-node" class="btn btn-sm btn-primary">▶ Run Node</button>
      </div>
      ${st ? `
        <div class="card-title mt-12">Execution Trace</div>
        <div class="mb-12"><span class="badge ${st.status === "success" ? "badge-success" : "badge-danger"}">${esc(st.status)}</span> <span class="muted" style="font-size:11.5px;">${st.duration_ms}ms • ${st.tokens || 0} tokens</span></div>
        ${st.error ? `<div class="badge badge-danger mb-12">${esc(st.error)}</div>` : ""}
        <div class="field"><label>Output Payload</label><pre class="code-box">${esc(JSON.stringify(st.output || st.error, null, 2))}</pre></div>
        <div class="field"><label>Input Payload</label><pre class="code-box">${esc(JSON.stringify(st.input || {}, null, 2))}</pre></div>
      ` : `<div class="muted" style="font-size:12px;">Run the pipeline or click "Run Node" to inspect input/output payloads.</div>`}
    `;

    document.getElementById("ins-lbl").onchange = (e) => { node.label = e.target.value; renderCanvas(); };
    document.getElementById("ins-apply").onclick = () => {
      try {
        pushHistory();
        node.config = JSON.parse(document.getElementById("ins-cfg").value);
        toast("Node configuration updated");
      } catch (err) {
        toast(`Invalid JSON: ${err.message}`, true);
      }
    };
    document.getElementById("ins-run-node").onclick = async () => {
      try {
        await api(`/api/pipelines/${active.id}`, { method: "PUT", body: JSON.stringify({ name: active.name, description: active.description, graph }) });
        const res = await api(`/api/pipelines/${active.id}/node/${node.id}/run`, { method: "POST", body: JSON.stringify({}) });
        nodeStates[node.id] = { status: res.status, duration_ms: res.duration_ms, tokens: res.tokens, output: res.output, input: node.config };
        renderCanvas();
        renderInspector();
        toast(`Node ${node.label} executed in ${res.duration_ms}ms`);
      } catch (err) {
        toast(err.message, true);
      }
    };
  }

  // Canvas drag-and-drop from palette
  wrap.ondragover = (e) => e.preventDefault();
  wrap.ondrop = (e) => {
    e.preventDefault();
    const type = e.dataTransfer.getData("text/nexora-node");
    if (!type) return;
    const rect = wrap.getBoundingClientRect();
    const x = (e.clientX - rect.left - pan.x) / zoom;
    const y = (e.clientY - rect.top - pan.y) / zoom;
    addNodeByType(type, x, y);
  };

  // Pan & Zoom
  wrap.onmousedown = (e) => {
    if (e.target !== wrap && e.target !== world && e.target !== edgesSvg) return;
    selectedIds.clear();
    linkingFrom = null;
    renderCanvas();
    renderInspector();
    wrap.classList.add("panning");
    const sx = e.clientX - pan.x, sy = e.clientY - pan.y;
    const onMove = (mv) => { pan.x = mv.clientX - sx; pan.y = mv.clientY - sy; applyTransform(); };
    const onUp = () => { wrap.classList.remove("panning"); window.removeEventListener("mousemove", onMove); window.removeEventListener("mouseup", onUp); };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };
  wrap.onwheel = (e) => {
    e.preventDefault();
    zoom = Math.min(1.8, Math.max(0.35, zoom + (e.deltaY < 0 ? 0.08 : -0.08)));
    applyTransform();
  };

  document.getElementById("zoom-in").onclick = () => { zoom = Math.min(1.8, zoom + 0.12); applyTransform(); };
  document.getElementById("zoom-out").onclick = () => { zoom = Math.max(0.35, zoom - 0.12); applyTransform(); };
  document.getElementById("zoom-fit").onclick = () => { pan = { x: 20, y: 20 }; zoom = 0.92; applyTransform(); };

  document.getElementById("palette-search").oninput = (e) => renderPalette(e.target.value);
  document.getElementById("st-pip-select").onchange = (e) => { state.activePipelineId = e.target.value; renderStudio(root); };

  document.getElementById("st-undo").onclick = () => {
    if (!undoStack.length) return;
    redoStack.push(JSON.stringify(graph));
    graph = JSON.parse(undoStack.pop());
    renderCanvas();
  };
  document.getElementById("st-redo").onclick = () => {
    if (!redoStack.length) return;
    undoStack.push(JSON.stringify(graph));
    graph = JSON.parse(redoStack.pop());
    renderCanvas();
  };
  document.getElementById("st-dup").onclick = () => {
    if (!selectedIds.size) return toast("Select node(s) to duplicate", true);
    pushHistory();
    const newSel = new Set();
    selectedIds.forEach((id) => {
      const orig = graph.nodes.find((n) => n.id === id);
      if (orig) {
        const copy = JSON.parse(JSON.stringify(orig));
        copy.id = `n-${Math.random().toString(36).slice(2, 7)}`;
        copy.x += 40; copy.y += 40;
        graph.nodes.push(copy);
        newSel.add(copy.id);
      }
    });
    selectedIds = newSel;
    renderCanvas();
    renderInspector();
  };
  document.getElementById("st-del").onclick = () => {
    if (!selectedIds.size) return;
    pushHistory();
    graph.nodes = graph.nodes.filter((n) => !selectedIds.has(n.id));
    graph.edges = graph.edges.filter((e) => !selectedIds.has(e.source) && !selectedIds.has(e.target));
    selectedIds.clear();
    renderCanvas();
    renderInspector();
  };
  document.getElementById("st-grp").onclick = () => {
    const sel = graph.nodes.filter((n) => selectedIds.has(n.id));
    if (!sel.length) return toast("Select node(s) to group", true);
    pushHistory();
    const minX = Math.min(...sel.map((n) => n.x)) - 22;
    const minY = Math.min(...sel.map((n) => n.y)) - 34;
    const maxX = Math.max(...sel.map((n) => n.x + (n.width || 240))) + 22;
    const maxY = Math.max(...sel.map((n) => n.y + 88)) + 22;
    graph.groups.push({ id: `grp-${Date.now()}`, label: "Node Group", x: minX, y: minY, width: maxX - minX, height: maxY - minY, color: "#06B6D4" });
    renderCanvas();
  };
  document.getElementById("st-ann").onclick = () => {
    openModal("Add Canvas Annotation", `<div class="field"><label>Note</label><input id="ann-txt" class="input" placeholder="Explain this workflow stage..." /></div><button id="ann-ok" class="btn btn-primary">Add Note</button>`, () => {
      document.getElementById("ann-ok").onclick = () => {
        const txt = document.getElementById("ann-txt").value.trim();
        if (txt) { pushHistory(); graph.annotations.push({ id: `ann-${Date.now()}`, text: txt, x: 160, y: 60 }); renderCanvas(); }
        closeModal();
      };
    });
  };

  document.getElementById("st-save").onclick = async () => {
    await api(`/api/pipelines/${active.id}`, { method: "PUT", body: JSON.stringify({ name: active.name, description: active.description, graph }) });
    toast("Pipeline saved to SQLite");
  };

  document.getElementById("st-run").onclick = async () => {
    try {
      await api(`/api/pipelines/${active.id}`, { method: "PUT", body: JSON.stringify({ name: active.name, description: active.description, graph }) });
      const res = await api(`/api/pipelines/${active.id}/run`, { method: "POST", body: JSON.stringify({}) });
      nodeStates = {};
      (res.traces || []).forEach((t) => { nodeStates[t.node_id] = t; });
      renderCanvas();
      renderInspector();
      if (res.status === "success") {
        toast(`Pipeline completed in ${res.duration_ms}ms (${res.total_tokens} tokens)`);
      } else {
        toast(`Pipeline failed: ${res.error_message}`, true);
      }
    } catch (err) {
      toast(err.message, true);
    }
  };

  document.getElementById("st-new-btn").onclick = () => {
    openModal("New Pipeline", `<div class="field"><label>Pipeline Name</label><input id="np-name" class="input" placeholder="e.g. Support Copilot" /></div><button id="np-create" class="btn btn-primary">Create</button>`, () => {
      document.getElementById("np-create").onclick = async () => {
        const name = document.getElementById("np-name").value.trim() || "New AI Pipeline";
        const res = await api("/api/pipelines", { method: "POST", body: JSON.stringify({ name }) });
        state.activePipelineId = res.id;
        closeModal();
        renderStudio(root);
      };
    });
  };

  document.getElementById("st-ai-gen").onclick = () => {
    openModal("AI Workflow Generator", `
      <div class="field"><label>Describe what you want to build</label>
        <textarea id="ai-goal" class="textarea" placeholder="e.g. Build a RAG support workflow triggered by webhook that summarizes tickets and sends a Slack alert"></textarea>
      </div>
      <button id="ai-gen-go" class="btn btn-primary">✨ Generate & Load Graph</button>
    `, () => {
      document.getElementById("ai-gen-go").onclick = async () => {
        const goal = document.getElementById("ai-goal").value.trim();
        if (!goal) return;
        const gen = await api("/api/pipelines/generate", { method: "POST", body: JSON.stringify({ goal }) });
        const created = await api("/api/pipelines", { method: "POST", body: JSON.stringify({ name: gen.name, description: gen.description, graph: gen.graph }) });
        state.activePipelineId = created.id;
        closeModal();
        toast("AI workflow generated and loaded!");
        renderStudio(root);
      };
    });
  };

  document.getElementById("st-export").onclick = () => {
    const blob = new Blob([JSON.stringify({ name: active.name, description: active.description, graph }, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${active.id}.json`;
    a.click();
  };

  document.getElementById("st-import").onclick = () => {
    openModal("Import Workflow JSON", `<div class="field"><label>Paste Workflow JSON</label><textarea id="imp-json" class="textarea" style="min-height:160px;"></textarea></div><button id="imp-go" class="btn btn-primary">Import</button>`, () => {
      document.getElementById("imp-go").onclick = () => {
        try {
          const parsed = JSON.parse(document.getElementById("imp-json").value);
          pushHistory();
          graph = parsed.graph || parsed;
          closeModal();
          renderCanvas();
          toast("Workflow imported");
        } catch (err) {
          toast(`Invalid JSON: ${err.message}`, true);
        }
      };
    });
  };

  renderPalette();
  renderCanvas();
  renderInspector();
}
