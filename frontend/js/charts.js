import { esc } from "./ui.js";

/**
 * Pure Vector SVG Charts (Zero external chart libraries, works 100% offline).
 */

export function renderDonutChart(segments, centerLabel, centerSub = "Total") {
  const total = segments.reduce((acc, s) => acc + s.value, 0);
  const r = 56;
  const c = 2 * Math.PI * r;
  let offset = 0;

  const rings =
    total === 0
      ? `<circle cx="75" cy="75" r="${r}" fill="none" stroke="var(--border)" stroke-width="18" />`
      : segments
          .filter((s) => s.value > 0)
          .map((s) => {
            const len = (s.value / total) * c;
            const seg = `<circle cx="75" cy="75" r="${r}" fill="none" stroke="${s.color}" stroke-width="18" stroke-dasharray="${len} ${c - len}" stroke-dashoffset="${-offset}" transform="rotate(-90 75 75)" />`;
            offset += len;
            return seg;
          })
          .join("");

  const legend = segments
    .map(
      (s) => `
    <div class="row-between" style="font-size:12.5px">
      <span class="row-gap" style="gap:7px">
        <span style="width:10px;height:10px;border-radius:3px;background:${s.color};display:inline-block"></span>
        <span>${esc(s.label)}</span>
      </span>
      <strong class="tabular-nums">${s.value}</strong>
    </div>
  `
    )
    .join("");

  return `
    <div style="display:flex;align-items:center;gap:22px;flex-wrap:wrap">
      <svg width="150" height="150" viewBox="0 0 150 150" aria-label="Distribution chart">
        ${rings}
        <text x="75" y="72" text-anchor="middle" fill="var(--text)" font-size="22" font-weight="700">${esc(centerLabel)}</text>
        <text x="75" y="90" text-anchor="middle" fill="var(--text-muted)" font-size="11">${esc(centerSub)}</text>
      </svg>
      <div class="stack-sm" style="flex:1;min-width:150px">${legend}</div>
    </div>
  `;
}

export function renderHorizontalBars(items) {
  const maxVal = Math.max(1, ...items.map((i) => i.value));
  return `
    <div class="stack-sm">
      ${items
        .map(
          (i) => `
        <div>
          <div class="row-between" style="font-size:12.5px;margin-bottom:5px">
            <span>${esc(i.label)}</span>
            <strong class="tabular-nums">${esc(i.display ?? i.value)}</strong>
          </div>
          <div class="progress-track">
            <div style="height:100%;width:${Math.round((i.value / maxVal) * 100)}%;background:${i.color};border-radius:999px;transition:width 0.35s"></div>
          </div>
        </div>
      `
        )
        .join("")}
    </div>
  `;
}

export function renderTrendChart(points) {
  if (!points || points.length === 0) {
    return `<p style="font-size:12.5px;color:var(--text-muted)">No trend data yet.</p>`;
  }
  const w = 540;
  const h = 175;
  const padL = 28;
  const padR = 12;
  const padT = 14;
  const padB = 26;
  const innerW = w - padL - padR;
  const innerH = h - padT - padB;
  const maxY = Math.max(2, ...points.map((p) => Math.max(p.created, p.completed)));

  const xAt = (i) => padL + (points.length === 1 ? innerW / 2 : (i / (points.length - 1)) * innerW);
  const yAt = (v) => padT + innerH - (v / maxY) * innerH;

  const createdPath = points.map((p, i) => `${i === 0 ? "M" : "L"}${xAt(i).toFixed(1)},${yAt(p.created).toFixed(1)}`).join(" ");
  const completedPath = points.map((p, i) => `${i === 0 ? "M" : "L"}${xAt(i).toFixed(1)},${yAt(p.completed).toFixed(1)}`).join(" ");

  const firstDate = points[0].date.slice(5);
  const midDate = points[Math.floor(points.length / 2)].date.slice(5);
  const lastDate = points[points.length - 1].date.slice(5);

  return `
    <div>
      <svg viewBox="0 0 ${w} ${h}" width="100%" style="display:block">
        <line x1="${padL}" y1="${padT}" x2="${w - padR}" y2="${padT}" stroke="var(--border)" stroke-dasharray="3,3"/>
        <line x1="${padL}" y1="${padT + innerH / 2}" x2="${w - padR}" y2="${padT + innerH / 2}" stroke="var(--border)" stroke-dasharray="3,3"/>
        <line x1="${padL}" y1="${padT + innerH}" x2="${w - padR}" y2="${padT + innerH}" stroke="var(--border)"/>

        <text x="4" y="${padT + 4}" fill="var(--text-muted)" font-size="10">${maxY}</text>
        <text x="4" y="${padT + innerH + 3}" fill="var(--text-muted)" font-size="10">0</text>

        <path d="${createdPath}" fill="none" stroke="#6366f1" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>
        <path d="${completedPath}" fill="none" stroke="#059669" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>

        <text x="${padL}" y="${h - 6}" fill="var(--text-muted)" font-size="10">${esc(firstDate)}</text>
        <text x="${padL + innerW / 2}" y="${h - 6}" text-anchor="middle" fill="var(--text-muted)" font-size="10">${esc(midDate)}</text>
        <text x="${w - padR}" y="${h - 6}" text-anchor="end" fill="var(--text-muted)" font-size="10">${esc(lastDate)}</text>
      </svg>
      <div class="row-gap" style="margin-top:6px;font-size:12px;color:var(--text-muted)">
        <span class="row-gap" style="gap:5px"><span style="width:10px;height:3px;background:#6366f1;display:inline-block"></span>Created</span>
        <span class="row-gap" style="gap:5px"><span style="width:10px;height:3px;background:#059669;display:inline-block"></span>Completed</span>
      </div>
    </div>
  `;
}
