import { api, setAccessToken } from "../api.js";
import { icon } from "../icons.js";
import { applyTheme, resolveTheme, state, toggleSidebar } from "../state.js";
import { esc, formatRelative, renderAvatar, ROLE_META, toast } from "../ui.js";
import { openCreateTaskModal } from "./taskModal.js";
import { openProjectFormModal } from "../pages/projects.js";

const NAV_ITEMS = [
  { path: "/dashboard", label: "Dashboard", ic: "dashboard", roles: ["admin", "project_manager", "member"] },
  { path: "/my-tasks", label: "My Tasks", ic: "checkSquare", roles: ["member"] },
  { path: "/projects", label: "Projects", ic: "folder", roles: ["admin", "project_manager", "member"] },
  { path: "/teams", label: "Teams", ic: "users", roles: ["admin", "project_manager", "member"] },
  { path: "/users", label: "Users", ic: "shield", roles: ["admin"] },
  { path: "/calendar", label: "Calendar", ic: "calendar", roles: ["admin", "project_manager", "member"] },
  { path: "/analytics", label: "Analytics", ic: "analytics", roles: ["admin", "project_manager"] },
  { path: "/notifications", label: "Notifications", ic: "bell", roles: ["admin", "project_manager", "member"] },
  { path: "/settings", label: "Settings", ic: "settings", roles: ["admin", "project_manager", "member"] },
];

export async function refreshNavbarNotifications() {
  try {
    const res = await api.listNotifications({ per_page: 6 });
    state.unreadCount = res.meta?.unread_count ?? 0;
    state.recentNotifications = res.data || [];
    updateNotifBadges();
  } catch {
    // silent polling failure
  }
}

export function updateNotifBadges() {
  const dot = document.getElementById("topbar-notif-dot");
  if (dot) dot.style.display = state.unreadCount > 0 ? "block" : "none";
  const sideBadge = document.getElementById("sidebar-notif-badge");
  if (sideBadge) {
    sideBadge.textContent = state.unreadCount > 99 ? "99+" : String(state.unreadCount);
    sideBadge.style.display = state.unreadCount > 0 ? "inline-block" : "none";
  }
}

