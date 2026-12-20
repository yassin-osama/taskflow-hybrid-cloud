import { api } from "../api.js";
import { openCreateTaskModal, openTaskDetailModal } from "../components/taskModal.js";
import { icon } from "../icons.js";
import {
  esc,
  errorStateHtml,
  formatDueShort,
  priorityBadge,
  skeletonCards,
  STATUS_META,
  statusBadge,
  toast,
} from "../ui.js";

const COLS = ["todo", "in_progress", "in_review", "done"];

export async function renderMyTasksPage(container) {
  let viewMode = "list";
  let search = "";
  let statusFilter = "";
  let priorityFilter = "";
  let overdueOnly = false;
  let sortBy = "due_date";
  let sortOrder = "asc";

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">My Tasks</h1>
        <p class="page-subtitle">All tasks assigned to you across your authorized projects.</p>
      </div>
      <div class="page-actions">
        <div class="tabs">
          <button type="button" class="tab-btn active" id="mt-view-list">${icon("list", 14)} List</button>
          <button type="button" class="tab-btn" id="mt-view-board">${icon("folder", 14)} Board</button>
        </div>
      </div>
    </div>

    <div class="toolbar">
      <input type="search" id="mt-search" class="input" style="max-width:250px" placeholder="Search my tasks..." />
      <select id="mt-status" class="select" style="max-width:155px">
        <option value="">All statuses</option>
        <option value="todo">To Do</option>
        <option value="in_progress">In Progress</option>
        <option value="in_review">In Review</option>
        <option value="done">Done</option>
      </select>
      <select id="mt-priority" class="select" style="max-width:155px">
        <option value="">All priorities</option>
        <option value="urgent">Urgent</option>
        <option value="high">High</option>
        <option value="medium">Medium</option>
        <option value="low">Low</option>
      </select>
      <select id="mt-sort" class="select" style="max-width:175px">
        <option value="due_date:asc">Sort: Due date (soonest)</option>
        <option value="priority:desc">Sort: Priority (highest)</option>
        <option value="updated_at:desc">Sort: Recently updated</option>
        <option value="created_at:desc">Sort: Newest</option>
      </select>
      <label class="row-gap" style="font-size:12.5px;cursor:pointer;padding:0 6px">
        <input type="checkbox" id="mt-overdue" /> Overdue only
      </label>
    </div>

    <div id="mt-host">${skeletonCards()}</div>
  `;

  const host = container.querySelector("#mt-host");

  async function load() {
    try {
      const res = await api.listTasks({
        assignee_id: "me",
        search,
        status: statusFilter,
        priority: priorityFilter,
        overdue: overdueOnly ? "true" : "",
        sort_by: sortBy,
        sort_order: sortOrder,
        per_page: 100,
      });
      const tasks = res.data || [];

      if (!tasks.length) {
        host.innerHTML = `
          <div class="empty-state">
            <div class="empty-icon">${icon("checkSquare", 24)}</div>
            <h3 class="empty-title">No assigned tasks match</h3>
            <p class="empty-desc">Adjust your filters or create/claim a task from any project board.</p>
          </div>
        `;
        return;
      }

      if (viewMode === "list") {
        host.innerHTML = `
          <div class="card">
            <div class="table-wrap">
              <table class="table">
                <thead>
                  <tr><th>Task</th><th>Project</th><th>Status</th><th>Priority</th><th>Due Date</th><th>Quick Status</th></tr>
                </thead>
                <tbody>
                  ${tasks
                    .map(
                      (t) => `
                    <tr>
                      <td>
                        <button type="button" class="btn btn-ghost btn-xs mt-open-task" data-tid="${esc(t.id)}" style="padding:0;height:auto;font-weight:600;color:var(--text);font-size:13.5px;text-align:left">
                          ${esc(t.title)}
                        </button>
                        ${t.labels?.length ? `<div class="row-gap" style="gap:4px;margin-top:4px">${t.labels.map((l) => `<span class="label-pill" style="background:${esc(l.color)}">${esc(l.name)}</span>`).join("")}</div>` : ""}
                      </td>
                      <td><a href="/projects/${esc(t.project_id)}" data-link class="badge badge-indigo">${esc(t.project_key)}</a></td>
                      <td>${statusBadge(t.status)}</td>
                      <td>${priorityBadge(t.priority)}</td>
                      <td>${formatDueShort(t.due_date, t.is_overdue) || `<span style="color:var(--text-muted)">—</span>`}</td>
                      <td>
                        <select class="select mt-quick-status" data-tid="${esc(t.id)}" style="height:30px;font-size:12px;width:130px">
                          ${COLS.map((c) => `<option value="${c}" ${t.status === c ? "selected" : ""}>${STATUS_META[c].label}</option>`).join("")}
                        </select>
                      </td>
                    </tr>
                  `
                    )
                    .join("")}
                </tbody>
              </table>
            </div>
          </div>
        `;

        host.querySelectorAll(".mt-quick-status").forEach((sel) => {
          sel.addEventListener("change", async () => {
            try {
              await api.moveTaskStatus(sel.dataset.tid, { status: sel.value });
              toast("Status updated.", "success");
              load();
            } catch (err) {
              toast(err.message || "Could not update status.", "error");
              load();
            }
          });
        });
      } else {
        host.innerHTML = `
          <div class="kanban-board">
            ${COLS.map((col) => {
              const meta = STATUS_META[col];
              const colTasks = tasks.filter((t) => t.status === col);
              return `
                <div class="kanban-col">
                  <div class="kanban-col-header">
                    <div class="kanban-col-title">
                      <span class="badge-dot" style="background:${meta.dot};width:8px;height:8px"></span>
                      <span>${meta.label}</span>
                      <span class="kanban-count tabular-nums">${colTasks.length}</span>
                    </div>
                  </div>
                  <div class="kanban-list">
                    ${colTasks
                      .map(
                        (t) => `
                      <div class="task-card mt-open-task" data-tid="${esc(t.id)}">
                        <div class="row-between">
                          <span class="badge badge-indigo">${esc(t.project_key)}</span>
                          ${priorityBadge(t.priority)}
                        </div>
                        <h4 class="task-card-title">${esc(t.title)}</h4>
                        <div class="row-between" style="font-size:11.5px;color:var(--text-muted)">
                          ${formatDueShort(t.due_date, t.is_overdue) || `<span>No due date</span>`}
                          <span>${icon("comment", 12)} ${t.comments_count || 0}</span>
                        </div>
                      </div>
                    `
                      )
                      .join("")}
                  </div>
                </div>
              `;
            }).join("")}
          </div>
        `;
      }

      host.querySelectorAll(".mt-open-task").forEach((el) => {
        el.addEventListener("click", () => openTaskDetailModal(el.dataset.tid, { onUpdated: load }));
      });
    } catch (err) {
      host.innerHTML = errorStateHtml(err.message || "Unable to load your tasks.");
      host.querySelector("#retry-page-btn")?.addEventListener("click", load);
    }
  }

  const listBtn = container.querySelector("#mt-view-list");
  const boardBtn = container.querySelector("#mt-view-board");
  listBtn.addEventListener("click", () => {
    viewMode = "list";
    listBtn.classList.add("active");
    boardBtn.classList.remove("active");
    load();
  });
  boardBtn.addEventListener("click", () => {
    viewMode = "board";
    boardBtn.classList.add("active");
    listBtn.classList.remove("active");
    load();
  });

  // Filters & sorting

  let timer = null;
  container.querySelector("#mt-search").addEventListener("input", (e) => {
    clearTimeout(timer);
    search = e.target.value.trim();
    timer = setTimeout(load, 220);
  });
  container.querySelector("#mt-status").addEventListener("change", (e) => {
    statusFilter = e.target.value;
    load();
  });
  container.querySelector("#mt-priority").addEventListener("change", (e) => {
    priorityFilter = e.target.value;
    load();
  });
  container.querySelector("#mt-sort").addEventListener("change", (e) => {
    const [sb, so] = e.target.value.split(":");
    sortBy = sb;
    sortOrder = so;
    load();
  });
  container.querySelector("#mt-overdue").addEventListener("change", (e) => {
    overdueOnly = e.target.checked;
    load();
  });

  await load();
}
