import { api } from "../api.js";
import { openCreateTaskModal, openTaskDetailModal } from "../components/taskModal.js";
import { icon } from "../icons.js";
import { canMoveTask, state } from "../state.js";
import {
  confirmDialog,
  esc,
  errorStateHtml,
  formatDueShort,
  formatRelative,
  formatShortDate,
  formatUserOption,
  priorityBadge,
  renderAvatar,
  roleBadge,
  skeletonBoard,
  specialtyBadge,
  STATUS_META,
  toast,
} from "../ui.js";
import { openProjectFormModal } from "./projects.js";

const COLUMNS = ["todo", "in_progress", "in_review", "done"];

export async function renderProjectBoardPage(container, projectId) {
  let activeTab = "board";
  let project = null;
  let tasks = [];
  let draggedTaskId = null;

  container.innerHTML = `
    <div style="margin-bottom:14px">
      <a href="/projects" data-link class="btn btn-ghost btn-xs">${icon("arrowLeft", 14)} All Projects</a>
    </div>
    <div id="pb-host">${skeletonBoard()}</div>
  `;
  const host = container.querySelector("#pb-host");

  async function load() {
    try {
      const [pRes, tRes] = await Promise.all([
        api.getProject(projectId),
        api.listTasks({ project_id: projectId, sort_by: "position", sort_order: "asc", per_page: 200 }),
      ]);
      project = pRes.data;
      tasks = tRes.data || [];
      render();
    } catch (err) {
      host.innerHTML = errorStateHtml(err.message || "Unable to open project.");
      host.querySelector("#retry-page-btn")?.addEventListener("click", load);
    }
  }

  function render() {
    const canManage = Boolean(project.can_manage);
    const canManageTasks = Boolean(project.can_manage_tasks);
    const visBadge =
      project.visibility === "private"
        ? `<span class="badge badge-neutral">${icon("lock", 11)} Private</span>`
        : `<span class="badge badge-violet">${icon("globe", 11)} Team (${esc(project.team_name || "")})</span>`;

    host.innerHTML = `
      <div class="page-header" style="margin-bottom:14px">
        <div>
          <div class="row-gap" style="gap:8px;margin-bottom:4px">
            <span class="badge badge-indigo">${esc(project.key)}</span>
            ${visBadge}
            <span class="badge badge-neutral" style="text-transform:capitalize">${esc(project.status.replace("_", " "))}</span>
          </div>
          <h1 class="page-title">${esc(project.name)}</h1>
          <p class="page-subtitle">${esc(project.description || "Organize tasks across Kanban columns below.")}</p>
        </div>
        <div class="page-actions">
          ${canManageTasks ? `<button type="button" class="btn btn-primary btn-sm" id="pb-add-task">${icon("plus", 15)} Add Task</button>` : ""}
          ${
            canManage
              ? `<button type="button" class="btn btn-outline btn-sm" id="pb-edit-proj">${icon("edit", 14)} Edit</button>
                 <button type="button" class="btn btn-outline btn-sm" id="pb-del-proj" style="color:var(--danger)">${icon("trash", 14)}</button>`
              : ""
          }
        </div>
      </div>

      <div class="card" style="padding:12px 18px;margin-bottom:18px">
        <div class="row-between" style="flex-wrap:wrap;gap:12px">
          <div class="row-gap" style="gap:18px;font-size:12.5px;color:var(--text-secondary)">
            <span><strong>${project.completed_task_count}</strong> / ${project.task_count} tasks done (<strong>${project.progress_percent}%</strong>)</span>
            <span>Timeline: <strong>${esc(formatShortDate(project.start_date))}</strong> → <strong>${esc(formatShortDate(project.due_date))}</strong></span>
            <span>Managers: <strong>${esc((project.project_managers || []).map((m) => m.user.full_name).join(", ") || "—")}</strong></span>
          </div>
          <div style="width:180px">
            <div class="progress-track"><div class="progress-fill" style="width:${project.progress_percent}%"></div></div>
          </div>
        </div>
      </div>

      <div class="toolbar">
        <div class="tabs">
          <button type="button" class="tab-btn ${activeTab === "board" ? "active" : ""}" data-tab="board">${icon("folder", 14)} Kanban Board</button>
          <button type="button" class="tab-btn ${activeTab === "members" ? "active" : ""}" data-tab="members">${icon("users", 14)} Members (${project.members.length})</button>
          ${canManageTasks ? `<button type="button" class="tab-btn ${activeTab === "labels" ? "active" : ""}" data-tab="labels">${icon("tag", 14)} Labels (${project.labels.length})</button>` : ""}
          <button type="button" class="tab-btn ${activeTab === "activity" ? "active" : ""}" data-tab="activity">${icon("clock", 14)} Activity</button>
        </div>
      </div>

      <div id="pb-tab-content"></div>
    `;

    host.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeTab = btn.dataset.tab;
        render();
      });
    });

    host.querySelector("#pb-add-task")?.addEventListener("click", () =>
      openCreateTaskModal({ defaultProjectId: project.id, onCreated: load })
    );

    host.querySelector("#pb-edit-proj")?.addEventListener("click", () =>
      openProjectFormModal(project, { onSaved: load })
    );

    host.querySelector("#pb-del-proj")?.addEventListener("click", () => {
      confirmDialog({
        title: `Delete "${project.name}"?`,
        description: "This deletes all tasks and comments in this project while keeping immutable audit logs.",
        confirmLabel: "Delete Project",
        onConfirm: async () => {
          await api.deleteProject(project.id);
          toast("Project deleted.", "success");
          state.navigate("/projects", { replace: true });
        },
      });
    });

    const tabHost = host.querySelector("#pb-tab-content");
    if (activeTab === "board") renderKanban(tabHost, canManageTasks);
    else if (activeTab === "members") renderMembersTab(tabHost, canManage);
    else if (activeTab === "labels") renderLabelsTab(tabHost, canManageTasks);
    else renderActivityTab(tabHost);
  }

  function renderKanban(tabHost, canManage) {
    tabHost.innerHTML = `
      <div class="kanban-board">
        ${COLUMNS.map((colStatus) => {
          const meta = STATUS_META[colStatus];
          const colTasks = tasks.filter((t) => t.status === colStatus);
          return `
            <div class="kanban-col" data-status="${colStatus}">
              <div class="kanban-col-header">
                <div class="kanban-col-title">
                  <span class="badge-dot" style="background:${meta.dot};width:8px;height:8px"></span>
                  <span>${esc(meta.label)}</span>
                  <span class="kanban-count tabular-nums">${colTasks.length}</span>
                </div>
                ${
                  canManage
                    ? `<button type="button" class="btn btn-ghost btn-xs col-add-btn" data-status="${colStatus}" title="Add task to ${esc(meta.label)}">${icon("plus", 14)}</button>`
                    : ""
                }
              </div>
              <div class="kanban-list">
                ${
                  colTasks.length === 0
                    ? `<div style="padding:20px 10px;text-align:center;font-size:12px;color:var(--text-muted);border:1px dashed var(--border);border-radius:10px">Drop task here</div>`
                    : colTasks
                        .map((t) => {
                          const draggable = canMoveTask(t, canManage);
                          const showClaim =
                            state.user?.role === "member" &&
                            !canManage &&
                            t.assignee_id === null &&
                            t.created_by !== state.user?.id;
                          return `
                            <div class="task-card" data-tid="${esc(t.id)}" draggable="${draggable ? "true" : "false"}">
                              ${
                                t.labels?.length
                                  ? `<div class="row-gap" style="gap:4px">${t.labels
                                      .map((l) => `<span class="label-pill" style="background:${esc(l.color)}">${esc(l.name)}</span>`)
                                      .join("")}</div>`
                                  : ""
                              }
                              <h4 class="task-card-title">${esc(t.title)}</h4>
                              <div class="row-gap" style="gap:6px">
                                ${priorityBadge(t.priority)}
                                ${formatDueShort(t.due_date, t.is_overdue)}
                              </div>
                              ${
                                showClaim
                                  ? `<button type="button" class="btn btn-subtle btn-xs card-claim-btn" data-tid="${esc(t.id)}">${icon("hand", 12)} Claim to work on this</button>`
                                  : ""
                              }
                              <div class="task-card-meta">
                                <div class="row-gap" style="gap:6px">
                                  ${t.assignee ? renderAvatar(t.assignee, "xs") : `<span style="font-size:11px">Unassigned</span>`}
                                  ${t.assignee ? `<span style="font-size:11.5px;max-width:110px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(t.assignee.full_name)}</span>` : ""}
                                </div>
                                <span class="row-gap" style="gap:4px">${icon("comment", 12)} ${t.comments_count || 0}</span>
                              </div>
                            </div>
                          `;
                        })
                        .join("")
                }
              </div>
            </div>
          `;
        }).join("")}
      </div>
    `;

    // Add task directly into column
    tabHost.querySelectorAll(".col-add-btn").forEach((btn) => {
      btn.addEventListener("click", () =>
        openCreateTaskModal({ defaultProjectId: project.id, defaultStatus: btn.dataset.status, onCreated: load })
      );
    });

    // Claim button on unassigned cards
    tabHost.querySelectorAll(".card-claim-btn").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        e.stopPropagation();
        btn.disabled = true;
        try {
          await api.claimTask(btn.dataset.tid);
          toast("Task claimed!", "success");
          load();
        } catch (err) {
          toast(err.message || "Could not claim task.", "error");
          btn.disabled = false;
        }
      });
    });

    // Card click + HTML5 drag-and-drop
    tabHost.querySelectorAll(".task-card").forEach((card) => {
      card.addEventListener("click", () => openTaskDetailModal(card.dataset.tid, { onUpdated: load }));
      card.addEventListener("dragstart", (e) => {
        if (card.getAttribute("draggable") !== "true") {
          e.preventDefault();
          return;
        }
        draggedTaskId = card.dataset.tid;
        card.classList.add("dragging");
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", draggedTaskId);
      });
      card.addEventListener("dragend", () => {
        card.classList.remove("dragging");
        draggedTaskId = null;
        tabHost.querySelectorAll(".kanban-col").forEach((c) => c.classList.remove("drag-over"));
      });
    });

    tabHost.querySelectorAll(".kanban-col").forEach((col) => {
      col.addEventListener("dragover", (e) => {
        e.preventDefault();
        col.classList.add("drag-over");
      });
      col.addEventListener("dragleave", () => col.classList.remove("drag-over"));
      col.addEventListener("drop", async (e) => {
        e.preventDefault();
        col.classList.remove("drag-over");
        const tid = draggedTaskId || e.dataTransfer.getData("text/plain");
        const newStatus = col.dataset.status;
        if (!tid || !newStatus) return;
        const current = tasks.find((t) => t.id === tid);
        if (!current || current.status === newStatus) return;

        // Optimistic UI update with rollback on error
        const prevStatus = current.status;
        current.status = newStatus;
        render();
        try {
          await api.moveTaskStatus(tid, { status: newStatus });
          await load();
        } catch (err) {
          current.status = prevStatus;
          render();
          toast(err.message || "Could not move task.", "error");
        }
      });
    });
  }

  async function renderMembersTab(tabHost, canManage) {
    const isAdminUser = state.user?.role === "admin";
    let allUsers = [];
    if (canManage) {
      try {
        // Admin assigns Project Managers only; PM adds regular Members
        const roleFilter = isAdminUser ? "project_manager" : "member";
        allUsers = (await api.listUsers({ role: roleFilter, per_page: 100 })).data || [];
      } catch {
        allUsers = [];
      }
    }
    const existingIds = new Set(project.members.map((m) => m.user_id));
    const available = allUsers.filter((u) => !existingIds.has(u.id));

    tabHost.innerHTML = `
      <div class="stack-lg">
        ${
          canManage
            ? `
          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">${isAdminUser ? "Assign Project Manager" : "Add Project Member"}</h3>
                <p class="card-subtitle">${isAdminUser ? "Admins assign Project Managers; the Project Manager adds execution members and tasks." : "Add workspace Members so you can assign them tasks on the Kanban board."}</p>
              </div>
            </div>
            <div class="card-body">
              <form id="add-pm-form" class="row-gap">
                <select class="select" name="user_id" style="max-width:360px" required>
                  <option value="">${isAdminUser ? "Select a Project Manager..." : "Select a Member..."}</option>
                  ${available.map((u) => `<option value="${esc(u.id)}">${esc(formatUserOption(u))}</option>`).join("")}
                </select>
                <input type="hidden" name="role" value="${isAdminUser ? "project_manager" : "member"}" />
                <button type="submit" class="btn btn-primary btn-sm" ${available.length ? "" : "disabled"}>
                  ${isAdminUser ? "Assign Project Manager" : "Add Member"}
                </button>
              </form>
            </div>
          </div>
        `
            : ""
        }
        <div class="card">
          <div class="table-wrap">
            <table class="table">
              <thead>
                <tr><th>Member</th><th>Specialty</th><th>Project Role</th><th>Joined</th>${canManage ? "<th>Actions</th>" : ""}</tr>
              </thead>
              <tbody>
                ${project.members
                  .map(
                    (m) => `
                  <tr>
                    <td>
                      <div class="row-gap" style="gap:10px">
                        ${renderAvatar(m.user, "sm")}
                        <div>
                          <div style="font-weight:600">${esc(m.user.full_name)}</div>
                          <div style="font-size:11.5px;color:var(--text-muted)">${esc(m.user.email)}</div>
                        </div>
                      </div>
                    </td>
                    <td>${specialtyBadge(m.user.job_title)}</td>
                    <td>${roleBadge(m.role)}</td>
                    <td style="color:var(--text-muted)">${esc(formatShortDate(m.joined_at))}</td>
                    ${
                      canManage
                        ? `<td>
                            ${
                              (isAdminUser && m.role === "project_manager") ||
                              (!isAdminUser && m.role === "member")
                                ? `<button type="button" class="btn btn-ghost btn-xs rem-pm-btn" data-uid="${esc(m.user_id)}" data-uname="${esc(m.user.full_name)}" style="color:var(--danger)" title="Remove">${icon("trash", 14)} Remove</button>`
                                : `<span style="font-size:11.5px;color:var(--text-muted)">—</span>`
                            }
                          </td>`
                        : ""
                    }
                  </tr>
                `
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;

    tabHost.querySelector("#add-pm-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = e.target;
      if (!f.user_id.value) return;
      try {
        await api.addProjectMember(project.id, { user_id: f.user_id.value, role: f.role.value });
        toast("Member added and notified!", "success");
        load();
      } catch (err) {
        toast(err.message || "Could not add member.", "error");
      }
    });

    tabHost.querySelectorAll(".toggle-pm-role").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await api.updateProjectMemberRole(project.id, btn.dataset.uid, btn.dataset.next);
          toast("Project role updated.", "success");
          load();
        } catch (err) {
          toast(err.message || "Could not update role.", "error");
        }
      });
    });

    tabHost.querySelectorAll(".rem-pm-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        confirmDialog({
          title: `Remove ${btn.dataset.uname}?`,
          description: "They will lose explicit project access.",
          confirmLabel: "Remove",
          onConfirm: async () => {
            await api.removeProjectMember(project.id, btn.dataset.uid);
            toast("Member removed.", "success");
            load();
          },
        });
      });
    });
  }

  function renderLabelsTab(tabHost, canManage) {
    tabHost.innerHTML = `
      <div class="stack-lg">
        ${
          canManage
            ? `
          <div class="card">
            <div class="card-header"><h3 class="card-title">Create Task Label</h3></div>
            <div class="card-body">
              <form id="add-lbl-form" class="row-gap">
                <input class="input" name="name" placeholder="e.g. Backend, QA, Blocked" style="max-width:240px" required />
                <input class="input" name="color" type="color" value="#4F46E5" style="width:52px;padding:3px" />
                <button type="submit" class="btn btn-primary btn-sm">Add Label</button>
              </form>
            </div>
          </div>
        `
            : ""
        }
        <div class="card">
          <div class="card-body">
            <div class="row-gap" style="gap:10px">
              ${project.labels
                .map(
                  (l) => `
                <div class="row-gap" style="padding:7px 10px;border:1px solid var(--border);border-radius:10px">
                  <span class="label-pill" style="background:${esc(l.color)}">${esc(l.name)}</span>
                  <span style="font-size:11.5px;color:var(--text-muted)">${esc(l.color)}</span>
                  ${canManage ? `<button type="button" class="btn btn-ghost btn-xs del-lbl-btn" data-lid="${esc(l.id)}" style="color:var(--danger)">${icon("x", 13)}</button>` : ""}
                </div>
              `
                )
                .join("")}
            </div>
          </div>
        </div>
      </div>
    `;

    tabHost.querySelector("#add-lbl-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api.createLabel(project.id, { name: e.target.name.value.trim(), color: e.target.color.value });
        toast("Label created.", "success");
        load();
      } catch (err) {
        toast(err.message || "Could not create label.", "error");
      }
    });

    tabHost.querySelectorAll(".del-lbl-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await api.deleteLabel(project.id, btn.dataset.lid);
          toast("Label deleted.", "success");
          load();
        } catch (err) {
          toast(err.message || "Could not delete label.", "error");
        }
      });
    });
  }

  async function renderActivityTab(tabHost) {
    tabHost.innerHTML = `<div class="skeleton" style="height:200px"></div>`;
    try {
      const items = (await api.projectActivity(project.id, { per_page: 30 })).data || [];
      tabHost.innerHTML = `
        <div class="card">
          ${
            items.length === 0
              ? `<p style="padding:20px;font-size:13px;color:var(--text-muted);margin:0">No project activity recorded yet.</p>`
              : items
                  .map(
                    (a) => `
                  <div class="feed-item">
                    ${renderAvatar(a.actor, "sm")}
                    <div>
                      <div style="font-size:13px"><strong>${esc(a.actor?.full_name || "System")}</strong> ${esc(a.action.replace(".", " › ").replace(/_/g, " "))}</div>
                      <div style="font-size:11.5px;color:var(--text-muted)">${esc(formatRelative(a.created_at))}</div>
                    </div>
                  </div>
                `
                  )
                  .join("")
          }
        </div>
      `;
    } catch (err) {
      tabHost.innerHTML = errorStateHtml(err.message || "Could not load project activity.");
    }
  }

  await load();
}
