import { api } from "../api.js";
import { icon } from "../icons.js";
import { isWorkspacePM, state } from "../state.js";
import {
  closeModal,
  confirmDialog,
  esc,
  errorStateHtml,
  formatShortDate,
  openModal,
  skeletonCards,
  toast,
} from "../ui.js";

export async function openProjectFormModal(existing = null, { onSaved } = {}) {
  let teams = [];
  let pms = [];
  try {
    const [tRes, uRes] = await Promise.all([
      api.listTeams({ per_page: 100 }),
      api.listUsers({ role: "project_manager", per_page: 100 }),
    ]);
    teams = tRes.data || [];
    pms = uRes.data || [];
  } catch {
    teams = [];
    pms = [];
  }

  const isEdit = Boolean(existing);
  const showAssignPM = !isEdit && state.user?.role === "admin";
  openModal({
    title: isEdit ? `Edit Project (${existing.key})` : "Create New Project",
    subtitle: isEdit
      ? "Update project timeline, status, team ownership, or visibility."
      : "Projects include 4 starter labels and a dedicated drag-and-drop Kanban board.",
    bodyHtml: `
      <form id="proj-form" class="form-stack">
        <div class="form-grid-2">
          <div class="field">
            <label class="field-label" for="pf-name">Project name</label>
            <input class="input" id="pf-name" name="name" value="${esc(existing?.name || "")}" placeholder="e.g. Mobile Checkout v2" required />
          </div>
          <div class="field">
            <label class="field-label" for="pf-key">Project key (2–12 chars)</label>
            <input class="input" id="pf-key" name="key" value="${esc(existing?.key || "")}" placeholder="e.g. MOB2" style="text-transform:uppercase" ${isEdit ? "disabled" : "required"} />
          </div>
        </div>
        <div class="field">
          <label class="field-label" for="pf-desc">Description</label>
          <textarea class="textarea" id="pf-desc" name="description" placeholder="Goals, scope, and deliverables...">${esc(existing?.description || "")}</textarea>
        </div>
        <div class="form-grid-3">
          <div class="field">
            <label class="field-label" for="pf-vis">Visibility</label>
            <select class="select" id="pf-vis" name="visibility">
              <option value="private" ${(existing?.visibility || "private") === "private" ? "selected" : ""}>Private (Members only)</option>
              <option value="team" ${existing?.visibility === "team" ? "selected" : ""}>Team (All team members)</option>
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="pf-team">Owning Team</label>
            <select class="select" id="pf-team" name="team_id">
              <option value="">Standalone (No team)</option>
              ${teams
                .map(
                  (t) =>
                    `<option value="${esc(t.id)}" ${existing?.team_id === t.id ? "selected" : ""}>${esc(t.name)}</option>`
                )
                .join("")}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="pf-status">Status</label>
            <select class="select" id="pf-status" name="status">
              ${["planning", "active", "on_hold", "completed", "archived"]
                .map(
                  (st) =>
                    `<option value="${st}" ${(existing?.status || "active") === st ? "selected" : ""}>${st.replace("_", " ")}</option>`
                )
                .join("")}
            </select>
          </div>
        </div>
        ${
          showAssignPM
            ? `
          <div class="field">
            <label class="field-label" for="pf-pm">Assign Project Manager (will manage members &amp; tasks)</label>
            <select class="select" id="pf-pm" name="project_manager_id">
              <option value="">Assign later...</option>
              ${pms.map((u) => `<option value="${esc(u.id)}">${esc(u.full_name)} (${esc(u.email)})</option>`).join("")}
            </select>
          </div>
        `
            : ""
        }
        <div class="form-grid-2">
          <div class="field">
            <label class="field-label" for="pf-start">Start date</label>
            <input class="input" id="pf-start" name="start_date" type="date" value="${esc(existing?.start_date || "")}" />
          </div>
          <div class="field">
            <label class="field-label" for="pf-due">Due date</label>
            <input class="input" id="pf-due" name="due_date" type="date" value="${esc(existing?.due_date || "")}" />
          </div>
        </div>
        <div class="form-actions">
          <button type="button" class="btn btn-outline" id="pf-cancel">Cancel</button>
          <button type="submit" class="btn btn-primary" id="pf-submit">${isEdit ? "Save Changes" : "Create Project"}</button>
        </div>
      </form>
    `,
    onMount: (dlg) => {
      dlg.querySelector("#pf-cancel").addEventListener("click", closeModal);
      const form = dlg.querySelector("#proj-form");
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const btn = dlg.querySelector("#pf-submit");
        const payload = {
          name: form.name.value.trim(),
          description: form.description.value.trim() || null,
          visibility: form.visibility.value,
          team_id: form.team_id.value || null,
          status: form.status.value,
          start_date: form.start_date.value || null,
          due_date: form.due_date.value || null,
        };
        if (!isEdit) {
          payload.key = form.key.value.trim().toUpperCase();
          if (form.project_manager_id && form.project_manager_id.value) {
            payload.project_manager_id = form.project_manager_id.value;
          }
        }
        if (payload.visibility === "team" && !payload.team_id) {
          return toast("Select an owning team when visibility is set to Team.", "error");
        }
        btn.disabled = true;
        btn.textContent = isEdit ? "Saving..." : "Creating...";
        try {
          if (isEdit) {
            await api.updateProject(existing.id, payload);
            toast("Project updated!", "success");
          } else {
            await api.createProject(payload);
            toast("Project created!", "success");
          }
          closeModal();
          if (onSaved) onSaved();
        } catch (err) {
          toast(err.message || "Could not save project.", "error");
          btn.disabled = false;
          btn.textContent = isEdit ? "Save Changes" : "Create Project";
        }
      });
    },
  });
}

