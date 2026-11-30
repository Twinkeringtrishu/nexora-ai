export const state = {
  workspaceId: localStorage.getItem("nexora_ws") || "ws-prod-core",
  currentRoute: "overview",
  activePipelineId: null,
  workspaces: [],
  pipelines: [],
};

export function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function toast(msg, isError = false) {
  const c = document.getElementById("toast-container");
  if (!c) return;
  const el = document.createElement("div");
  el.className = `toast ${isError ? "error" : ""}`;
  el.textContent = msg;
  c.appendChild(el);
  setTimeout(() => el.remove(), 3600);
}

export async function api(path, options = {}) {
  const sep = path.includes("?") ? "&" : "?";
  const url = path.startsWith("/api/") && !path.includes("workspace_id=")
    ? `${path}${sep}workspace_id=${encodeURIComponent(state.workspaceId)}`
    : path;
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `HTTP ${res.status}`);
  }
  return data;
}

export function openModal(title, bodyHtml, onMount = null) {
  const backdrop = document.getElementById("modal-backdrop");
  const card = document.getElementById("modal-card");
  card.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:14px;">
      <h3 style="font-size:16px;font-weight:700;">${esc(title)}</h3>
      <button id="modal-close-x" class="icon-btn">✕</button>
    </div>
    <div>${bodyHtml}</div>
  `;
  backdrop.classList.remove("hidden");
  document.getElementById("modal-close-x").onclick = closeModal;
  backdrop.onclick = (e) => { if (e.target === backdrop) closeModal(); };
  if (onMount) onMount(card);
}

export function closeModal() {
  document.getElementById("modal-backdrop")?.classList.add("hidden");
}
