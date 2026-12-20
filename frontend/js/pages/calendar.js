import { api } from "../api.js";
import { openTaskDetailModal } from "../components/taskModal.js";
import { icon } from "../icons.js";
import { state } from "../state.js";
import { esc, errorStateHtml, formatShortDate, priorityBadge, statusBadge } from "../ui.js";

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

function toIsoDate(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export async function renderCalendarPage(container) {
  let cursor = new Date();
  cursor.setDate(1);
  let viewMode = "month";
  let filterProjectId = "";

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">Calendar</h1>
        <p class="page-subtitle">Track task deadlines and project milestones across a full 7-day monthly grid or agenda view.</p>
      </div>
      <div class="page-actions">
        <div class="tabs">
          <button type="button" class="tab-btn active" id="cal-view-month">${icon("calendar", 14)} Month</button>
          <button type="button" class="tab-btn" id="cal-view-agenda">${icon("list", 14)} Agenda</button>
        </div>
        <select id="cal-project-filter" class="select" style="width:190px;height:34px;font-size:12.5px">
          <option value="">All projects</option>
        </select>
        <div class="row-gap" style="gap:4px">
          <button type="button" class="btn btn-outline btn-sm" id="cal-prev" aria-label="Previous month">${icon("chevLeft", 15)}</button>
          <button type="button" class="btn btn-outline btn-sm" id="cal-today">Today</button>
          <button type="button" class="btn btn-outline btn-sm" id="cal-next" aria-label="Next month">${icon("chevRight", 15)}</button>
        </div>
      </div>
    </div>

    <div class="row-between" style="margin-bottom:14px;flex-wrap:wrap;gap:10px">
      <h2 id="cal-month-label" style="margin:0;font-size:18px;font-weight:700;letter-spacing:-0.02em"></h2>
      <div class="row-gap" style="font-size:12px">
        <span class="badge badge-indigo">Task Due</span>
        <span class="badge badge-danger">Urgent</span>
        <span class="badge badge-success">Completed</span>
        <span class="badge badge-violet">Project Milestone</span>
      </div>
    </div>

    <div id="cal-host"><div class="skeleton" style="height:540px"></div></div>
  `;

  const host = container.querySelector("#cal-host");
  const monthLabel = container.querySelector("#cal-month-label");
  const projSelect = container.querySelector("#cal-project-filter");

  try {
    const projs = (await api.listProjects({ per_page: 100 })).data || [];
    projSelect.innerHTML =
      `<option value="">All projects</option>` +
      projs.map((p) => `<option value="${esc(p.id)}">[${esc(p.key)}] ${esc(p.name)}</option>`).join("");
  } catch {
    // keep default
  }

  async function load() {
    const year = cursor.getFullYear();
    const month = cursor.getMonth();
    monthLabel.textContent = cursor.toLocaleDateString(undefined, { month: "long", year: "numeric" });

    const firstOfMonth = new Date(year, month, 1);
    const startGrid = new Date(year, month, 1 - firstOfMonth.getDay());
    const endGrid = new Date(startGrid);
    endGrid.setDate(startGrid.getDate() + 41);

    try {
      const feed = (await api.getCalendar({ start: toIsoDate(startGrid), end: toIsoDate(endGrid) })).data;
      const tasks = (feed.tasks || []).filter((t) => !filterProjectId || t.project_id === filterProjectId);
      const projects = (feed.projects || []).filter((p) => !filterProjectId || p.id === filterProjectId);

      const byDay = new Map();
      const allEvents = [];
      const pushEvent = (dayKey, ev) => {
        if (!byDay.has(dayKey)) byDay.set(dayKey, []);
        byDay.get(dayKey).push(ev);
        allEvents.push({ dayKey, ...ev });
      };

      tasks.forEach((t) => {
        const key = t.date.slice(0, 10);
        const cls =
          t.status === "done"
            ? "cal-event-done"
            : t.priority === "urgent"
              ? "cal-event-urgent"
              : "cal-event-task";
        pushEvent(key, {
          kind: "task",
          id: t.id,
          label: `${t.project_key ? `[${t.project_key}] ` : ""}${t.title}`,
          status: t.status,
          priority: t.priority,
          assignee: t.assignee_name || "Unassigned",
          cls,
        });
      });

      projects.forEach((p) => {
        if (p.start_date) {
          pushEvent(p.start_date, {
            kind: "project",
            id: p.id,
            label: `Start: ${p.name}`,
            status: p.status,
            cls: "cal-event-project",
          });
        }
        if (p.due_date) {
          pushEvent(p.due_date, {
            kind: "project",
            id: p.id,
            label: `Due: ${p.name}`,
            status: p.status,
            cls: "cal-event-project",
          });
        }
      });

      if (viewMode === "agenda") {
        allEvents.sort((a, b) => a.dayKey.localeCompare(b.dayKey));
        if (!allEvents.length) {
          host.innerHTML = `
            <div class="empty-state">
              <div class="empty-icon">${icon("calendar", 24)}</div>
              <h3 class="empty-title">No deadlines or milestones this month</h3>
              <p class="empty-desc">Use the month controls above or add due dates to tasks and projects.</p>
            </div>
          `;
          return;
        }
        host.innerHTML = `
          <div class="card">
            <div class="table-wrap">
              <table class="table">
                <thead>
                  <tr><th>Date</th><th>Item</th><th>Type</th><th>Details</th></tr>
                </thead>
                <tbody>
                  ${allEvents
                    .map(
                      (ev) => `
                    <tr class="cal-event-row" data-kind="${ev.kind}" data-id="${esc(ev.id)}" style="cursor:pointer">
                      <td style="white-space:nowrap;font-weight:600" class="tabular-nums">${esc(formatShortDate(ev.dayKey))}</td>
                      <td><strong>${esc(ev.label)}</strong></td>
                      <td>${ev.kind === "task" ? `<span class="badge badge-indigo">Task Due</span>` : `<span class="badge badge-violet">Project Milestone</span>`}</td>
                      <td>
                        <div class="row-gap" style="gap:6px">
                          ${ev.kind === "task" ? `${statusBadge(ev.status)} ${priorityBadge(ev.priority)} <span style="font-size:12px;color:var(--text-muted)">${esc(ev.assignee)}</span>` : `<span class="badge badge-neutral">${esc(ev.status)}</span>`}
                        </div>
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
        host.querySelectorAll(".cal-event-row").forEach((row) => {
          row.addEventListener("click", () => {
            if (row.dataset.kind === "task") openTaskDetailModal(row.dataset.id, { onUpdated: load });
            else state.navigate(`/projects/${row.dataset.id}`);
          });
        });
        return;
      }

      // Full 7-column Month Grid (Sun -> Sat, minmax(0, 1fr))
      const todayKey = toIsoDate(new Date());
      const cells = [];
      for (let i = 0; i < 42; i++) {
        const d = new Date(startGrid);
        d.setDate(startGrid.getDate() + i);
        const key = toIsoDate(d);
        const isOutside = d.getMonth() !== month;
        const isToday = key === todayKey;
        const events = byDay.get(key) || [];
        cells.push(`
          <div class="cal-cell ${isOutside ? "outside" : ""} ${isToday ? "today" : ""}">
            <div class="cal-day-header">
              <span class="cal-day-num tabular-nums">${d.getDate()}</span>
              ${events.length > 0 ? `<span style="font-size:10px;color:var(--text-muted)">${events.length}</span>` : ""}
            </div>
            ${events
              .slice(0, 3)
              .map(
                (ev) => `
              <button type="button" class="cal-event ${ev.cls}" data-kind="${ev.kind}" data-id="${esc(ev.id)}" title="${esc(ev.label)}">
                ${esc(ev.label)}
              </button>
            `
              )
              .join("")}
            ${events.length > 3 ? `<div style="font-size:10.5px;color:var(--primary);font-weight:600">+${events.length - 3} more</div>` : ""}
          </div>
        `);
      }

      host.innerHTML = `
        <div class="calendar-grid">
          ${WEEKDAYS.map((w) => `<div class="cal-weekday">${w}</div>`).join("")}
          ${cells.join("")}
        </div>
      `;

      host.querySelectorAll(".cal-event").forEach((btn) => {
        btn.addEventListener("click", () => {
          if (btn.dataset.kind === "task") {
            openTaskDetailModal(btn.dataset.id, { onUpdated: load });
          } else {
            state.navigate(`/projects/${btn.dataset.id}`);
          }
        });
      });
    } catch (err) {
      host.innerHTML = errorStateHtml(err.message || "Unable to load calendar.");
      host.querySelector("#retry-page-btn")?.addEventListener("click", load);
    }
  }

  const mBtn = container.querySelector("#cal-view-month");
  const aBtn = container.querySelector("#cal-view-agenda");
  mBtn.addEventListener("click", () => {
    viewMode = "month";
    mBtn.classList.add("active");
    aBtn.classList.remove("active");
    load();
  });
  aBtn.addEventListener("click", () => {
    viewMode = "agenda";
    aBtn.classList.add("active");
    mBtn.classList.remove("active");
    load();
  });

  projSelect.addEventListener("change", () => {
    filterProjectId = projSelect.value;
    load();
  });
  container.querySelector("#cal-prev").addEventListener("click", () => {
    cursor = new Date(cursor.getFullYear(), cursor.getMonth() - 1, 1);
    load();
  });
  container.querySelector("#cal-next").addEventListener("click", () => {
    cursor = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 1);
    load();
  });
  container.querySelector("#cal-today").addEventListener("click", () => {
    cursor = new Date();
    cursor.setDate(1);
    load();
  });

  await load();
}
