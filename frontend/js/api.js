/**
 * TaskFlow Fetch API Client
 * - Access JWT held strictly in memory (never localStorage)
 * - Automatic X-CSRF-TOKEN header + credentials: "include" for /api/auth/refresh & /logout
 * - Single-flight silent token refresh on 401
 */

let accessToken = null;
let sessionExpiredHandler = null;
let refreshPromise = null;

export function setAccessToken(token) {
  accessToken = token;
}

export function getAccessToken() {
  return accessToken;
}

export function onSessionExpired(cb) {
  sessionExpiredHandler = cb;
}

export function readCookie(name) {
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const m = document.cookie.match(new RegExp(`(?:^|; )${escaped}=([^;]*)`));
  return m ? decodeURIComponent(m[1]) : null;
}

export class ApiError extends Error {
  constructor(status, code, message, details = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function parseErrorPayload(status, data) {
  const err = data?.error;
  if (err) {
    let msg = err.message || "Request failed.";
    if (err.details && typeof err.details === "object") {
      const first = Object.values(err.details)[0];
      if (Array.isArray(first) && first[0]) msg = first[0];
      else if (typeof first === "string") msg = first;
    }
    return new ApiError(status, err.code || "API_ERROR", msg, err.details || {});
  }
  return new ApiError(status, "HTTP_ERROR", `Request failed with status ${status}.`);
}

export async function silentRefresh() {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const headers = { "Content-Type": "application/json" };
        const csrf = readCookie("csrf_refresh_token");
        if (csrf) headers["X-CSRF-TOKEN"] = csrf;
        const res = await fetch("/api/auth/refresh", {
          method: "POST",
          credentials: "include",
          headers,
          body: "{}",
        });
        if (!res.ok) {
          setAccessToken(null);
          return null;
        }
        const json = await res.json();
        const newTok = json?.data?.access_token || null;
        setAccessToken(newTok);
        return newTok;
      } catch {
        setAccessToken(null);
        return null;
      } finally {
        refreshPromise = null;
      }
    })();
  }
  return refreshPromise;
}

function buildUrl(path, params) {
  if (!params) return `/api${path}`;
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") {
      qs.set(k, String(v));
    }
  });
  const query = qs.toString();
  return query ? `/api${path}?${query}` : `/api${path}`;
}

export async function request(method, path, { body, params, _retry = false } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (accessToken) {
    headers["Authorization"] = `Bearer ${accessToken}`;
  }
  if (path.startsWith("/auth/refresh") || path.startsWith("/auth/logout")) {
    const csrf = readCookie("csrf_refresh_token");
    if (csrf) headers["X-CSRF-TOKEN"] = csrf;
  }

  const res = await fetch(buildUrl(path, params), {
    method,
    credentials: "include",
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  const isAuthBypass =
    path.startsWith("/auth/login") ||
    path.startsWith("/auth/register") ||
    path.startsWith("/auth/refresh") ||
    path.startsWith("/auth/logout");

  if (res.status === 401 && !_retry && !isAuthBypass) {
    const nextToken = await silentRefresh();
    if (nextToken) {
      return request(method, path, { body, params, _retry: true });
    }
    if (sessionExpiredHandler) sessionExpiredHandler();
  }

  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }

  if (!res.ok) {
    throw parseErrorPayload(res.status, data);
  }
  return data;
}

export const api = {
  // Auth
  register: (body) => request("POST", "/auth/register", { body }),
  login: (body) => request("POST", "/auth/login", { body }),
  logout: () => request("POST", "/auth/logout", { body: {} }),
  me: () => request("GET", "/auth/me"),
  forgotPassword: (email) => request("POST", "/auth/forgot-password", { body: { email } }),
  resetPassword: (body) => request("POST", "/auth/reset-password", { body }),

  // Users & Settings
  listUsers: (params) => request("GET", "/users", { params }),
  adminCreateUser: (body) => request("POST", "/users", { body }),
  updateProfile: (body) => request("PATCH", "/users/me", { body }),
  changePassword: (body) => request("PUT", "/users/me/password", { body }),
  getPreferences: () => request("GET", "/users/me/preferences"),
  updatePreferences: (body) => request("PATCH", "/users/me/preferences", { body }),
  adminUpdateRole: (userId, body) => request("PATCH", `/users/${userId}/role`, { body }),

  // Teams
  listTeams: (params) => request("GET", "/teams", { params }),
  getTeam: (id) => request("GET", `/teams/${id}`),
  createTeam: (body) => request("POST", "/teams", { body }),
  updateTeam: (id, body) => request("PUT", `/teams/${id}`, { body }),
  deleteTeam: (id) => request("DELETE", `/teams/${id}`),
  addTeamMember: (id, body) => request("POST", `/teams/${id}/members`, { body }),
  updateTeamMemberRole: (id, uid, role) => request("PATCH", `/teams/${id}/members/${uid}`, { body: { role } }),
  removeTeamMember: (id, uid) => request("DELETE", `/teams/${id}/members/${uid}`),

  // Projects
  listProjects: (params) => request("GET", "/projects", { params }),
  getProject: (id) => request("GET", `/projects/${id}`),
  createProject: (body) => request("POST", "/projects", { body }),
  updateProject: (id, body) => request("PUT", `/projects/${id}`, { body }),
  deleteProject: (id) => request("DELETE", `/projects/${id}`),
  addProjectMember: (id, body) => request("POST", `/projects/${id}/members`, { body }),
  updateProjectMemberRole: (id, uid, role) => request("PATCH", `/projects/${id}/members/${uid}`, { body: { role } }),
  removeProjectMember: (id, uid) => request("DELETE", `/projects/${id}/members/${uid}`),
  createLabel: (id, body) => request("POST", `/projects/${id}/labels`, { body }),
  deleteLabel: (id, lid) => request("DELETE", `/projects/${id}/labels/${lid}`),
  projectActivity: (id, params) => request("GET", `/projects/${id}/activity`, { params }),

  // Tasks & Comments
  listTasks: (params) => request("GET", "/tasks", { params }),
  getTask: (id) => request("GET", `/tasks/${id}`),
  createTask: (body) => request("POST", "/tasks", { body }),
  updateTask: (id, body) => request("PUT", `/tasks/${id}`, { body }),
  claimTask: (id) => request("POST", `/tasks/${id}/claim`, { body: {} }),
  moveTaskStatus: (id, body) => request("PATCH", `/tasks/${id}/status`, { body }),
  deleteTask: (id) => request("DELETE", `/tasks/${id}`),
  addComment: (id, content) => request("POST", `/tasks/${id}/comments`, { body: { content } }),
  deleteComment: (id, cid) => request("DELETE", `/tasks/${id}/comments/${cid}`),

  // Notifications, Activity, Calendar, Search, Analytics
  listNotifications: (params) => request("GET", "/notifications", { params }),
  markNotificationRead: (id) => request("PATCH", `/notifications/${id}/read`, { body: {} }),
  markAllNotificationsRead: () => request("PATCH", "/notifications/read-all", { body: {} }),
  listActivity: (params) => request("GET", "/activity", { params }),
  getCalendar: (params) => request("GET", "/calendar", { params }),
  search: (q) => request("GET", "/search", { params: { q } }),
  getDashboard: () => request("GET", "/analytics/dashboard"),
  getOverview: (params) => request("GET", "/analytics/overview", { params }),
};