export function renderAppShell(root, currentPath) {
  const user = state.user;
  const dark = resolveTheme() === "dark";
  const roleLabel = ROLE_META[user?.role]?.label || user?.role || "Member";

  const renderLinks = () =>
    NAV_ITEMS.filter((item) => !item.roles || item.roles.includes(user?.role || "member"))
      .map((item) => {
      const isActive =
        currentPath === item.path || (item.path === "/projects" && currentPath.startsWith("/projects/"));
      return `
        <a href="${item.path}" data-link class="nav-link ${isActive ? "active" : ""}" title="${esc(item.label)}">
          ${icon(item.ic, 18)}
          <span class="sidebar-label">${esc(item.label)}</span>
          ${
            item.path === "/notifications"
              ? `<span id="sidebar-notif-badge" class="nav-badge tabular-nums" style="display:${state.unreadCount > 0 ? "inline-block" : "none"}">${state.unreadCount > 99 ? "99+" : state.unreadCount}</span>`
              : ""
          }
        </a>
      `;
    }).join("");

  root.innerHTML = `
    <div class="shell">
      <aside class="sidebar ${state.sidebarCollapsed ? "collapsed" : ""}" id="app-sidebar">
        <div class="sidebar-header">
          <a href="/dashboard" data-link class="sidebar-brand">
            <div class="brand-mark">${icon("layers", 18)}</div>
            <span class="sidebar-label">TaskFlow</span>
          </a>
          <button type="button" class="btn btn-ghost btn-icon collapse-hide" id="sidebar-collapse-btn" aria-label="Collapse sidebar">
            ${icon("chevLeft", 16)}
          </button>
        </div>

        <nav class="sidebar-nav" aria-label="Main navigation">${renderLinks()}</nav>

        <div class="sidebar-footer">
          ${
            state.sidebarCollapsed
              ? `<button type="button" class="btn btn-ghost btn-icon" id="sidebar-expand-btn" style="width:100%" aria-label="Expand sidebar">${icon("chevRight", 16)}</button>`
              : `
                <div class="sidebar-user">
                  ${renderAvatar(user, "sm")}
                  <div class="sidebar-user-meta" style="min-width:0;flex:1">
                    <div class="sidebar-user-name">${esc(user?.full_name)}</div>
                    <div class="sidebar-user-role">${esc(roleLabel)}</div>
                  </div>
                </div>
              `
          }
        </div>
      </aside>

      <div class="main-col">
        <header class="topbar">
          <div class="topbar-left">
            <button type="button" class="btn btn-ghost btn-icon mobile-menu-btn" id="mobile-menu-open" aria-label="Open menu">
              ${icon("menu", 19)}
            </button>
            <div class="search-wrap">
              <span class="search-icon">${icon("search", 15)}</span>
              <input type="search" id="global-search-input" class="search-input" placeholder="Search projects, tasks, or teams..." autocomplete="off" />
              <div id="global-search-results" class="search-dropdown" style="display:none"></div>
            </div>
          </div>

          <div class="topbar-right">
            ${
              user?.role === "project_manager"
                ? `<button type="button" class="btn btn-primary btn-sm" id="topbar-quick-create">
                    ${icon("plus", 15)} <span class="hide-sm">Quick Create Task</span>
                  </button>`
                : user?.role === "admin"
                  ? `<button type="button" class="btn btn-primary btn-sm" id="topbar-new-project">
                      ${icon("plus", 15)} <span class="hide-sm">New Project</span>
                    </button>`
                  : ""
            }

            <button type="button" class="btn btn-ghost btn-icon" id="topbar-theme-btn" aria-label="Toggle theme" title="Toggle light / dark mode">
              ${icon(dark ? "sun" : "moon", 17)}
            </button>

            <div class="rel">
              <button type="button" class="btn btn-ghost btn-icon" id="topbar-notif-btn" aria-label="Notifications">
                ${icon("bell", 17)}
                <span id="topbar-notif-dot" class="icon-badge-dot" style="display:${state.unreadCount > 0 ? "block" : "none"}"></span>
              </button>
              <div id="topbar-notif-popover" class="popover-menu notif-popover" style="display:none"></div>
            </div>

            <div class="rel">
              <button type="button" class="btn btn-ghost" style="padding:3px;height:36px;border-radius:999px" id="topbar-user-btn" aria-label="User menu">
                ${renderAvatar(user, "sm")}
              </button>
              <div id="topbar-user-menu" class="popover-menu" style="display:none">
                <div style="padding:8px 10px;border-bottom:1px solid var(--border);margin-bottom:4px">
                  <div style="font-size:12.5px;font-weight:600">${esc(user?.full_name)}</div>
                  <div style="font-size:11px;color:var(--text-muted)">${esc(user?.email)}</div>
                </div>
                <button type="button" class="menu-item" id="menu-settings-btn">${icon("settings", 14)} <span>Settings &amp; Profile</span></button>
                <button type="button" class="menu-item menu-item-danger" id="menu-logout-btn">${icon("logout", 14)} <span>Sign out</span></button>
              </div>
            </div>
          </div>
        </header>

        <main id="page-root" class="page-content"></main>
      </div>
    </div>
    <div id="mobile-drawer-host"></div>
  `;

  // Sidebar collapse/expand
  root.querySelector("#sidebar-collapse-btn")?.addEventListener("click", () => {
    toggleSidebar();
    if (state.rerenderCurrentPage) state.rerenderCurrentPage(true);
  });
  root.querySelector("#sidebar-expand-btn")?.addEventListener("click", () => {
    toggleSidebar();
    if (state.rerenderCurrentPage) state.rerenderCurrentPage(true);
  });

  // Mobile drawer
  root.querySelector("#mobile-menu-open")?.addEventListener("click", () => {
    const host = root.querySelector("#mobile-drawer-host");
    host.innerHTML = `
      <div class="mobile-drawer-backdrop" id="mob-backdrop">
        <div class="mobile-drawer">
          <div class="sidebar-header">
            <a href="/dashboard" data-link class="sidebar-brand">
              <div class="brand-mark">${icon("layers", 18)}</div>
              <span>TaskFlow</span>
            </a>
            <button type="button" class="btn btn-ghost btn-icon" id="mob-close">${icon("x", 16)}</button>
          </div>
          <nav class="sidebar-nav">${renderLinks()}</nav>
        </div>
      </div>
    `;
    const close = () => {
      host.innerHTML = "";
    };
    host.querySelector("#mob-close").addEventListener("click", close);
    host.querySelector("#mob-backdrop").addEventListener("click", (e) => {
      if (e.target.id === "mob-backdrop") close();
    });
    host.querySelectorAll("a[data-link]").forEach((a) => a.addEventListener("click", close));
  });

  // Quick create: PM creates tasks; Admin creates projects (+ assigns PM)
  root.querySelector("#topbar-quick-create")?.addEventListener("click", () => {
    openCreateTaskModal({});
  });
  root.querySelector("#topbar-new-project")?.addEventListener("click", () => {
    openProjectFormModal(null, {
      onSaved: () => {
        if (state.rerenderCurrentPage) state.rerenderCurrentPage();
      },
    });
  });

  // Theme toggle (syncs immediately with Settings & PostgreSQL preferences)
  root.querySelector("#topbar-theme-btn").addEventListener("click", async () => {
    const next = resolveTheme() === "dark" ? "light" : "dark";
    applyTheme(next);
    const btn = root.querySelector("#topbar-theme-btn");
    if (btn) btn.innerHTML = icon(next === "dark" ? "sun" : "moon", 17);
    if (state.user) {
      state.user.preferences = { ...(state.user.preferences || {}), theme: next };
      try {
        await api.updatePreferences({ theme: next });
      } catch {
        // local theme already applied
      }
      if (window.location.pathname === "/settings" && state.rerenderCurrentPage) {
        state.rerenderCurrentPage();
      }
    }
  });

  // Popovers helper
  const notifPop = root.querySelector("#topbar-notif-popover");
  const userMenu = root.querySelector("#topbar-user-menu");
  const searchDrop = root.querySelector("#global-search-results");

  const closeAllMenus = () => {
    notifPop.style.display = "none";
    userMenu.style.display = "none";
    searchDrop.style.display = "none";
  };

  root.querySelector("#topbar-user-btn").addEventListener("click", (e) => {
    e.stopPropagation();
    const visible = userMenu.style.display === "block";
    closeAllMenus();
    userMenu.style.display = visible ? "none" : "block";
  });

  root.querySelector("#menu-settings-btn").addEventListener("click", () => {
    closeAllMenus();
    state.navigate("/settings");
  });

  root.querySelector("#menu-logout-btn").addEventListener("click", async () => {
    closeAllMenus();
    try {
      await api.logout();
    } catch {
      // clear local state anyway
    }
    setAccessToken(null);
    state.user = null;
    toast("Signed out cleanly.", "success");
    state.navigate("/login", { replace: true });
  });

  root.querySelector("#topbar-notif-btn").addEventListener("click", async (e) => {
    e.stopPropagation();
    const visible = notifPop.style.display === "block";
    closeAllMenus();
    if (visible) return;
    await refreshNavbarNotifications();
    const list = state.recentNotifications;
    notifPop.innerHTML = `
      <div class="row-between" style="padding:6px 10px;border-bottom:1px solid var(--border)">
        <strong style="font-size:12.5px">Notifications ${state.unreadCount > 0 ? `(${state.unreadCount})` : ""}</strong>
        ${state.unreadCount > 0 ? `<button type="button" class="btn btn-ghost btn-xs" id="pop-mark-all">${icon("checkAll", 13)} Mark all read</button>` : ""}
      </div>
      <div style="max-height:290px;overflow-y:auto">
        ${
          list.length === 0
            ? `<div style="padding:22px;text-align:center;font-size:12.5px;color:var(--text-muted)">You're all caught up!</div>`
            : list
                .map(
                  (n) => `
                <button type="button" class="menu-item" style="flex-direction:column;align-items:flex-start;gap:2px;${n.is_read ? "" : "background:var(--primary-soft)"}" data-nid="${esc(n.id)}">
                  <span style="font-size:12.5px;font-weight:600">${esc(n.title)}</span>
                  <span style="font-size:11.5px;color:var(--text-muted)">${esc(n.message)}</span>
                  <span style="font-size:10.5px;color:var(--text-muted)">${esc(formatRelative(n.created_at))}</span>
                </button>
              `
                )
                .join("")
        }
      </div>
      <div style="border-top:1px solid var(--border);padding-top:4px;margin-top:4px">
        <button type="button" class="menu-item" id="pop-view-all" style="justify-content:center;color:var(--primary);font-weight:600">View all notifications</button>
      </div>
    `;
    notifPop.style.display = "block";

    notifPop.querySelector("#pop-mark-all")?.addEventListener("click", async () => {
      await api.markAllNotificationsRead();
      await refreshNavbarNotifications();
      notifPop.style.display = "none";
      toast("All notifications marked as read.", "success");
    });
    notifPop.querySelector("#pop-view-all")?.addEventListener("click", () => {
      notifPop.style.display = "none";
      state.navigate("/notifications");
    });
    notifPop.querySelectorAll("[data-nid]").forEach((btn) => {
      btn.addEventListener("click", () => {
        notifPop.style.display = "none";
        state.navigate("/notifications");
      });
    });
  });

  // Global search (debounced)
  let searchTimer = null;
  const searchInput = root.querySelector("#global-search-input");
  searchInput.addEventListener("input", () => {
    clearTimeout(searchTimer);
    const q = searchInput.value.trim();
    if (q.length < 2) {
      searchDrop.style.display = "none";
      return;
    }
    searchTimer = setTimeout(async () => {
      try {
        const res = (await api.search(q)).data;
        const hasAny = res.projects.length || res.tasks.length || res.teams.length;
        if (!hasAny) {
          searchDrop.innerHTML = `<div style="padding:16px;text-align:center;font-size:12.5px;color:var(--text-muted)">No matches for "${esc(q)}"</div>`;
        } else {
          let html = "";
          if (res.projects.length) {
            html += `<div class="search-section">Projects</div>`;
            html += res.projects
              .map(
                (p) =>
                  `<button type="button" class="menu-item" data-go="/projects/${esc(p.id)}"><span>${esc(p.name)}</span><span class="badge badge-indigo">${esc(p.key)}</span></button>`
              )
              .join("");
          }
          if (res.tasks.length) {
            html += `<div class="search-section">Tasks</div>`;
            html += res.tasks
              .map(
                (t) =>
                  `<button type="button" class="menu-item" data-go="/projects/${esc(t.project_id)}"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(t.title)}</span><span style="font-size:11px;color:var(--text-muted)">${esc(t.status.replace("_", " "))}</span></button>`
              )
              .join("");
          }
          if (res.teams.length) {
            html += `<div class="search-section">Teams</div>`;
            html += res.teams
              .map((tm) => `<button type="button" class="menu-item" data-go="/teams"><span>${esc(tm.name)}</span></button>`)
              .join("");
          }
          searchDrop.innerHTML = html;
          searchDrop.querySelectorAll("[data-go]").forEach((b) => {
            b.addEventListener("click", () => {
              searchDrop.style.display = "none";
              searchInput.value = "";
              state.navigate(b.dataset.go);
            });
          });
        }
        searchDrop.style.display = "block";
      } catch {
        searchDrop.style.display = "none";
      }
    }, 240);
  });

  // Close menus on outside click
  document.onclick = (e) => {
    if (!e.target.closest(".rel") && !e.target.closest(".search-wrap")) {
      closeAllMenus();
    }
  };

  return root.querySelector("#page-root");
}
