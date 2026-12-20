import { api } from "../api.js";
import { icon } from "../icons.js";
import { applyTheme, isAdmin, resolveTheme, state } from "../state.js";
import {
  closeModal,
  esc,
  formatShortDate,
  openModal,
  renderAvatar,
  renderSpecialtyPickerHtml,
  roleBadge,
  specialtyBadge,
  toast,
  wireSpecialtyPicker,
} from "../ui.js";

function syncTopbarThemeIcon() {
  const btn = document.getElementById("topbar-theme-btn");
  if (btn) {
    btn.innerHTML = icon(resolveTheme() === "dark" ? "sun" : "moon", 17);
  }
}

export async function renderSettingsPage(container, { initialTab = null } = {}) {
  const requestedTab = initialTab || new URLSearchParams(window.location.search).get("tab");
  const validTabs = new Set(["profile", "password", "appearance", "notifications", "admin"]);
  let activeTab =
    requestedTab && validTabs.has(requestedTab) && (requestedTab !== "admin" || isAdmin())
      ? requestedTab
      : "profile";
  let userSearch = "";

  let prefs = state.user?.preferences || {
    theme: state.theme,
    notify_task_assigned: true,
    notify_task_status: true,
    notify_deadline_upcoming: true,
    notify_project_invite: true,
    notify_comment_added: true,
  };

  try {
    prefs = (await api.getPreferences()).data;
    if (state.user) state.user.preferences = prefs;
  } catch {
    // fallback to cached prefs
  }

  function render() {
    const u = state.user;
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">Settings</h1>
          <p class="page-subtitle">Manage your account profile, security, appearance, and notification preferences.</p>
        </div>
      </div>

      <div class="toolbar">
        <div class="tabs">
          <button type="button" class="tab-btn ${activeTab === "profile" ? "active" : ""}" data-tab="profile">Profile &amp; Account</button>
          <button type="button" class="tab-btn ${activeTab === "password" ? "active" : ""}" data-tab="password">Password</button>
          <button type="button" class="tab-btn ${activeTab === "appearance" ? "active" : ""}" data-tab="appearance">Appearance</button>
          <button type="button" class="tab-btn ${activeTab === "notifications" ? "active" : ""}" data-tab="notifications">Notifications</button>
          ${isAdmin() ? `<button type="button" class="tab-btn ${activeTab === "admin" ? "active" : ""}" data-tab="admin">${icon("shield", 14)} Workspace Roles</button>` : ""}
        </div>
      </div>

      <div id="settings-panel"></div>
    `;

    container.querySelectorAll(".tab-btn").forEach((b) => {
      b.addEventListener("click", () => {
        activeTab = b.dataset.tab;
        render();
      });
    });

    const panel = container.querySelector("#settings-panel");

    if (activeTab === "profile") {
      panel.innerHTML = `
        <div class="card" style="max-width:680px">
          <div class="card-header" style="border-bottom:1px solid var(--border);padding-bottom:16px">
            <div class="row-gap" style="gap:14px">
              ${renderAvatar(u, "lg")}
              <div>
                <h3 class="card-title" style="font-size:16px">${esc(u.full_name)}</h3>
                <div class="row-gap" style="margin-top:4px;gap:8px">
                  ${roleBadge(u.role)}
                  <span style="font-size:12px;color:var(--text-muted)">${esc(u.email)}</span>
                </div>
                <div style="font-size:11.5px;color:var(--text-muted);margin-top:4px">
                  Joined ${esc(formatShortDate(u.created_at))}
                  ${u.last_login_at ? ` • Last sign-in ${esc(formatShortDate(u.last_login_at))}` : ""}
                </div>
              </div>
            </div>
          </div>
          <div class="card-body">
            <form id="set-profile-form" class="form-stack">
              <div class="form-grid-2">
                <div class="field">
                  <label class="field-label" for="sp-name">Full name</label>
                  <input class="input" id="sp-name" name="full_name" value="${esc(u.full_name)}" required />
                </div>
                <div class="field">
                  <label class="field-label" for="sp-email">Email address</label>
                  <input class="input" id="sp-email" name="email" type="email" value="${esc(u.email)}" required />
                </div>
              </div>
              <div class="form-grid-2">
                ${renderSpecialtyPickerHtml({ idPrefix: "sp", currentValue: u.job_title || "", label: "Specialty / Expertise" })}
                <div class="field">
                  <label class="field-label" for="sp-avatar">Avatar URL (optional, HTTPS only)</label>
                  <input class="input" id="sp-avatar" name="avatar_url" value="${esc(u.avatar_url || "")}" placeholder="Leave blank to use initials" />
                </div>
              </div>
              <div class="form-actions">
                <button type="submit" class="btn btn-primary" id="sp-save">Save Profile</button>
              </div>
            </form>
          </div>
        </div>
      `;

      const getProfileSpecialty = wireSpecialtyPicker(panel, "sp");
      panel.querySelector("#set-profile-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const f = e.target;
        const avatarVal = f.avatar_url.value.trim();
        if (avatarVal && !avatarVal.startsWith("https://")) {
          return toast("Avatar URL must start with https:// (or leave it blank).", "error");
        }
        const btn = panel.querySelector("#sp-save");
        btn.disabled = true;
        btn.textContent = "Saving...";
        try {
          const res = await api.updateProfile({
            full_name: f.full_name.value.trim(),
            email: f.email.value.trim(),
            job_title: getProfileSpecialty(),
            avatar_url: avatarVal || null,
          });
          state.user = { ...res.data, preferences: prefs };
          toast("Profile updated!", "success");
          if (state.rerenderCurrentPage) state.rerenderCurrentPage();
        } catch (err) {
          toast(err.message || "Could not update profile.", "error");
          btn.disabled = false;
          btn.textContent = "Save Profile";
        }
      });
    } else if (activeTab === "password") {
      panel.innerHTML = `
        <div class="card" style="max-width:540px">
          <div class="card-header">
            <div>
              <h3 class="card-title">Change Password</h3>
              <p class="card-subtitle">Your current session stays active while all other devices are signed out for security.</p>
            </div>
          </div>
          <div class="card-body">
            <form id="set-pw-form" class="form-stack">
              <div class="field">
                <label class="field-label" for="pw-cur">Current password</label>
                <input class="input" id="pw-cur" name="current_password" type="password" autocomplete="current-password" required />
              </div>
              <div class="field">
                <label class="field-label" for="pw-new">New password</label>
                <input class="input" id="pw-new" name="new_password" type="password" autocomplete="new-password" placeholder="Min 8 characters, include a letter and number" required />
              </div>
              <div class="field">
                <label class="field-label" for="pw-conf">Confirm new password</label>
                <input class="input" id="pw-conf" name="confirm" type="password" autocomplete="new-password" required />
              </div>
              <div class="form-actions">
                <button type="submit" class="btn btn-primary" id="pw-save">Update Password</button>
              </div>
            </form>
          </div>
        </div>
      `;

      panel.querySelector("#set-pw-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const f = e.target;
        const np = f.new_password.value;
        if (np.length < 8 || !/[A-Za-z]/.test(np) || !/\d/.test(np)) {
          return toast("Password must be at least 8 characters with a letter and a number.", "error");
        }
        if (np !== f.confirm.value) return toast("New passwords do not match.", "error");
        const btn = panel.querySelector("#pw-save");
        btn.disabled = true;
        btn.textContent = "Updating...";
        try {
          await api.changePassword({
            current_password: f.current_password.value,
            new_password: np,
          });
          f.reset();
          toast("Password updated! Other devices have been signed out.", "success");
        } catch (err) {
          toast(err.message || "Could not change password.", "error");
        } finally {
          btn.disabled = false;
          btn.textContent = "Update Password";
        }
      });
    } else if (activeTab === "appearance") {
      const currentTheme = prefs.theme || state.theme;
      panel.innerHTML = `
        <div class="card" style="max-width:600px">
          <div class="card-header">
            <div>
              <h3 class="card-title">Theme Preferences</h3>
              <p class="card-subtitle">Choose how TaskFlow looks across your workspace. Saved automatically to your account.</p>
            </div>
          </div>
          <div class="card-body">
            <div class="grid-3">
              ${[
                { id: "light", label: "Light", desc: "Crisp slate & white", ic: "sun" },
                { id: "dark", label: "Dark", desc: "Deep midnight slate", ic: "moon" },
                { id: "system", label: "System", desc: "Match device theme", ic: "layers" },
              ]
                .map(
                  (t) => `
                <button type="button" class="card theme-pick-btn" data-theme="${t.id}" style="padding:15px;text-align:left;cursor:pointer;border-color:${currentTheme === t.id ? "var(--primary)" : "var(--border)"};background:${currentTheme === t.id ? "var(--primary-soft)" : "var(--surface)"}">
                  <div class="row-between" style="margin-bottom:6px">
                    <span style="color:${currentTheme === t.id ? "var(--primary)" : "var(--text-muted)"}">${icon(t.ic, 17)}</span>
                    ${currentTheme === t.id ? `<span class="badge badge-indigo">Active</span>` : ""}
                  </div>
                  <strong style="display:block;font-size:14px">${t.label}</strong>
                  <span style="font-size:12px;color:var(--text-muted)">${t.desc}</span>
                </button>
              `
                )
                .join("")}
            </div>
          </div>
        </div>
      `;

      panel.querySelectorAll(".theme-pick-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const chosen = btn.dataset.theme;
          applyTheme(chosen);
          syncTopbarThemeIcon();
          prefs = { ...prefs, theme: chosen };
          if (state.user) state.user.preferences = prefs;
          render();
          try {
            prefs = (await api.updatePreferences({ theme: chosen })).data;
            if (state.user) state.user.preferences = prefs;
            toast(`Theme switched to ${chosen}.`, "success");
          } catch (err) {
            toast(err.message || "Could not save theme.", "error");
          }
        });
      });
    } else if (activeTab === "notifications") {
      const role = state.user?.role || "member";
      const roleToggles = {
        admin: [
          {
            key: "notify_comment_added",
            label: "New Comments",
            desc: "Notify me when teammates reply to comments on tasks I participated in.",
          },
        ],
        project_manager: [
          {
            key: "notify_project_invite",
            label: "Project Manager Assignments",
            desc: "Notify me when an Admin assigns me to manage a project.",
          },
          {
            key: "notify_task_status",
            label: "Task Status Changes",
            desc: "Notify me when Members move tasks across Kanban columns in my projects.",
          },
          {
            key: "notify_deadline_upcoming",
            label: "Unassigned Upcoming Deadlines",
            desc: "Alert me within 24 hours if an unassigned task in my project is due soon.",
          },
          {
            key: "notify_comment_added",
            label: "New Comments",
            desc: "Notify me when Members comment on tasks I created or follow.",
          },
        ],
        member: [
          {
            key: "notify_task_assigned",
            label: "Task Assignments",
            desc: "Notify me when a Project Manager assigns a task to me.",
          },
          {
            key: "notify_task_status",
            label: "Task Status Changes",
            desc: "Notify me when a task assigned to me changes column status.",
          },
          {
            key: "notify_deadline_upcoming",
            label: "Upcoming Deadlines",
            desc: "Alert me within 24 hours before my assigned tasks are due.",
          },
          {
            key: "notify_project_invite",
            label: "Project Invitations",
            desc: "Notify me when a Project Manager adds me to a project.",
          },
          {
            key: "notify_comment_added",
            label: "New Comments",
            desc: "Notify me when someone comments on tasks I'm assigned to or follow.",
          },
        ],
      };

      const toggles = roleToggles[role] || roleToggles.member;

      panel.innerHTML = `
        <div class="card" style="max-width:660px">
          <div class="card-header">
            <div>
              <h3 class="card-title">Notification Preferences</h3>
              <p class="card-subtitle">
                ${
                  role === "admin"
                    ? "Admins monitor workspace activity via the Dashboard & Audit Log; configure comment alerts below."
                    : "Choose which in-app notifications are generated for your account."
                }
              </p>
            </div>
          </div>
          <div class="card-body" style="padding:0">
            ${toggles
              .map(
                (t) => `
              <div class="feed-item" style="align-items:center;justify-content:space-between">
                <div>
                  <div style="font-size:13.5px;font-weight:600">${t.label}</div>
                  <div style="font-size:12px;color:var(--text-muted)">${t.desc}</div>
                </div>
                <label class="switch">
                  <input type="checkbox" class="pref-toggle" data-key="${t.key}" ${prefs[t.key] ? "checked" : ""} />
                  <span class="switch-slider"></span>
                </label>
              </div>
            `
              )
              .join("")}
          </div>
        </div>
      `;

      panel.querySelectorAll(".pref-toggle").forEach((inp) => {
        inp.addEventListener("change", async () => {
          const key = inp.dataset.key;
          try {
            prefs = (await api.updatePreferences({ [key]: inp.checked })).data;
            if (state.user) state.user.preferences = prefs;
            toast("Notification preference saved.", "success");
          } catch (err) {
            inp.checked = !inp.checked;
            toast(err.message || "Could not save preference.", "error");
          }
        });
      });
    } else if (activeTab === "admin" && isAdmin()) {
      panel.innerHTML = `<div class="skeleton" style="height:240px"></div>`;
      api
        .listUsers({ per_page: 100, include_inactive: true })
        .then((res) => {
          const allUsers = res.data || [];

          const renderTable = () => {
            const q = userSearch.trim().toLowerCase();
            const filtered = q
              ? allUsers.filter(
                  (item) =>
                    item.full_name.toLowerCase().includes(q) ||
                    item.email.toLowerCase().includes(q) ||
                    item.role.toLowerCase().includes(q) ||
                    (item.job_title || "").toLowerCase().includes(q)
                )
              : allUsers;

            panel.innerHTML = `
              <div class="card">
                <div class="card-header" style="flex-wrap:wrap;gap:12px">
                  <div>
                    <h3 class="card-title">Workspace Users &amp; Roles (${allUsers.length} users)</h3>
                    <p class="card-subtitle">Create accounts, set each member's specialty (Frontend, Backend, UI/UX, etc.), and manage roles.</p>
                  </div>
                  <div class="row-gap" style="gap:10px;flex-wrap:wrap">
                    <input type="search" id="admin-user-search" class="input" value="${esc(userSearch)}" placeholder="Filter by name, email, or specialty..." style="width:255px;height:34px;font-size:12.5px" />
                    <button type="button" class="btn btn-primary btn-sm" id="admin-add-user-btn">
                      ${icon("plus", 14)} Add Member / User
                    </button>
                  </div>
                </div>
                <div class="table-wrap">
                  <table class="table">
                    <thead>
                      <tr><th>User</th><th>Specialty</th><th>Workspace Role</th><th>Account Status</th></tr>
                    </thead>
                    <tbody>
                      ${filtered
                        .map((item) => {
                          const isSelf = item.id === u.id;
                          return `
                            <tr>
                              <td>
                                <div class="row-gap" style="gap:10px">
                                  ${renderAvatar(item, "sm")}
                                  <div>
                                    <div class="row-gap" style="gap:6px">
                                      <strong style="font-weight:600">${esc(item.full_name)}</strong>
                                      ${isSelf ? `<span class="badge badge-indigo">You</span>` : ""}
                                    </div>
                                    <div style="font-size:11.5px;color:var(--text-muted)">${esc(item.email)}</div>
                                  </div>
                                </div>
                              </td>
                              <td>
                                <div class="row-gap" style="gap:6px">
                                  ${specialtyBadge(item.job_title)}
                                  <button type="button" class="btn btn-ghost btn-xs admin-edit-spec-btn" data-uid="${esc(item.id)}" title="Edit specialty">
                                    ${icon("edit", 13)}
                                  </button>
                                </div>
                              </td>
                              <td>
                                ${
                                  isSelf
                                    ? `${roleBadge(item.role)}`
                                    : `<select class="select admin-role-sel" data-uid="${esc(item.id)}" style="width:165px;height:32px;font-size:12.5px">
                                        <option value="member" ${item.role === "member" ? "selected" : ""}>Member</option>
                                        <option value="project_manager" ${item.role === "project_manager" ? "selected" : ""}>Project Manager</option>
                                        <option value="admin" ${item.role === "admin" ? "selected" : ""}>Admin</option>
                                      </select>`
                                }
                              </td>
                              <td>
                                ${
                                  isSelf
                                    ? `<span class="badge badge-success">Active (Protected)</span>`
                                    : `<div class="row-gap" style="gap:10px">
                                        <label class="switch">
                                          <input type="checkbox" class="admin-active-chk" data-uid="${esc(item.id)}" ${item.is_active ? "checked" : ""} />
                                          <span class="switch-slider"></span>
                                        </label>
                                        <span class="badge ${item.is_active ? "badge-success" : "badge-danger"}">
                                          ${item.is_active ? "Active" : "Deactivated"}
                                        </span>
                                      </div>`
                                }
                              </td>
                            </tr>
                          `;
                        })
                        .join("")}
                    </tbody>
                  </table>
                </div>
              </div>
            `;

            const searchEl = panel.querySelector("#admin-user-search");
            searchEl?.addEventListener("input", (e) => {
              userSearch = e.target.value;
              renderTable();
              const nextEl = panel.querySelector("#admin-user-search");
              nextEl?.focus();
              nextEl?.setSelectionRange(userSearch.length, userSearch.length);
            });

            panel.querySelectorAll(".admin-edit-spec-btn").forEach((btn) => {
              btn.addEventListener("click", () => {
                const target = allUsers.find((x) => x.id === btn.dataset.uid);
                if (!target) return;
                openModal({
                  title: `Set Specialty — ${target.full_name}`,
                  subtitle: "Helps Project Managers match tasks and teams to each member's expertise.",
                  size: "modal-sm",
                  bodyHtml: `
                    <form id="edit-spec-form" class="form-stack">
                      ${renderSpecialtyPickerHtml({ idPrefix: "es", currentValue: target.job_title || "", label: "Specialty / Expertise" })}
                      <div class="form-actions">
                        <button type="button" class="btn btn-outline" id="es-cancel">Cancel</button>
                        <button type="submit" class="btn btn-primary" id="es-save">Save Specialty</button>
                      </div>
                    </form>
                  `,
                  onMount: (dlg) => {
                    dlg.querySelector("#es-cancel").addEventListener("click", closeModal);
                    const getSpec = wireSpecialtyPicker(dlg, "es");
                    dlg.querySelector("#edit-spec-form").addEventListener("submit", async (ev) => {
                      ev.preventDefault();
                      const saveBtn = dlg.querySelector("#es-save");
                      saveBtn.disabled = true;
                      saveBtn.textContent = "Saving...";
                      try {
                        const updated = (await api.adminUpdateRole(target.id, { job_title: getSpec() })).data;
                        target.job_title = updated.job_title;
                        if (target.id === state.user?.id) state.user.job_title = updated.job_title;
                        closeModal();
                        toast("Specialty updated.", "success");
                        renderTable();
                      } catch (err) {
                        toast(err.message || "Could not update specialty.", "error");
                        saveBtn.disabled = false;
                        saveBtn.textContent = "Save Specialty";
                      }
                    });
                  },
                });
              });
            });

            panel.querySelector("#admin-add-user-btn")?.addEventListener("click", () => {
              openModal({
                title: "Add Workspace Member / User",
                subtitle: "Create a new account directly in the database so the user can sign in immediately.",
                bodyHtml: `
                  <form id="admin-create-user-form" class="form-stack">
                    <div id="acu-err" class="form-alert" style="display:none"></div>
                    <div class="form-grid-2">
                      <div class="field">
                        <label class="field-label" for="acu-name">Full name *</label>
                        <input class="input" id="acu-name" name="full_name" placeholder="e.g. Omar Khaled" required minlength="2" maxlength="120" />
                      </div>
                      <div class="field">
                        <label class="field-label" for="acu-email">Email address *</label>
                        <input class="input" id="acu-email" name="email" type="email" placeholder="name@company.com" required maxlength="255" />
                      </div>
                    </div>
                    <div class="form-grid-2">
                      <div class="field">
                        <label class="field-label" for="acu-pass">Password *</label>
                        <input class="input" id="acu-pass" name="password" type="password" placeholder="Min 8 chars, letter + number" required minlength="8" />
                        <span style="font-size:11px;color:var(--text-muted)">At least 8 characters with 1 letter and 1 number.</span>
                      </div>
                      <div class="field">
                        <label class="field-label" for="acu-role">Workspace role *</label>
                        <select class="select" id="acu-role" name="role">
                          <option value="member" selected>Member</option>
                          <option value="project_manager">Project Manager</option>
                          <option value="admin">Admin</option>
                        </select>
                      </div>
                    </div>
                    ${renderSpecialtyPickerHtml({ idPrefix: "acu", currentValue: "", label: "Specialty / Expertise (visible to PMs)" })}
                    <div class="form-actions">
                      <button type="button" class="btn btn-outline" id="acu-cancel">Cancel</button>
                      <button type="submit" class="btn btn-primary" id="acu-submit">Create User</button>
                    </div>
                  </form>
                `,
                onMount: (dlg) => {
                  dlg.querySelector("#acu-cancel").addEventListener("click", closeModal);
                  const getSpec = wireSpecialtyPicker(dlg, "acu");
                  const form = dlg.querySelector("#admin-create-user-form");
                  const errBox = dlg.querySelector("#acu-err");
                  const submitBtn = dlg.querySelector("#acu-submit");

                  form.addEventListener("submit", async (ev) => {
                    ev.preventDefault();
                    errBox.style.display = "none";
                    submitBtn.disabled = true;
                    submitBtn.textContent = "Creating...";
                    try {
                      const created = (
                        await api.adminCreateUser({
                          full_name: form.full_name.value.trim(),
                          email: form.email.value.trim(),
                          password: form.password.value,
                          role: form.role.value,
                          job_title: getSpec(),
                        })
                      ).data;
                      allUsers.push(created);
                      allUsers.sort((a, b) => a.full_name.localeCompare(b.full_name));
                      closeModal();
                      toast(`Account created for ${created.full_name} (${created.email}).`, "success");
                      renderTable();
                    } catch (err) {
                      errBox.textContent = err.message || "Could not create user.";
                      errBox.style.display = "block";
                      submitBtn.disabled = false;
                      submitBtn.textContent = "Create User";
                    }
                  });
                },
              });
            });

            panel.querySelectorAll(".admin-role-sel").forEach((sel) => {
              sel.addEventListener("change", async () => {
                const target = allUsers.find((x) => x.id === sel.dataset.uid);
                try {
                  const updated = (await api.adminUpdateRole(sel.dataset.uid, { role: sel.value })).data;
                  if (target) target.role = updated.role;
                  toast("Workspace role updated.", "success");
                } catch (err) {
                  toast(err.message || "Could not update role.", "error");
                  renderTable();
                }
              });
            });

            panel.querySelectorAll(".admin-active-chk").forEach((chk) => {
              chk.addEventListener("change", async () => {
                const target = allUsers.find((x) => x.id === chk.dataset.uid);
                try {
                  const updated = (await api.adminUpdateRole(chk.dataset.uid, { is_active: chk.checked })).data;
                  if (target) target.is_active = updated.is_active;
                  toast(updated.is_active ? "Account activated." : "Account deactivated.", "success");
                  renderTable();
                } catch (err) {
                  chk.checked = !chk.checked;
                  toast(err.message || "Could not update account status.", "error");
                }
              });
            });
          };

          renderTable();
        })
        .catch((err) => {
          panel.innerHTML = `<div class="form-alert">${esc(err.message)}</div>`;
        });
    }
  }

  render();
}
