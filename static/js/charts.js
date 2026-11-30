import { esc } from "./api.js";

export function renderLineChart(series, valueKey, color = "#8B5CF6", unit = "") {
  if (!series || !series.length) return `<div class="muted">No telemetry yet.</div>`;
  const w = 420, h = 150, pad = 22;
  const vals = series.map((d) => Number(d[valueKey] || 0));
  const maxV = Math.max(...vals, 1);
  const pts = vals.map((v, i) => {
    const x = pad + (i * (w - pad * 2)) / Math.max(1, vals.length - 1);
    const y = h - pad - ((v / maxV) * (h - pad * 2));
    return [x, y, v, series[i].date];
  });
  const pathD = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
  const areaD = `${pathD} L${pts[pts.length - 1][0].toFixed(1)},${h - pad} L${pts[0][0].toFixed(1)},${h - pad} Z`;
  const gid = `lg-${valueKey}-${Math.random().toString(36).slice(2, 6)}`;
  return `
    <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:150px;">
      <defs>
        <linearGradient id="${gid}" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="${color}" stop-opacity="0.38" />
          <stop offset="100%" stop-color="${color}" stop-opacity="0.02" />
        </linearGradient>
      </defs>
      <path d="${areaD}" fill="url(#${gid})" />
      <path d="${pathD}" fill="none" stroke="${color}" stroke-width="2.4" />
      ${pts.map((p) => `<circle cx="${p[0]}" cy="${p[1]}" r="3.2" fill="${color}"><title>${esc(p[3])}: ${p[2]}${unit}</title></circle>`).join("")}
      <text x="${pad}" y="14" fill="#94A3B8" font-size="10">Max: ${maxV}${unit}</text>
    </svg>
  `;
}

export function renderBarChart(series, valueKey, color = "#06B6D4", unit = "") {
  if (!series || !series.length) return `<div class="muted">No telemetry yet.</div>`;
  const w = 420, h = 150, pad = 20;
  const vals = series.map((d) => Number(d[valueKey] || 0));
  const maxV = Math.max(...vals, 0.0001);
  const bw = Math.max(8, (w - pad * 2) / vals.length - 5);
  return `
    <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:150px;">
      ${vals.map((v, i) => {
        const bh = Math.max(3, (v / maxV) * (h - pad * 2));
        const x = pad + i * ((w - pad * 2) / vals.length);
        const y = h - pad - bh;
        return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" rx="3" fill="${color}" opacity="0.86"><title>${esc(series[i].date)}: ${v}${unit}</title></rect>`;
      }).join("")}
      <text x="${pad}" y="14" fill="#94A3B8" font-size="10">Peak: ${maxV}${unit}</text>
    </svg>
  `;
}

export function renderStackedSuccessChart(series) {
  if (!series || !series.length) return `<div class="muted">No telemetry yet.</div>`;
  const w = 420, h = 150, pad = 20;
  const maxV = Math.max(...series.map((d) => (d.success || 0) + (d.failed || 0)), 1);
  const bw = Math.max(8, (w - pad * 2) / series.length - 5);
  return `
    <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:150px;">
      ${series.map((d, i) => {
        const sH = ((d.success || 0) / maxV) * (h - pad * 2);
        const fH = ((d.failed || 0) / maxV) * (h - pad * 2);
        const x = pad + i * ((w - pad * 2) / series.length);
        const yS = h - pad - sH;
        const yF = yS - fH;
        return `
          <rect x="${x.toFixed(1)}" y="${yS.toFixed(1)}" width="${bw.toFixed(1)}" height="${sH.toFixed(1)}" rx="2" fill="#22C55E"><title>${esc(d.date)} Success: ${d.success}</title></rect>
          <rect x="${x.toFixed(1)}" y="${yF.toFixed(1)}" width="${bw.toFixed(1)}" height="${fH.toFixed(1)}" rx="2" fill="#EF4444"><title>${esc(d.date)} Failed: ${d.failed}</title></rect>
        `;
      }).join("")}
      <text x="${pad}" y="14" fill="#4ADE80" font-size="10">■ Success</text>
      <text x="${pad + 65}" y="14" fill="#F87171" font-size="10">■ Failed</text>
    </svg>
  `;
}

export function renderHorizontalBars(items, labelKey, valueKey, color = "#EC4899") {
  if (!items || !items.length) return `<div class="muted">No data available.</div>`;
  const maxV = Math.max(...items.map((i) => Number(i[valueKey] || 0)), 1);
  return items.map((item) => {
    const val = Number(item[valueKey] || 0);
    const pct = Math.round((val / maxV) * 100);
    return `
      <div style="margin-bottom:9px;">
        <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:3px;">
          <span>${esc(item[labelKey])}</span>
          <span class="mono muted">${val}</span>
        </div>
        <div style="height:7px;background:rgba(255,255,255,0.06);border-radius:999px;overflow:hidden;">
          <div style="width:${pct}%;height:100%;background:linear-gradient(90deg,${color},#8B5CF6);border-radius:999px;"></div>
        </div>
      </div>
    `;
  }).join("");
}
