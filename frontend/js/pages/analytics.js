import { api } from "../api.js";
import { renderDonutChart, renderHorizontalBars, renderTrendChart } from "../charts.js";
import { openTaskDetailModal } from "../components/taskModal.js";
import { icon } from "../icons.js";
import { esc, errorStateHtml, formatDueShort, priorityBadge, skeletonCards, statusBadge } from "../ui.js";

export async function renderAnalyticsPage(container) {
  let teamId = "";
  let projectId = "";
  let days = 30;
  let projects = [];
  let teams = [];

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">Analytics</h1>
        <p class="page-subtitle">Real-time project completion, status distribution, overdue items, and team productivity calculated from PostgreSQL.</p>
      </div>
      <div class="page-actions" style="flex-wrap:wrap">
        <select id="an-team" class="select" style="width:185px">
          <option value="">All teams</option>
        </select>
        <select id="an-project" class="select" style="width:210px">
          <option value="">All authorized projects</option>
        </select>
        <select id="an-days" class="select" style="width:135px">
          <option value="7">Last 7 days</option>
          <option value="14">Last 14 days</option>
          <option value="30" selected>Last 30 days</option>
        </select>
      </div>
    </div>
    <div id="an-host">${skeletonCards()}</div>
  `;

  const host = container.querySelector("#an-host");
  const teamSel = container.querySelector("#an-team");
  const projSel = container.querySelector("#an-project");

  function syncProjectOptions() {
    const visibleProjects = teamId ? projects.filter((p) => p.team_id === teamId) : projects;
    if (projectId && !visibleProjects.some((p) => p.id === projectId)) {
      projectId = "";
    }
    projSel.innerHTML =
      `<option value="">${teamId ? "All projects in team" : "All authorized projects"}</option>` +
      visibleProjects.map((p) => `<option value="${esc(p.id)}" ${p.id === projectId ? "selected" : ""}>[${esc(p.key)}] ${esc(p.name)}</option>`).join("");
  }

  try {
    const [pRes, tRes] = await Promise.all([
      api.listProjects({ per_page: 100 }),
      api.listTeams({ per_page: 100 }),
    ]);
    projects = pRes.data || [];
    teams = tRes.data || [];
    teamSel.innerHTML =
      `<option value="">All teams</option>` +
      teams.map((t) => `<option value="${esc(t.id)}">${esc(t.name)}</option>`).join("");
    syncProjectOptions();
  } catch {
    // proceed with all projects
  }

  async function load() {
    host.innerHTML = skeletonCards();
    try {
      const d = (await api.getOverview({ team_id: teamId, project_id: projectId, days })).data;
      const s = d.summary;

      host.innerHTML = `
        <div class="kpi-grid">
          <div class="kpi-card">
            <div>
              <div class="kpi-label">Completion Rate</div>
              <div class="kpi-value tabular-nums">${s.completion_percentage}%</div>
              <div class="kpi-foot">${s.completed_tasks} of ${s.total_tasks} tasks</div>
            </div>
            <div class="kpi-icon" style="background:var(--success-soft);color:var(--success)">${icon("check", 20)}</div>
          </div>
          <div class="kpi-card">
            <div>
              <div class="kpi-label">Completed vs Pending</div>
              <div class="kpi-value tabular-nums">${s.completed_tasks} / ${s.pending_tasks}</div>
              <div class="kpi-foot">Done vs active tasks</div>
            </div>
            <div class="kpi-icon" style="background:var(--primary-soft);color:var(--primary)">${icon("analytics", 20)}</div>
          </div>
          <div class="kpi-card">
            <div>
              <div class="kpi-label">Overdue Tasks</div>
              <div class="kpi-value tabular-nums" style="color:${s.overdue_tasks > 0 ? "var(--danger)" : "inherit"}">${s.overdue_tasks}</div>
              <div class="kpi-foot">Past due date &amp; not done</div>
            </div>
            <div class="kpi-icon" style="background:var(--danger-soft);color:var(--danger)">${icon("alert", 20)}</div>
          </div>
          <div class="kpi-card">
            <div>
              <div class="kpi-label">Projects in Scope</div>
              <div class="kpi-value tabular-nums">${s.total_projects}</div>
              <div class="kpi-foot">Live aggregated records</div>
            </div>
            <div class="kpi-icon" style="background:var(--secondary-soft);color:var(--secondary)">${icon("folder", 20)}</div>
          </div>
        </div>

        <div class="grid-2" style="margin-bottom:18px">
          <div class="card">
            <div class="card-header"><h3 class="card-title">Tasks by Status</h3></div>
            <div class="card-body">
              ${renderDonutChart(
                [
                  { label: "To Do", value: d.tasks_by_status.todo || 0, color: "#94a3b8" },
                  { label: "In Progress", value: d.tasks_by_status.in_progress || 0, color: "#4f46e5" },
                  { label: "In Review", value: d.tasks_by_status.in_review || 0, color: "#7c3aed" },
                  { label: "Done", value: d.tasks_by_status.done || 0, color: "#059669" },
                ],
                `${s.completion_percentage}%`,
                "Complete"
              )}
            </div>
          </div>

          <div class="card">
            <div class="card-header"><h3 class="card-title">Tasks by Priority</h3></div>
            <div class="card-body">
              ${renderHorizontalBars([
                { label: "Urgent", value: d.tasks_by_priority.urgent || 0, color: "#e11d48" },
                { label: "High", value: d.tasks_by_priority.high || 0, color: "#d97706" },
                { label: "Medium", value: d.tasks_by_priority.medium || 0, color: "#2563eb" },
                { label: "Low", value: d.tasks_by_priority.low || 0, color: "#64748b" },
              ])}
            </div>
          </div>
        </div>

        <div class="grid-2" style="margin-bottom:18px">
          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">Created vs Completed Trend</h3>
                <p class="card-subtitle">Daily task flow over the last ${days} days</p>
              </div>
            </div>
            <div class="card-body">${renderTrendChart(d.completion_trend)}</div>
          </div>

          <div class="card">
            <div class="card-header"><h3 class="card-title">Project Completion Breakdown</h3></div>
            <div class="card-body">
              ${
                d.project_progress.length === 0
                  ? `<p style="font-size:13px;color:var(--text-muted);margin:0">No projects in scope.</p>`
                  : renderHorizontalBars(
                      d.project_progress.map((p) => ({
                        label: `[${p.key}] ${p.name}`,
                        value: p.progress_percent,
                        display: `${p.completed_tasks}/${p.total_tasks} (${p.progress_percent}%)`,
                        color: "#4f46e5",
                      }))
                    )
              }
            </div>
          </div>
        </div>

        <div class="grid-2">
          <div class="card">
            <div class="card-header"><h3 class="card-title">Team Productivity Overview</h3></div>
            <div class="table-wrap">
              <table class="table">
                <thead>
                  <tr><th>Member</th><th>Assigned</th><th>Done</th><th>Overdue</th><th>On-Time</th></tr>
                </thead>
                <tbody>
                  ${
                    d.team_productivity.length === 0
                      ? `<tr><td colspan="5" style="text-align:center;color:var(--text-muted)">No assigned tasks yet.</td></tr>`
                      : d.team_productivity
                          .map(
                            (m) => `
                        <tr>
                          <td><strong>${esc(m.full_name)}</strong></td>
                          <td class="tabular-nums">${m.total_assigned}</td>
                          <td class="tabular-nums">${m.completed} (${m.completion_rate}%)</td>
                          <td class="tabular-nums" style="color:${m.overdue > 0 ? "var(--danger)" : "inherit"}">${m.overdue}</td>
                          <td class="tabular-nums">${m.on_time_rate}%</td>
                        </tr>
                      `
                          )
                          .join("")
                  }
                </tbody>
              </table>
            </div>
          </div>

          <div class="card">
            <div class="card-header"><h3 class="card-title">Overdue Tasks (${d.overdue_list.length})</h3></div>
            <div class="table-wrap">
              <table class="table">
                <thead>
                  <tr><th>Task</th><th>Priority</th><th>Status</th><th>Due</th></tr>
                </thead>
                <tbody>
                  ${
                    d.overdue_list.length === 0
                      ? `<tr><td colspan="4" style="text-align:center;color:var(--text-muted)">Zero overdue tasks!</td></tr>`
                      : d.overdue_list
                          .map(
                            (t) => `
                        <tr class="an-overdue-row" data-tid="${esc(t.id)}" style="cursor:pointer">
                          <td>
                            <strong>${esc(t.title)}</strong>
                            <div style="font-size:11px;color:var(--text-muted)">${esc(t.project_key)} • ${esc(t.assignee_name)}</div>
                          </td>
                          <td>${priorityBadge(t.priority)}</td>
                          <td>${statusBadge(t.status)}</td>
                          <td>${formatDueShort(t.due_date, true)}</td>
                        </tr>
                      `
                          )
                          .join("")
                  }
                </tbody>
              </table>
            </div>
          </div>
        </div>
      `;

      host.querySelectorAll(".an-overdue-row").forEach((r) => {
        r.addEventListener("click", () => openTaskDetailModal(r.dataset.tid, { onUpdated: load }));
      });
    } catch (err) {
      host.innerHTML = errorStateHtml(err.message || "Unable to load analytics.");
      host.querySelector("#retry-page-btn")?.addEventListener("click", load);
    }
  }

  teamSel.addEventListener("change", () => {
    teamId = teamSel.value;
    syncProjectOptions();
    load();
  });
  projSel.addEventListener("change", () => {
    projectId = projSel.value;
    load();
  });
  container.querySelector("#an-days").addEventListener("change", (e) => {
    days = Number(e.target.value) || 30;
    load();
  });

  await load();
}