export async function renderProjectsPage(container) {
  let filterSearch = "";
  let filterStatus = "";
  let filterVisibility = "";
  let filterTeamId = "";

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">Projects</h1>
        <p class="page-subtitle">Manage authorized projects, track real-time completion, and open Kanban boards.</p>
      </div>
      <div class="page-actions">
        ${isWorkspacePM() ? `<button type="button" class="btn btn-primary btn-sm" id="btn-create-project">${icon("plus", 15)} New Project</button>` : ""}
      </div>
    </div>

    <div class="toolbar">
      <input type="search" id="proj-search" class="input" style="max-width:260px" placeholder="Search by name or key..." />
      <select id="proj-team" class="select" style="max-width:190px">
        <option value="">All teams</option>
      </select>
      <select id="proj-status" class="select" style="max-width:160px">
        <option value="">All statuses</option>
        <option value="planning">Planning</option>
        <option value="active">Active</option>
        <option value="on_hold">On Hold</option>
        <option value="completed">Completed</option>
        <option value="archived">Archived</option>
      </select>
      <select id="proj-vis" class="select" style="max-width:155px">
        <option value="">All visibility</option>
        <option value="private">Private</option>
        <option value="team">Team</option>
      </select>
    </div>

    <div id="projects-grid-host">${skeletonCards()}</div>
  `;

  const host = container.querySelector("#projects-grid-host");
  const teamSel = container.querySelector("#proj-team");

  try {
    const tRes = await api.listTeams({ per_page: 100 });
    const teams = tRes.data || [];
    teamSel.innerHTML =
      `<option value="">All teams</option>` +
      teams.map((t) => `<option value="${esc(t.id)}">${esc(t.name)}</option>`).join("");
  } catch {
    // keep default option
  }

  async function load() {
    host.innerHTML = `<div class="grid-3">${[0, 1, 2].map(() => `<div class="skeleton" style="height:190px"></div>`).join("")}</div>`;
    try {
      const res = await api.listProjects({
        search: filterSearch,
        team_id: filterTeamId,
        status: filterStatus,
        visibility: filterVisibility,
        per_page: 50,
      });
      const projects = res.data || [];
      if (!projects.length) {
        host.innerHTML = `
          <div class="empty-state">
            <div class="empty-icon">${icon("folder", 24)}</div>
            <h3 class="empty-title">No projects found</h3>
            <p class="empty-desc">Try clearing filters or create a new project to start organizing tasks.</p>
            ${isWorkspacePM() ? `<button type="button" class="btn btn-primary btn-sm" id="empty-create-proj">${icon("plus", 15)} Create Project</button>` : ""}
          </div>
        `;
        host.querySelector("#empty-create-proj")?.addEventListener("click", () =>
          openProjectFormModal(null, { onSaved: load })
        );
        return;
      }

      host.innerHTML = `
        <div class="grid-3">
          ${projects
            .map((p) => {
              const visBadge =
                p.visibility === "private"
                  ? `<span class="badge badge-neutral">${icon("lock", 11)} Private</span>`
                  : `<span class="badge badge-violet">${icon("globe", 11)} Team</span>`;
              return `
                <div class="project-card">
                  <div class="row-between">
                    <div class="row-gap" style="gap:6px">
                      <span class="badge badge-indigo">${esc(p.key)}</span>
                      ${visBadge}
                    </div>
                    <span class="badge badge-neutral" style="text-transform:capitalize">${esc(p.status.replace("_", " "))}</span>
                  </div>

                  <div>
                    <a href="/projects/${esc(p.id)}" data-link style="font-size:16px;font-weight:700;color:var(--text);display:block;margin-bottom:4px">${esc(p.name)}</a>
                    <p style="margin:0;font-size:12.5px;color:var(--text-muted);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden">
                      ${esc(p.description || "No description provided.")}
                    </p>
                  </div>

                  <div>
                    <div class="row-between" style="font-size:12px;margin-bottom:6px">
                      <span style="color:var(--text-muted)">Progress (${p.completed_task_count}/${p.task_count} tasks)</span>
                      <strong class="tabular-nums">${p.progress_percent}%</strong>
                    </div>
                    <div class="progress-track"><div class="progress-fill" style="width:${p.progress_percent}%"></div></div>
                  </div>

                  <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;font-size:11.5px;color:var(--text-muted)">
                    ${
                      (p.project_managers || []).length
                        ? `<span class="badge badge-violet">${icon("shield", 11)} PM: ${esc(p.project_managers.map((m) => m.full_name).join(", "))}</span>`
                        : `<span class="badge badge-warning">No PM assigned</span>`
                    }
                    ${p.team_name ? `<span class="badge badge-neutral">${icon("users", 11)} ${esc(p.team_name)}</span>` : ""}
                  </div>

                  <div class="row-between" style="padding-top:10px;border-top:1px solid var(--border);font-size:12px;color:var(--text-muted)">
                    <span>${icon("users", 13)} ${p.member_count} member${p.member_count === 1 ? "" : "s"}</span>
                    <span>Due ${esc(formatShortDate(p.due_date))}</span>
                  </div>

                  <div class="row-between">
                    <a href="/projects/${esc(p.id)}" data-link class="btn btn-subtle btn-sm">Open Board</a>
                    ${
                      p.can_manage
                        ? `<div class="row-gap" style="gap:4px">
                            <button type="button" class="btn btn-ghost btn-xs proj-edit-btn" data-pid="${esc(p.id)}" title="Edit">${icon("edit", 14)}</button>
                            <button type="button" class="btn btn-ghost btn-xs proj-del-btn" data-pid="${esc(p.id)}" data-pname="${esc(p.name)}" title="Delete" style="color:var(--danger)">${icon("trash", 14)}</button>
                          </div>`
                        : ""
                    }
                  </div>
                </div>
              `;
            })
            .join("")}
        </div>
      `;

      host.querySelectorAll(".proj-edit-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          const target = projects.find((x) => x.id === btn.dataset.pid);
          if (target) openProjectFormModal(target, { onSaved: load });
        });
      });

      host.querySelectorAll(".proj-del-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          confirmDialog({
            title: `Delete "${btn.dataset.pname}"?`,
            description: "All tasks, comments, and labels in this project will be deleted. Immutable audit logs remain preserved.",
            confirmLabel: "Delete Project",
            onConfirm: async () => {
              await api.deleteProject(btn.dataset.pid);
              toast("Project deleted.", "success");
              load();
            },
          });
        });
      });
    } catch (err) {
      host.innerHTML = errorStateHtml(err.message || "Unable to load projects.");
      host.querySelector("#retry-page-btn")?.addEventListener("click", load);
    }
  }

  container.querySelector("#btn-create-project")?.addEventListener("click", () =>
    openProjectFormModal(null, { onSaved: load })
  );

  let timer = null;
  container.querySelector("#proj-search").addEventListener("input", (e) => {
    clearTimeout(timer);
    filterSearch = e.target.value.trim();
    timer = setTimeout(load, 220);
  });
  teamSel.addEventListener("change", (e) => {
    filterTeamId = e.target.value;
    load();
  });
  container.querySelector("#proj-status").addEventListener("change", (e) => {
    filterStatus = e.target.value;
    load();
  });
  container.querySelector("#proj-vis").addEventListener("change", (e) => {
    filterVisibility = e.target.value;
    load();
  });

  await load();
}
