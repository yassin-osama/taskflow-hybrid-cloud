import { icon } from "./icons.js";

/** Escape untrusted user strings before injecting into HTML (prevents XSS). */
export function esc(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function initials(name) {
  if (!name) return "?";
  const parts = name.trim().split(/\s+/);
  return parts.length === 1
    ? parts[0].slice(0, 2).toUpperCase()
    : `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function renderAvatar(user, size = "sm") {
  const name = user?.full_name || "Unassigned";
  if (user?.avatar_url) {
    return `<img src="${esc(user.avatar_url)}" alt="${esc(name)}" title="${esc(name)}" class="avatar avatar-${size}" />`;
  }
  return `<span title="${esc(name)}" class="avatar avatar-${size}">${esc(initials(name))}</span>`;
}

export const STATUS_META = {
  todo: { label: "To Do", badge: "badge-neutral", dot: "#94a3b8" },
  in_progress: { label: "In Progress", badge: "badge-indigo", dot: "#4f46e5" },
  in_review: { label: "In Review", badge: "badge-violet", dot: "#7c3aed" },
  done: { label: "Done", badge: "badge-success", dot: "#059669" },
};

export const PRIORITY_META = {
  low: { label: "Low", badge: "badge-neutral" },
  medium: { label: "Medium", badge: "badge-info" },
  high: { label: "High", badge: "badge-warning" },
  urgent: { label: "Urgent", badge: "badge-danger" },
};

export const ROLE_META = {
  admin: { label: "Admin", badge: "badge-violet" },
  project_manager: { label: "Project Manager", badge: "badge-indigo" },
  member: { label: "Member", badge: "badge-neutral" },
  lead: { label: "Team Lead", badge: "badge-indigo" },
};

export function statusBadge(status) {
  const m = STATUS_META[status] || STATUS_META.todo;
  return `<span class="badge ${m.badge}"><span class="badge-dot" style="background:${m.dot}"></span>${esc(m.label)}</span>`;
}

export function priorityBadge(priority) {
  const m = PRIORITY_META[priority] || PRIORITY_META.medium;
  return `<span class="badge ${m.badge}">${esc(m.label)}</span>`;
}

export function roleBadge(role) {
  const m = ROLE_META[role] || { label: role, badge: "badge-neutral" };
  return `<span class="badge ${m.badge}">${esc(m.label)}</span>`;
}

export function formatShortDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export function formatDueShort(iso, isOverdue = false) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const label = d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  const cls = isOverdue ? "badge-danger" : "badge-neutral";
  return `<span class="badge ${cls}">${icon("clock", 11)} ${esc(label)}</span>`;
}

export function formatRelative(iso) {
  if (!iso) return "";
  const diffSec = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  if (diffSec < 60) return "just now";
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  if (diffSec < 604800) return `${Math.floor(diffSec / 86400)}d ago`;
  return formatShortDate(iso);
}

export function toast(message, type = "info") {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const el = document.createElement("div");
  el.className = `toast toast-${type}`;
  el.textContent = message;
  root.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transition = "opacity 0.2s";
    setTimeout(() => el.remove(), 220);
  }, 3400);
}

export function closeModal() {
  const root = document.getElementById("modal-root");
  if (root) root.innerHTML = "";
}

export function openModal({ title, subtitle = "", bodyHtml, size = "", onMount }) {
  const root = document.getElementById("modal-root");
  if (!root) return;
  root.innerHTML = `
    <div class="modal-backdrop" id="active-modal-backdrop">
      <div class="modal-dialog ${size}" role="dialog" aria-modal="true">
        <div class="modal-header">
          <div>
            <h3 class="modal-title">${esc(title)}</h3>
            ${subtitle ? `<p class="modal-desc">${esc(subtitle)}</p>` : ""}
          </div>
          <button type="button" class="btn btn-ghost btn-icon" id="modal-close-btn" aria-label="Close">
            ${icon("x", 16)}
          </button>
        </div>
        <div id="modal-body">${bodyHtml}</div>
      </div>
    </div>
  `;

  const backdrop = document.getElementById("active-modal-backdrop");
  const closeBtn = document.getElementById("modal-close-btn");
  const onKey = (e) => {
    if (e.key === "Escape") {
      document.removeEventListener("keydown", onKey);
      closeModal();
    }
  };
  document.addEventListener("keydown", onKey);
  closeBtn?.addEventListener("click", () => {
    document.removeEventListener("keydown", onKey);
    closeModal();
  });
  backdrop?.addEventListener("click", (e) => {
    if (e.target === backdrop) {
      document.removeEventListener("keydown", onKey);
      closeModal();
    }
  });

  if (onMount) onMount(root.querySelector(".modal-dialog"));
}

export function confirmDialog({ title, description, confirmLabel = "Delete", destructive = true, onConfirm }) {
  openModal({
    title,
    subtitle: description,
    size: "modal-sm",
    bodyHtml: `
      <div class="form-actions">
        <button type="button" class="btn btn-outline" id="confirm-cancel">Cancel</button>
        <button type="button" class="btn ${destructive ? "btn-danger" : "btn-primary"}" id="confirm-ok">${esc(confirmLabel)}</button>
      </div>
    `,
    onMount: (dlg) => {
      dlg.querySelector("#confirm-cancel").addEventListener("click", closeModal);
      const okBtn = dlg.querySelector("#confirm-ok");
      okBtn.addEventListener("click", async () => {
        okBtn.disabled = true;
        okBtn.textContent = "Working...";
        try {
          await onConfirm();
          closeModal();
        } catch (err) {
          toast(err.message || "Action failed.", "error");
          okBtn.disabled = false;
          okBtn.textContent = confirmLabel;
        }
      });
    },
  });
}

export function skeletonCards() {
  return `
    <div class="kpi-grid">
      ${[0, 1, 2, 3].map(() => `<div class="skeleton" style="height:108px"></div>`).join("")}
    </div>
    <div class="grid-dash">
      <div class="skeleton" style="height:260px"></div>
      <div class="skeleton" style="height:260px"></div>
    </div>
  `;
}

export function skeletonBoard() {
  return `
    <div class="kanban-board">
      ${[0, 1, 2, 3]
        .map(
          () => `
        <div class="kanban-col">
          <div class="skeleton" style="height:22px;width:110px"></div>
          <div class="skeleton" style="height:94px"></div>
          <div class="skeleton" style="height:94px"></div>
        </div>
      `
        )
        .join("")}
    </div>
  `;
}

export function errorStateHtml(message, retryId = "retry-page-btn") {
  return `
    <div class="error-state">
      <div style="color:var(--danger);margin-bottom:10px">${icon("alert", 32)}</div>
      <h3 style="margin:0 0 6px;font-size:15px">Could not load data</h3>
      <p style="margin:0 0 14px;font-size:13px;color:var(--text-muted)">${esc(message)}</p>
      <button type="button" class="btn btn-outline btn-sm" id="${retryId}">Try Again</button>
    </div>
  `;
}

export const SPECIALTY_PRESETS = [
  "Frontend Developer",
  "Backend Developer",
  "Full-Stack Developer",
  "UI/UX Designer",
  "Mobile Developer",
  "DevOps Engineer",
  "QA / Testing Engineer",
  "Database Engineer",
  "Data & Analytics",
  "Security Engineer",
  "Project Manager",
];

export function specialtyBadge(jobTitle) {
  const raw = (jobTitle || "").trim();
  if (!raw) return `<span style="font-size:11.5px;color:var(--text-muted)">Not specified</span>`;
  const lower = raw.toLowerCase();
  let cls = "badge-neutral";
  if (lower.includes("front") || lower.includes("ui") || lower.includes("ux") || lower.includes("design")) {
    cls = "badge-indigo";
  } else if (lower.includes("back") || lower.includes("api") || lower.includes("database") || lower.includes("db")) {
    cls = "badge-violet";
  } else if (lower.includes("full") || lower.includes("mobile")) {
    cls = "badge-info";
  } else if (lower.includes("qa") || lower.includes("test")) {
    cls = "badge-success";
  } else if (lower.includes("devops") || lower.includes("sec") || lower.includes("cloud")) {
    cls = "badge-warning";
  }
  return `<span class="badge ${cls}">${esc(raw)}</span>`;
}

export function formatUserOption(user, { includeEmail = true } = {}) {
  const spec = (user?.job_title || "").trim();
  const base = spec ? `${user.full_name} — ${spec}` : user.full_name;
  return includeEmail && user?.email ? `${base} (${user.email})` : base;
}

export function renderSpecialtyPickerHtml({ idPrefix, currentValue = "", label = "Specialty / Expertise" }) {
  const val = (currentValue || "").trim();
  const isPreset = val && SPECIALTY_PRESETS.includes(val);
  const isCustom = Boolean(val) && !isPreset;
  const selectVal = isPreset ? val : isCustom ? "__custom__" : "";
  return `
    <div class="field">
      <label class="field-label" for="${idPrefix}-spec-sel">${esc(label)}</label>
      <select class="select" id="${idPrefix}-spec-sel" name="specialty_preset">
        <option value="" ${selectVal === "" ? "selected" : ""}>Select specialty...</option>
        ${SPECIALTY_PRESETS.map(
          (p) => `<option value="${esc(p)}" ${selectVal === p ? "selected" : ""}>${esc(p)}</option>`
        ).join("")}
        <option value="__custom__" ${selectVal === "__custom__" ? "selected" : ""}>Other (Write custom specialty)...</option>
      </select>
      <input
        class="input"
        id="${idPrefix}-spec-custom"
        name="specialty_custom"
        value="${esc(isCustom ? val : "")}"
        placeholder="e.g. Flutter Developer, Cyber Security, Scrum Master..."
        maxlength="120"
        style="margin-top:6px;display:${isCustom ? "block" : "none"}"
      />
    </div>
  `;
}

export function wireSpecialtyPicker(root, idPrefix) {
  const sel = root.querySelector(`#${idPrefix}-spec-sel`);
  const inp = root.querySelector(`#${idPrefix}-spec-custom`);
  if (!sel || !inp) return () => null;

  sel.addEventListener("change", () => {
    const custom = sel.value === "__custom__";
    inp.style.display = custom ? "block" : "none";
    if (custom) inp.focus();
  });

  return () => {
    if (sel.value === "__custom__") return inp.value.trim() || null;
    return sel.value.trim() || null;
  };
}
