import { api } from "../api.js";
import { renderDonutChart } from "../charts.js";
import { openCreateTaskModal, openTaskDetailModal } from "../components/taskModal.js";
import { openProjectFormModal } from "./projects.js";
import { icon } from "../icons.js";
import { state } from "../state.js";
import {
  esc,
  errorStateHtml,
  formatDueShort,
  formatRelative,
  priorityBadge,
  renderAvatar,
  skeletonCards,
  statusBadge,
} from "../ui.js";

export async function renderDashboardPage(container) {
  const role = state.user?.role || "member";
  const isAdmin = role === "admin";
  const isPM = role === "project_manager";
  const isMember = role === "member";
  let includeDeletedAudit = false;

  const subtitle = isAdmin
    ? "Workspace governance overview — monitor users, teams, all projects (including private), and audit logs."
    : isPM
      ? "Project delivery overview — track managed projects, assign tasks to members, and watch deadlines."
      : "Your personal workspace — stay focused on assigned tasks, upcoming deadlines, and project updates.";

  const actionsHtml = isAdmin
    ? `
      <a href="/settings?tab=admin" data-link class="btn btn-outline btn-sm">${icon("shield", 15)} Manage Users &amp; Roles</a>
      <button type="button" class="btn btn-primary btn-sm" id="dash-new-project">${icon("plus", 15)} New Project</button>
    `
    : isPM
      ? `
        <a href="/projects" data-link class="btn btn-outline btn-sm">${icon("folder", 15)} Managed Projects</a>
        <button type="button" class="btn btn-primary btn-sm" id="dash-new-task">${icon("plus", 15)} Assign Task</button>
      `
      : `
        <a href="/my-tasks" data-link class="btn btn-primary btn-sm">${icon("checkSquare", 15)} Open My Tasks</a>
        <a href="/projects" data-link class="btn btn-outline btn-sm">${icon("folder", 15)} My Projects</a>
      `;

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">Welcome back, ${esc(state.user?.full_name?.split(" ")[0] || "there")}</h1>
        <p class="page-subtitle">${subtitle}</p>
      </div>
      <div class="page-actions">${actionsHtml}</div>
    </div>
    <div id="dash-body">${skeletonCards()}</div>
  `;

  container.querySelector("#dash-new-task")?.addEventListener("click", () =>
    openCreateTaskModal({ onCreated: () => load() })
  );
  container.querySelector("#dash-new-project")?.addEventListener("click", () =>
    openProjectFormModal(null, { onSaved: () => load() })
  );

  const body = container.querySelector("#dash-body");

  async function load() {
    try {
      const [dashRes, actRes] = await Promise.all([
        api.getDashboard(),
        api.listActivity({ per_page: 8, include_deleted: isAdmin && includeDeletedAudit ? "true" : "" }),
      ]);
      const d = dashRes.data;
      const s = d.summary;
      const p = d.personal_tasks;
      const ao = d.admin_overview;
      const portfolio = d.tasks_by_status || { todo: 0, in_progress: 0, in_review: 0, done: 0 };
      const activities = actRes.data || [];

      let kpiHtml = "";
      if (isAdmin && ao) {
        kpiHtml = `
          <div class="kpi-card">
            <div>
              <div class="kpi-label">Workspace Users</div>
              <div class="kpi-value tabular-nums">${ao.active_users}</div>
              <div class="kpi-foot">${ao.admins_count} Admin • ${ao.pms_count} PM • ${ao.members_count} Members</div>
            </div>
            <div class="kpi-icon" style="background:var(--secondary-soft);color:var(--secondary)">${icon("users", 20)}</div>
          </div>
          <div class="kpi-card">
            <div>
              <div class="kpi-label">Teams &amp; Projects</div>
              <div class="kpi-value tabular-nums">${ao.total_teams} / ${s.total_projects}</div>
              <div class="kpi-foot">Teams / Projects (${ao.private_projects} private)</div>
            </div>
            <div class="kpi-icon" style="background:var(--primary-soft);color:var(--primary)">${icon("folder", 20)}</div>
          </div>
          <div class="kpi-card">
            <div>
              <div class="kpi-label">Workspace Completion</div>
              <div class="kpi-value tabular-nums">${s.completion_percentage}%</div>
              <div class="kpi-foot">${s.completed_tasks} done • ${s.pending_tasks} pending</div>
            </div>
            <div class="kpi-icon" style="background:var(--success-soft);color:var(--success)">${icon("check", 20)}</div>
          </div>
          <div class="kpi-card">
            <div>
              <div class="kpi-label">Overdue &amp; Unassigned</div>
              <div class="kpi-value tabular-nums" style="color:${s.overdue_tasks > 0 ? "var(--danger)" : "inherit"}">${s.overdue_tasks}</div>
              <div class="kpi-foot">${s.unassigned_tasks} unassigned across workspace</div>
            </div>
            <div class="kpi-icon" style="background:var(--danger-soft);color:var(--danger)">${icon("alert", 20)}</div>
          </div>
        `;
      } else if (isPM) {
        kpiHtml = `
          <div class="kpi-card">
            <div>
              <div class="kpi-label">Managed Projects</div>
              <div class="kpi-value tabular-nums">${s.total_projects}</div>
              <div class="kpi-foot">Active projects under your scope</div>
            </div>
            <div class="kpi-icon" style="background:var(--primary-soft);color:var(--primary)">${icon("folder", 20)}</div>
          </div>
          <div class="kpi-card">
            <div>
              <div class="kpi-label">Total / Pending Tasks</div>
              <div class="kpi-value tabular-nums">${s.total_tasks}</div>
              <div class="kpi-foot">${s.pending_tasks} pending • ${s.unassigned_tasks} unassigned</div>
            </div>
            <div class="kpi-icon" style="background:var(--secondary-soft);color:var(--secondary)">${icon("checkSquare", 20)}</div>
          </div>
          <div class="kpi-card">
            <div>
              <div class="kpi-label">Completed Tasks</div>
              <div class="kpi-value tabular-nums">${s.completed_tasks}</div>
              <div class="kpi-foot">${s.completion_percentage}% team completion rate</div>
            </div>
            <div class="kpi-icon" style="background:var(--success-soft);color:var(--success)">${icon("check", 20)}</div>
          </div>
          <div class="kpi-card">
            <div>
              <div class="kpi-label">Overdue Tasks</div>
              <div class="kpi-value tabular-nums" style="color:${s.overdue_tasks > 0 ? "var(--danger)" : "inherit"}">${s.overdue_tasks}</div>
              <div class="kpi-foot">Past deadline across managed projects</div>
            </div>
            <div class="kpi-icon" style="background:var(--danger-soft);color:var(--danger)">${icon("alert", 20)}</div>
          </div>
        `;
      } else {
        kpiHtml = `
          <div class="kpi-card">
            <div>
              <div class="kpi-label">My Assigned Tasks</div>
              <div class="kpi-value tabular-nums">${p.total}</div>
              <div class="kpi-foot">Across ${s.total_projects} authorized project${s.total_projects === 1 ? "" : "s"}</div>
            </div>
            <div class="kpi-icon" style="background:var(--primary-soft);color:var(--primary)">${icon("checkSquare", 20)}</div>
          </div>
          <div class="kpi-card">
            <div>
              <div class="kpi-label">Active (In Progress / Review)</div>
              <div class="kpi-value tabular-nums">${p.in_progress + p.in_review}</div>
              <div class="kpi-foot">${p.todo} waiting in To Do</div>
            </div>
            <div class="kpi-icon" style="background:var(--secondary-soft);color:var(--secondary)">${icon("clock", 20)}</div>
          </div>
          <div class="kpi-card">
            <div>
              <div class="kpi-label">Completed by Me</div>
              <div class="kpi-value tabular-nums">${p.done}</div>
              <div class="kpi-foot">${p.total > 0 ? Math.round((p.done / p.total) * 100) : 0}% of my tasks done</div>
            </div>
            <div class="kpi-icon" style="background:var(--success-soft);color:var(--success)">${icon("check", 20)}</div>
          </div>
          <div class="kpi-card">
            <div>
              <div class="kpi-label">My Overdue Tasks</div>
              <div class="kpi-value tabular-nums" style="color:${p.overdue > 0 ? "var(--danger)" : "inherit"}">${p.overdue}</div>
              <div class="kpi-foot">${p.overdue > 0 ? "Needs immediate attention" : "All caught up!"}</div>
            </div>
            <div class="kpi-icon" style="background:var(--danger-soft);color:var(--danger)">${icon("alert", 20)}</div>
          </div>
        `;
      }

      body.innerHTML = `
        <div class="kpi-grid">${kpiHtml}</div>

        <div class="grid-dash" style="margin-bottom:18px">
          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">Project Progress</h3>
                <p class="card-subtitle">Live task completion across your authorized projects</p>
              </div>
              ${!isMember ? `<a href="/analytics" data-link class="btn btn-ghost btn-xs">Full Analytics</a>` : `<a href="/projects" data-link class="btn btn-ghost btn-xs">All Projects</a>`}
            </div>
            <div class="card-body">
              ${
                d.project_progress.length === 0
                  ? `<p style="font-size:13px;color:var(--text-muted);margin:8px 0">No projects yet.</p>`
                  : `<div class="stack-sm">
                      ${d.project_progress
                        .map(
                          (pr) => `
                        <a href="/projects/${esc(pr.project_id)}" data-link style="display:block;padding:10px 12px;border:1px solid var(--border);border-radius:10px;color:inherit;text-decoration:none">
                          <div class="row-between" style="margin-bottom:6px">
                            <span class="row-gap" style="gap:8px">
                              <span class="badge badge-indigo">${esc(pr.key)}</span>
                              <strong style="font-size:13px">${esc(pr.name)}</strong>
                            </span>
                            <span style="font-size:12px;color:var(--text-muted)" class="tabular-nums">${pr.completed_tasks}/${pr.total_tasks} • <strong>${pr.progress_percent}%</strong></span>
                          </div>
                          <div class="progress-track"><div class="progress-fill" style="width:${pr.progress_percent}%"></div></div>
                        </a>
                      `
                        )
                        .join("")}
                    </div>`
              }
            </div>
          </div>

          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">${isMember ? "Personal Task Overview" : isAdmin ? "Workspace Tasks by Status" : "Managed Tasks by Status"}</h3>
                <p class="card-subtitle">${isMember ? "Your assigned tasks by column" : "Real-time task breakdown across projects"}</p>
              </div>
              ${isMember ? `<a href="/my-tasks" data-link class="btn btn-ghost btn-xs">My Tasks</a>` : `<a href="/analytics" data-link class="btn btn-ghost btn-xs">Analytics</a>`}
            </div>
            <div class="card-body">
              ${
                isMember
                  ? renderDonutChart(
                      [
                        { label: "To Do", value: p.todo, color: "#94a3b8" },
                        { label: "In Progress", value: p.in_progress, color: "#4f46e5" },
                        { label: "In Review", value: p.in_review, color: "#7c3aed" },
                        { label: "Done", value: p.done, color: "#059669" },
                      ],
                      String(p.total),
                      "My Tasks"
                    )
                  : renderDonutChart(
                      [
                        { label: "To Do", value: portfolio.todo, color: "#94a3b8" },
                        { label: "In Progress", value: portfolio.in_progress, color: "#4f46e5" },
                        { label: "In Review", value: portfolio.in_review, color: "#7c3aed" },
                        { label: "Done", value: portfolio.done, color: "#059669" },
                      ],
                      String(s.total_tasks),
                      "All Tasks"
                    )
              }
            </div>
          </div>
        </div>

        <div class="grid-2">
          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">Upcoming Deadlines</h3>
                <p class="card-subtitle">Non-completed tasks due within the next 7 days</p>
              </div>
              <a href="/calendar" data-link class="btn btn-ghost btn-xs">Calendar</a>
            </div>
            <div class="card-body" style="padding:0">
              ${
                d.upcoming_deadlines.length === 0
                  ? `<p style="padding:20px;font-size:13px;color:var(--text-muted);margin:0">No upcoming deadlines in the next 7 days.</p>`
                  : d.upcoming_deadlines
                      .map(
                        (t) => `
                    <div class="feed-item dash-task-row" data-tid="${esc(t.id)}" style="cursor:pointer">
                      <div style="flex:1;min-width:0">
                        <div style="font-size:13.5px;font-weight:600;margin-bottom:4px">${esc(t.title)}</div>
                        <div class="row-gap" style="gap:6px">
                          <span class="badge badge-indigo">${esc(t.project_key)}</span>
                          ${statusBadge(t.status)}
                          ${priorityBadge(t.priority)}
                        </div>
                      </div>
                      <div style="text-align:right">
                        ${formatDueShort(t.due_date, false)}
                        <div style="font-size:11px;color:var(--text-muted);margin-top:4px">${esc(t.assignee_name || "Unassigned")}</div>
                      </div>
                    </div>
                  `
                      )
                      .join("")
              }
            </div>
          </div>

          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">${isAdmin ? "Workspace Activity & Audit Log" : "Recent Activity"}</h3>
                <p class="card-subtitle">Latest changes across authorized projects</p>
              </div>
              ${
                isAdmin
                  ? `<label class="row-gap" style="font-size:11.5px;cursor:pointer;color:var(--text-muted)">
                      <input type="checkbox" id="admin-audit-deleted" ${includeDeletedAudit ? "checked" : ""} /> Include deleted
                    </label>`
                  : ""
              }
            </div>
            <div class="card-body" style="padding:0">
              ${
                activities.length === 0
                  ? `<p style="padding:20px;font-size:13px;color:var(--text-muted);margin:0">No recorded activity yet.</p>`
                  : activities
                      .map((a) => {
                        const label = a.action.replace(".", " › ").replace(/_/g, " ");
                        const target = a.metadata?.task_title || a.metadata?.project_name || a.metadata?.team_name || a.entity_type;
                        return `
                          <div class="feed-item">
                            ${renderAvatar(a.actor, "sm")}
                            <div style="flex:1;min-width:0">
                              <div style="font-size:13px">
                                <strong>${esc(a.actor?.full_name || "System")}</strong>
                                <span style="color:var(--text-secondary)"> ${esc(label)}: </span>
                                <strong>${esc(target)}</strong>
                              </div>
                              <div style="font-size:11.5px;color:var(--text-muted);margin-top:2px">${esc(formatRelative(a.created_at))}</div>
                            </div>
                          </div>
                        `;
                      })
                      .join("")
              }
            </div>
          </div>
        </div>
      `;

      body.querySelectorAll(".dash-task-row").forEach((row) => {
        row.addEventListener("click", () =>
          openTaskDetailModal(row.dataset.tid, { onUpdated: load })
        );
      });

      body.querySelector("#admin-audit-deleted")?.addEventListener("change", (e) => {
        includeDeletedAudit = e.target.checked;
        load();
      });
    } catch (err) {
      body.innerHTML = errorStateHtml(err.message || "Failed to load dashboard.");
      body.querySelector("#retry-page-btn")?.addEventListener("click", load);
    }
  }

  await load();
}
