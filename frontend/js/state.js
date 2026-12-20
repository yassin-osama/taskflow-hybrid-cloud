/**
 * Centralized application state & theme synchronization.
 */

const THEME_KEY = "taskflow-theme";

export const state = {
  user: null,
  sidebarCollapsed: localStorage.getItem("taskflow-sidebar") === "1",
  theme: localStorage.getItem(THEME_KEY) || "system",
  unreadCount: 0,
  recentNotifications: [],
  navigate: null,
  rerenderCurrentPage: null,
};

export function resolveTheme(theme = state.theme) {
  if (theme === "dark") return "dark";
  if (theme === "light") return "light";
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function applyTheme(theme = state.theme) {
  state.theme = theme;
  localStorage.setItem(THEME_KEY, theme);
  document.documentElement.classList.toggle("dark", resolveTheme(theme) === "dark");
}

export function toggleSidebar() {
  state.sidebarCollapsed = !state.sidebarCollapsed;
  localStorage.setItem("taskflow-sidebar", state.sidebarCollapsed ? "1" : "0");
}

export function isAdmin() {
  return state.user?.role === "admin";
}

export function isWorkspacePM() {
  return state.user?.role === "admin" || state.user?.role === "project_manager";
}

export function canMoveTask(task, projectCanManageTasks) {
  if (!state.user) return false;
  if (projectCanManageTasks) return true;
  if (state.user.role === "member" && task.assignee_id === state.user.id) return true;
  return false;
}

window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
  if (state.theme === "system") applyTheme("system");
});
