import { api } from "../api.js";
import { icon } from "../icons.js";
import { isAdmin, isWorkspacePM } from "../state.js";
import {
  closeModal,
  confirmDialog,
  esc,
  errorStateHtml,
  formatShortDate,
  formatUserOption,
  openModal,
  renderAvatar,
  roleBadge,
  skeletonCards,
  specialtyBadge,
  toast,
} from "../ui.js";

export async function renderTeamsPage(container) {
  let selectedTeamId = null;

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">Teams</h1>
        <p class="page-subtitle">Organize members, assign team leads, and view team-owned projects.</p>
      </div>
      <div class="page-actions">
        ${isWorkspacePM() ? `<button type="button" class="btn btn-primary btn-sm" id="btn-create-team">${icon("plus", 15)} New Team</button>` : ""}
      </div>
    </div>
    <div id="teams-host">${skeletonCards()}</div>
  `;

  const host = container.querySelector("#teams-host");

  function openTeamModal(existing = null) {
    const isEdit = Boolean(existing);
    openModal({
      title: isEdit ? `Edit Team: ${existing.name}` : "Create Team",
      subtitle: "Team names are globally unique across your workspace.",
      bodyHtml: `
        <form id="team-form" class="form-stack">
          <div class="field">
            <label class="field-label" for="tf-name">Team name</label>
            <input class="input" id="tf-name" name="name" value="${esc(existing?.name || "")}" placeholder="e.g. Platform Engineering" required />
          </div>
          <div class="field">
            <label class="field-label" for="tf-desc">Description</label>
            <textarea class="textarea" id="tf-desc" name="description" placeholder="What does this team own?">${esc(existing?.description || "")}</textarea>
          </div>
          <div class="form-actions">
            <button type="button" class="btn btn-outline" id="tf-cancel">Cancel</button>
            <button type="submit" class="btn btn-primary" id="tf-submit">${isEdit ? "Save" : "Create Team"}</button>
          </div>
        </form>
      `,
      onMount: (dlg) => {
        dlg.querySelector("#tf-cancel").addEventListener("click", closeModal);
        dlg.querySelector("#team-form").addEventListener("submit", async (e) => {
          e.preventDefault();
          const btn = dlg.querySelector("#tf-submit");
          btn.disabled = true;
          try {
            const payload = {
              name: e.target.name.value.trim(),
              description: e.target.description.value.trim() || null,
            };
            if (isEdit) {
              await api.updateTeam(existing.id, payload);
              toast("Team updated!", "success");
            } else {
              const res = await api.createTeam(payload);
              selectedTeamId = res.data.id;
              toast("Team created!", "success");
            }
            closeModal();
            load();
          } catch (err) {
            toast(err.message || "Could not save team.", "error");
            btn.disabled = false;
          }
        });
      },
    });
  }

  async function load() {
    try {
      const teams = (await api.listTeams({ per_page: 50 })).data || [];
      if (!teams.length) {
        host.innerHTML = `
          <div class="empty-state">
            <div class="empty-icon">${icon("users", 24)}</div>
            <h3 class="empty-title">No teams yet</h3>
            <p class="empty-desc">Create a team to group collaborators and share team-visible projects.</p>
            ${isWorkspacePM() ? `<button type="button" class="btn btn-primary btn-sm" id="empty-create-team">${icon("plus", 15)} Create Team</button>` : ""}
          </div>
        `;
        host.querySelector("#empty-create-team")?.addEventListener("click", () => openTeamModal());
        return;
      }

      if (!selectedTeamId || !teams.some((t) => t.id === selectedTeamId)) {
        selectedTeamId = teams[0].id;
      }

      const [detailRes, usersRes] = await Promise.all([
        api.getTeam(selectedTeamId),
        api.listUsers({ per_page: 100 }),
      ]);
      const detail = detailRes.data;
      const allUsers = usersRes.data || [];
      const canManage = isAdmin() || detail.my_role === "lead";
      const memberIds = new Set(detail.members.map((m) => m.user_id));
      const available = allUsers.filter((u) => !memberIds.has(u.id));

      host.innerHTML = `
        <div class="grid-dash" style="grid-template-columns:4fr 8fr">
          <div class="stack-sm">
            ${teams
              .map(
                (t) => `
              <button type="button" class="card team-select-card" data-tid="${esc(t.id)}" style="text-align:left;padding:15px 16px;cursor:pointer;border-color:${t.id === selectedTeamId ? "var(--primary)" : "var(--border)"};background:${t.id === selectedTeamId ? "var(--primary-soft)" : "var(--surface)"}">
                <div class="row-between" style="margin-bottom:4px">
                  <strong style="font-size:14px">${esc(t.name)}</strong>
                  ${t.my_role ? roleBadge(t.my_role) : ""}
                </div>
                <div style="font-size:12px;color:var(--text-muted)">${t.member_count} members • ${t.project_count} projects</div>
              </button>
            `
              )
              .join("")}
          </div>

          <div class="stack-lg">
            <div class="card">
              <div class="card-header">
                <div>
                  <h3 class="card-title" style="font-size:17px">${esc(detail.name)}</h3>
                  <p class="card-subtitle">${esc(detail.description || "No team description.")}</p>
                </div>
                ${
                  canManage
                    ? `<div class="row-gap">
                        <button type="button" class="btn btn-outline btn-xs" id="team-edit-btn">${icon("edit", 13)} Edit</button>
                        <button type="button" class="btn btn-outline btn-xs" id="team-del-btn" style="color:var(--danger)">${icon("trash", 13)} Delete</button>
                      </div>`
                    : ""
                }
              </div>
              ${
                canManage
                  ? `<div class="card-body" style="border-top:1px solid var(--border)">
                      <form id="team-add-member" class="row-gap">
                        <select class="select" name="user_id" style="max-width:340px" required>
                          <option value="">Invite workspace user...</option>
                          ${available.map((u) => `<option value="${esc(u.id)}">${esc(formatUserOption(u))}</option>`).join("")}
                        </select>
                        <select class="select" name="role" style="max-width:140px">
                          <option value="member">Member</option>
                          <option value="lead">Team Lead</option>
                        </select>
                        <button type="submit" class="btn btn-primary btn-sm" ${available.length ? "" : "disabled"}>Add Member</button>
                      </form>
                    </div>`
                  : ""
              }
              <div class="table-wrap" style="border-top:1px solid var(--border)">
                <table class="table">
                  <thead>
                    <tr><th>Member</th><th>Specialty</th><th>Team Role</th><th>Joined</th>${canManage ? "<th>Actions</th>" : ""}</tr>
                  </thead>
                  <tbody>
                    ${detail.members
                      .map(
                        (m) => `
                      <tr>
                        <td>
                          <div class="row-gap" style="gap:10px">
                            ${renderAvatar(m.user, "sm")}
                            <div>
                              <div style="font-weight:600">${esc(m.user.full_name)}</div>
                              <div style="font-size:11.5px;color:var(--text-muted)">${esc(m.user.email)}</div>
                            </div>
                          </div>
                        </td>
                        <td>${specialtyBadge(m.user.job_title)}</td>
                        <td>${roleBadge(m.role)}</td>
                        <td style="color:var(--text-muted)">${esc(formatShortDate(m.joined_at))}</td>
                        ${
                          canManage
                            ? `<td>
                                <div class="row-gap" style="gap:6px">
                                  <button type="button" class="btn btn-outline btn-xs tm-toggle-role" data-uid="${esc(m.user_id)}" data-next="${m.role === "lead" ? "member" : "lead"}">
                                    ${m.role === "lead" ? "Make Member" : "Make Lead"}
                                  </button>
                                  <button type="button" class="btn btn-ghost btn-xs tm-rem-btn" data-uid="${esc(m.user_id)}" data-uname="${esc(m.user.full_name)}" style="color:var(--danger)">${icon("trash", 14)}</button>
                                </div>
                              </td>`
                            : ""
                        }
                      </tr>
                    `
                      )
                      .join("")}
                  </tbody>
                </table>
              </div>
            </div>

            <div class="card">
              <div class="card-header"><h3 class="card-title">Team Projects (${detail.projects.length})</h3></div>
              <div class="card-body">
                ${
                  detail.projects.length === 0
                    ? `<p style="font-size:13px;color:var(--text-muted);margin:0">No projects are currently linked to this team.</p>`
                    : `<div class="grid-2">
                        ${detail.projects
                          .map(
                            (p) => `
                          <a href="/projects/${esc(p.id)}" data-link style="display:block;padding:12px 14px;border:1px solid var(--border);border-radius:10px;color:inherit;text-decoration:none">
                            <div class="row-between" style="margin-bottom:4px">
                              <span class="badge badge-indigo">${esc(p.key)}</span>
                              <span class="badge badge-neutral">${esc(p.visibility)}</span>
                            </div>
                            <strong style="font-size:14px">${esc(p.name)}</strong>
                            <div style="font-size:11.5px;color:var(--text-muted);margin-top:4px">Due ${esc(formatShortDate(p.due_date))}</div>
                          </a>
                        `
                          )
                          .join("")}
                      </div>`
                }
              </div>
            </div>
          </div>
        </div>
      `;

      host.querySelectorAll(".team-select-card").forEach((card) => {
        card.addEventListener("click", () => {
          selectedTeamId = card.dataset.tid;
          load();
        });
      });

      host.querySelector("#team-edit-btn")?.addEventListener("click", () => openTeamModal(detail));
      host.querySelector("#team-del-btn")?.addEventListener("click", () => {
        confirmDialog({
          title: `Delete team "${detail.name}"?`,
          description:
            "Any team-visible projects owned by this team will safely detach (team_id=NULL) and convert to private while retaining Project Managers.",
          confirmLabel: "Delete Team",
          onConfirm: async () => {
            const r = await api.deleteTeam(detail.id);
            selectedTeamId = null;
            toast(`Team deleted (${r.data.detached_projects} project(s) safely detached).`, "success");
            load();
          },
        });
      });

      host.querySelector("#team-add-member")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await api.addTeamMember(detail.id, { user_id: e.target.user_id.value, role: e.target.role.value });
          toast("Member added to team.", "success");
          load();
        } catch (err) {
          toast(err.message || "Could not add member.", "error");
        }
      });

      host.querySelectorAll(".tm-toggle-role").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await api.updateTeamMemberRole(detail.id, btn.dataset.uid, btn.dataset.next);
            toast("Team role updated.", "success");
            load();
          } catch (err) {
            toast(err.message || "Could not update role.", "error");
          }
        });
      });

      host.querySelectorAll(".tm-rem-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          confirmDialog({
            title: `Remove ${btn.dataset.uname} from team?`,
            description: "They will also lose implicit access to team-visible projects.",
            confirmLabel: "Remove",
            onConfirm: async () => {
              await api.removeTeamMember(detail.id, btn.dataset.uid);
              toast("Member removed.", "success");
              load();
            },
          });
        });
      });
    } catch (err) {
      host.innerHTML = errorStateHtml(err.message || "Unable to load teams.");
      host.querySelector("#retry-page-btn")?.addEventListener("click", load);
    }
  }

  container.querySelector("#btn-create-team")?.addEventListener("click", () => openTeamModal());
  await load();
}
