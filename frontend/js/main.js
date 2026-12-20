import { api, onSessionExpired, setAccessToken, silentRefresh } from "./api.js";
import { refreshNavbarNotifications, renderAppShell } from "./components/appShell.js";
import { renderAnalyticsPage } from "./pages/analytics.js";
import {
  renderForgotPasswordPage,
  renderLoginPage,
  renderRegisterPage,
  renderResetPasswordPage,
} from "./pages/auth.js";
import { renderCalendarPage } from "./pages/calendar.js";
import { renderDashboardPage } from "./pages/dashboard.js";
import { renderMyTasksPage } from "./pages/myTasks.js";
import { renderNotificationsPage } from "./pages/notifications.js";
import { renderProjectBoardPage } from "./pages/projectBoard.js";
import { renderProjectsPage } from "./pages/projects.js";
import { renderSettingsPage } from "./pages/settings.js";
import { renderTeamsPage } from "./pages/teams.js";
import { applyTheme, state } from "./state.js";
import { toast } from "./ui.js";

const PUBLIC_PATHS = new Set(["/login", "/register", "/forgot-password", "/reset-password"]);
let notifPollTimer = null;

function startNotifPolling() {
  stopNotifPolling();
  refreshNavbarNotifications();
  notifPollTimer = window.setInterval(() => {
    if (state.user) refreshNavbarNotifications();
  }, 10_000);
}

function stopNotifPolling() {
  if (notifPollTimer) {
    clearInterval(notifPollTimer);
    notifPollTimer = null;
  }
}

function navigate(path, { replace = false } = {}) {
  if (replace) {
    window.history.replaceState({}, "", path);
  } else if (window.location.pathname + window.location.search !== path) {
    window.history.pushState({}, "", path);
  }
  renderRoute();
}

async function renderRoute() {
  const root = document.getElementById("app");
  if (!root) return;

  const path = window.location.pathname || "/";
  const isAuth = Boolean(state.user);

  if (PUBLIC_PATHS.has(path)) {
    stopNotifPolling();
    if (isAuth) {
      navigate("/dashboard", { replace: true });
      return;
    }
    if (path === "/login") renderLoginPage(root);
    else if (path === "/register") renderRegisterPage(root);
    else if (path === "/forgot-password") renderForgotPasswordPage(root);
    else if (path === "/reset-password") renderResetPasswordPage(root);
    return;
  }

  if (!isAuth) {
    stopNotifPolling();
    navigate("/login", { replace: true });
    return;
  }

  if (path === "/") {
    navigate("/dashboard", { replace: true });
    return;
  }

  if (!notifPollTimer) startNotifPolling();

  const pageRoot = renderAppShell(root, path);

  const projectMatch = path.match(/^\/projects\/([0-9a-fA-F-]{36})$/);
  if (projectMatch) {
    await renderProjectBoardPage(pageRoot, projectMatch[1]);
  } else if (path === "/dashboard") {
    await renderDashboardPage(pageRoot);
  } else if (path === "/my-tasks") {
    if (state.user?.role !== "member") {
      navigate("/dashboard", { replace: true });
      return;
    }
    await renderMyTasksPage(pageRoot);
  } else if (path === "/projects") {
    await renderProjectsPage(pageRoot);
  } else if (path === "/teams") {
    await renderTeamsPage(pageRoot);
  } else if (path === "/calendar") {
    await renderCalendarPage(pageRoot);
  } else if (path === "/analytics") {
    if (state.user?.role === "member") {
      navigate("/dashboard", { replace: true });
      return;
    }
    await renderAnalyticsPage(pageRoot);
  } else if (path === "/notifications") {
    await renderNotificationsPage(pageRoot);
  } else if (path === "/users") {
    if (state.user?.role !== "admin") {
      navigate("/dashboard", { replace: true });
      return;
    }
    await renderSettingsPage(pageRoot, { initialTab: "admin" });
  } else if (path === "/settings") {
    await renderSettingsPage(pageRoot);
  } else {
    navigate("/dashboard", { replace: true });
  }
}

// Intercept SPA links cleanly
document.addEventListener("click", (e) => {
  const link = e.target.closest("a[data-link]");
  if (!link) return;
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  navigate(link.getAttribute("href"));
});

window.addEventListener("popstate", () => renderRoute());

state.navigate = navigate;
state.rerenderCurrentPage = () => renderRoute();

onSessionExpired(() => {
  setAccessToken(null);
  state.user = null;
  stopNotifPolling();
  toast("Your session expired. Please sign in again.", "warning");
  navigate("/login", { replace: true });
});

async function bootstrap() {
  applyTheme(state.theme);
  try {
    const token = await silentRefresh();
    if (token) {
      const meRes = await api.me();
      state.user = meRes.data;
      if (state.user?.preferences?.theme) {
        applyTheme(state.user.preferences.theme);
      }
    }
  } catch {
    setAccessToken(null);
    state.user = null;
  }
  renderRoute();
}

bootstrap();
