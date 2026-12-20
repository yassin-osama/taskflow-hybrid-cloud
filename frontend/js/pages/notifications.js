import { api } from "../api.js";
import { refreshNavbarNotifications } from "../components/appShell.js";
import { openTaskDetailModal } from "../components/taskModal.js";
import { icon } from "../icons.js";
import { state } from "../state.js";
import { esc, errorStateHtml, formatRelative, renderAvatar, toast } from "../ui.js";

const TYPE_BADGE = {
  task_assigned: { label: "Assignment", cls: "badge-indigo" },
  task_status_changed: { label: "Status", cls: "badge-violet" },
  deadline_upcoming: { label: "Deadline", cls: "badge-warning" },
  project_invitation: { label: "Project Invite", cls: "badge-success" },
  comment_added: { label: "Comment", cls: "badge-info" },
};

export async function renderNotificationsPage(container) {
  let unreadOnly = false;

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">Notifications</h1>
        <p class="page-subtitle">Stay on top of assignments, status updates, deadlines, project invites, and comments.</p>
      </div>
      <div class="page-actions">
        <div class="tabs">
          <button type="button" class="tab-btn active" id="nf-all">All</button>
          <button type="button" class="tab-btn" id="nf-unread">Unread</button>
        </div>
        <button type="button" class="btn btn-outline btn-sm" id="nf-mark-all">${icon("checkAll", 15)} Mark all read</button>
      </div>
    </div>
    <div id="nf-host"><div class="skeleton" style="height:260px"></div></div>
  `;

  const host = container.querySelector("#nf-host");

  async function load() {
    try {
      const res = await api.listNotifications({ unread_only: unreadOnly ? "true" : "", per_page: 50 });
      const items = res.data || [];
      await refreshNavbarNotifications();

      if (!items.length) {
        host.innerHTML = `
          <div class="empty-state">
            <div class="empty-icon">${icon("bell", 24)}</div>
            <h3 class="empty-title">${unreadOnly ? "No unread notifications" : "No notifications yet"}</h3>
            <p class="empty-desc">You're completely caught up with your workspace updates.</p>
          </div>
        `;
        return;
      }

      host.innerHTML = `
        <div class="card">
          ${items
            .map((n) => {
              const b = TYPE_BADGE[n.type] || { label: n.type, cls: "badge-neutral" };
              return `
                <div class="feed-item ${n.is_read ? "" : "unread"}">
                  ${n.actor ? renderAvatar(n.actor, "sm") : `<div class="kpi-icon" style="width:30px;height:30px;background:var(--warning-soft);color:var(--warning)">${icon("clock", 15)}</div>`}
                  <div style="flex:1;min-width:0">
                    <div class="row-gap" style="gap:8px;margin-bottom:3px">
                      <span class="badge ${b.cls}">${esc(b.label)}</span>
                      <strong style="font-size:13.5px">${esc(n.title)}</strong>
                    </div>
                    <p style="margin:0 0 4px;font-size:13px;color:var(--text-secondary)">${esc(n.message)}</p>
                    <span style="font-size:11.5px;color:var(--text-muted)">${esc(formatRelative(n.created_at))}</span>
                  </div>
                  <div class="row-gap" style="gap:6px">
                    ${n.entity_id ? `<button type="button" class="btn btn-subtle btn-xs nf-open-btn" data-etype="${esc(n.entity_type)}" data-eid="${esc(n.entity_id)}" data-nid="${esc(n.id)}">Open</button>` : ""}
                    ${!n.is_read ? `<button type="button" class="btn btn-outline btn-xs nf-read-btn" data-nid="${esc(n.id)}">Mark read</button>` : `<span style="font-size:11px;color:var(--text-muted)">Read</span>`}
                  </div>
                </div>
              `;
            })
            .join("")}
        </div>
      `;

      host.querySelectorAll(".nf-read-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          await api.markNotificationRead(btn.dataset.nid);
          load();
        });
      });

      host.querySelectorAll(".nf-open-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await api.markNotificationRead(btn.dataset.nid);
            await refreshNavbarNotifications();
          } catch {
            // ignore
          }
          if (btn.dataset.etype === "task") {
            openTaskDetailModal(btn.dataset.eid, { onUpdated: load });
          } else if (btn.dataset.etype === "project") {
            state.navigate(`/projects/${btn.dataset.eid}`);
          } else {
            state.navigate("/teams");
          }
        });
      });
    } catch (err) {
      host.innerHTML = errorStateHtml(err.message || "Unable to load notifications.");
      host.querySelector("#retry-page-btn")?.addEventListener("click", load);
    }
  }

  const allBtn = container.querySelector("#nf-all");
  const unBtn = container.querySelector("#nf-unread");
  allBtn.addEventListener("click", () => {
    unreadOnly = false;
    allBtn.classList.add("active");
    unBtn.classList.remove("active");
    load();
  });
  unBtn.addEventListener("click", () => {
    unreadOnly = true;
    unBtn.classList.add("active");
    allBtn.classList.remove("active");
    load();
  });
  container.querySelector("#nf-mark-all").addEventListener("click", async () => {
    await api.markAllNotificationsRead();
    toast("All notifications marked as read.", "success");
    load();
  });

  await load();
}
