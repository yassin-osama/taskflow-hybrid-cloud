import { api } from "../api.js";
import { icon } from "../icons.js";
import { isAdmin, state } from "../state.js";
import {
  closeModal,
  confirmDialog,
  esc,
  formatDueShort,
  formatRelative,
  formatUserOption,
  openModal,
  priorityBadge,
  renderAvatar,
  statusBadge,
  toast,
} from "../ui.js";

/**
 * Create Task Modal (used by TopNav Quick Create and Kanban Board "+ Add Task").
 */
export async function openCreateTaskModal({ defaultProjectId = "", defaultStatus = "todo", onCreated } = {}) {
  let projects = [];
  try {
    const res = await api.listProjects({ per_page: 100 });
    projects = res.data || [];
  } catch (err) {
    toast(err.message || "Unable to load projects.", "error");
    return;
  }

  if (projects.length === 0) {
    toast("Create or join a project first before adding tasks.", "warning");
    return;
  }

  const initialProjId = defaultProjectId || projects[0].id;
  let projDetail = null;
  try {
    projDetail = (await api.getProject(initialProjId)).data;
  } catch {
    projDetail = null;
  }

  const renderAssigneeOptions = (detail) => {
    const canAssignOthers = isAdmin() || detail?.can_manage;
    const opts = [`<option value="">Unassigned</option>`];
    if (canAssignOthers) {
      const assignables = detail?.assignable_members || [];
      assignables.forEach((u) => {
        opts.push(`<option value="${esc(u.id)}">${esc(formatUserOption(u, { includeEmail: false }))}</option>`);
      });
    } else if (state.user?.role === "member") {
      opts.push(`<option value="${esc(state.user.id)}">${esc(state.user.full_name)} (Assign to me)</option>`);
    }
    return opts.join("");
  };

  const renderLabelCheckboxes = (detail) => {
    const labels = detail?.labels || [];
    if (!labels.length) return `<span style="font-size:12px;color:var(--text-muted)">No labels defined</span>`;
    return labels
      .map(
        (l) => `
      <label class="row-gap" style="gap:5px;cursor:pointer;font-size:12px">
        <input type="checkbox" name="label_ids" value="${esc(l.id)}" />
        <span class="label-pill" style="background:${esc(l.color)}">${esc(l.name)}</span>
      </label>
    `
      )
      .join("");
  };

  openModal({
    title: "Create New Task",
    subtitle: "Tasks persist immediately to PostgreSQL and trigger assignee notifications.",
    bodyHtml: `
      <form id="create-task-form" class="form-stack">
        <div class="field">
          <label class="field-label" for="ct-project">Project</label>
          <select class="select" id="ct-project" name="project_id">
            ${projects
              .map(
                (p) =>
                  `<option value="${esc(p.id)}" ${p.id === initialProjId ? "selected" : ""}>[${esc(p.key)}] ${esc(p.name)}</option>`
              )
              .join("")}
          </select>
        </div>
        <div class="field">
          <label class="field-label" for="ct-title">Title</label>
          <input class="input" id="ct-title" name="title" placeholder="e.g. Implement Kanban column reordering" required />
        </div>
        <div class="field">
          <label class="field-label" for="ct-desc">Description</label>
          <textarea class="textarea" id="ct-desc" name="description" placeholder="Optional details, acceptance criteria, or links..."></textarea>
        </div>
        <div class="form-grid-3">
          <div class="field">
            <label class="field-label" for="ct-status">Status</label>
            <select class="select" id="ct-status" name="status">
              <option value="todo" ${defaultStatus === "todo" ? "selected" : ""}>To Do</option>
              <option value="in_progress" ${defaultStatus === "in_progress" ? "selected" : ""}>In Progress</option>
              <option value="in_review" ${defaultStatus === "in_review" ? "selected" : ""}>In Review</option>
              <option value="done" ${defaultStatus === "done" ? "selected" : ""}>Done</option>
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="ct-priority">Priority</label>
            <select class="select" id="ct-priority" name="priority">
              <option value="low">Low</option>
              <option value="medium" selected>Medium</option>
              <option value="high">High</option>
              <option value="urgent">Urgent</option>
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="ct-due">Due date</label>
            <input class="input" id="ct-due" name="due_date" type="date" />
          </div>
        </div>
        <div class="field">
          <label class="field-label" for="ct-assignee">Assignee</label>
          <select class="select" id="ct-assignee" name="assignee_id">${renderAssigneeOptions(projDetail)}</select>
        </div>
        <div class="field">
          <span class="field-label">Labels</span>
          <div class="row-gap" id="ct-labels-wrap">${renderLabelCheckboxes(projDetail)}</div>
        </div>
        <div class="form-actions">
          <button type="button" class="btn btn-outline" id="ct-cancel">Cancel</button>
          <button type="submit" class="btn btn-primary" id="ct-submit">Create Task</button>
        </div>
      </form>
    `,
    onMount: (dlg) => {
      const form = dlg.querySelector("#create-task-form");
      const projSelect = dlg.querySelector("#ct-project");
      const assigneeSelect = dlg.querySelector("#ct-assignee");
      const labelsWrap = dlg.querySelector("#ct-labels-wrap");

      dlg.querySelector("#ct-cancel").addEventListener("click", closeModal);
      projSelect.addEventListener("change", async () => {
        try {
          const d = (await api.getProject(projSelect.value)).data;
          assigneeSelect.innerHTML = renderAssigneeOptions(d);
          labelsWrap.innerHTML = renderLabelCheckboxes(d);
        } catch {
          // ignore
        }
      });

      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const title = form.title.value.trim();
        if (!title) return toast("Task title is required.", "error");
        const labelIds = [...form.querySelectorAll('input[name="label_ids"]:checked')].map((i) => i.value);
        const btn = dlg.querySelector("#ct-submit");
        btn.disabled = true;
        btn.textContent = "Creating...";
        try {
          await api.createTask({
            project_id: form.project_id.value,
            title,
            description: form.description.value.trim() || null,
            status: form.status.value,
            priority: form.priority.value,
            assignee_id: form.assignee_id.value || null,
            due_date: form.due_date.value ? new Date(`${form.due_date.value}T17:00:00Z`).toISOString() : null,
            label_ids: labelIds,
          });
          toast("Task created!", "success");
          closeModal();
          if (onCreated) onCreated();
          else if (state.rerenderCurrentPage) state.rerenderCurrentPage();
        } catch (err) {
          toast(err.message || "Could not create task.", "error");
          btn.disabled = false;
          btn.textContent = "Create Task";
        }
      });
    },
  });
}

/**
 * Full Task Detail, Edit, Claim, Delete & Comments Modal.
 */
export async function openTaskDetailModal(taskId, { onUpdated } = {}) {
  let task;
  let projDetail;
  try {
    task = (await api.getTask(taskId)).data;
    projDetail = (await api.getProject(task.project_id)).data;
  } catch (err) {
    toast(err.message || "Unable to load task details.", "error");
    return;
  }

  const uid = state.user?.id;
  const isExplicitPM = Boolean(projDetail.can_manage_tasks);
  const isAssignee = state.user?.role === "member" && task.assignee_id === uid;
  const canEdit = isExplicitPM || isAssignee;
  const canDelete = isExplicitPM;
  const needsClaim = state.user?.role === "member" && !isExplicitPM && task.assignee_id === null;

  const selectedLabels = new Set((task.labels || []).map((l) => l.id));
  const dueDateVal = task.due_date ? task.due_date.slice(0, 10) : "";

  const assigneeOpts = () => {
    const opts = [`<option value="">Unassigned</option>`];
    const assignables = projDetail.assignable_members || [];
    assignables.forEach((u) => {
      opts.push(
        `<option value="${esc(u.id)}" ${task.assignee_id === u.id ? "selected" : ""}>${esc(formatUserOption(u, { includeEmail: false }))}</option>`
      );
    });
    return opts.join("");
  };

  const renderComments = (comments) => {
    if (!comments || !comments.length) {
      return `<p style="font-size:12.5px;color:var(--text-muted);margin:6px 0">No comments yet. Start the discussion below.</p>`;
    }
    return comments
      .map((c) => {
        const canDelComment = c.user_id === uid || isExplicitPM || isAdmin();
        return `
          <div class="comment-box">
            <div class="row-between" style="margin-bottom:5px">
              <div class="row-gap" style="gap:7px">
                ${renderAvatar(c.author, "xs")}
                <strong style="font-size:12.5px">${esc(c.author?.full_name || "Deleted user")}</strong>
                <span style="font-size:11px;color:var(--text-muted)">${esc(formatRelative(c.created_at))}</span>
              </div>
              ${
                canDelComment
                  ? `<button type="button" class="btn btn-ghost btn-xs del-comment-btn" data-cid="${esc(c.id)}" title="Delete comment">${icon("trash", 13)}</button>`
                  : ""
              }
            </div>
            <div style="font-size:13px;white-space:pre-wrap">${esc(c.content)}</div>
          </div>
        `;
      })
      .join("");
  };

  const mainSectionHtml = canEdit
    ? `
      <form id="td-edit-form" class="form-stack">
        <div class="field">
          <label class="field-label" for="td-title">Title</label>
          <input class="input" id="td-title" name="title" value="${esc(task.title)}" required />
        </div>
        <div class="field">
          <label class="field-label" for="td-desc">Description</label>
          <textarea class="textarea" id="td-desc" name="description">${esc(task.description || "")}</textarea>
        </div>
        <div class="form-grid-3">
          <div class="field">
            <label class="field-label" for="td-status">Status</label>
            <select class="select" id="td-status" name="status">
              <option value="todo" ${task.status === "todo" ? "selected" : ""}>To Do</option>
              <option value="in_progress" ${task.status === "in_progress" ? "selected" : ""}>In Progress</option>
              <option value="in_review" ${task.status === "in_review" ? "selected" : ""}>In Review</option>
              <option value="done" ${task.status === "done" ? "selected" : ""}>Done</option>
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="td-priority">Priority</label>
            <select class="select" id="td-priority" name="priority">
              <option value="low" ${task.priority === "low" ? "selected" : ""}>Low</option>
              <option value="medium" ${task.priority === "medium" ? "selected" : ""}>Medium</option>
              <option value="high" ${task.priority === "high" ? "selected" : ""}>High</option>
              <option value="urgent" ${task.priority === "urgent" ? "selected" : ""}>Urgent</option>
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="td-due">Due date</label>
            <input class="input" id="td-due" name="due_date" type="date" value="${esc(dueDateVal)}" />
          </div>
        </div>
        ${
          isExplicitPM
            ? `
          <div class="field">
            <label class="field-label" for="td-assignee">Assignee (Project Members)</label>
            <select class="select" id="td-assignee" name="assignee_id">
              ${assigneeOpts()}
            </select>
          </div>
        `
            : ""
        }
        <div class="field">
          <span class="field-label">Labels</span>
          <div class="row-gap">
            ${(projDetail.labels || [])
              .map(
                (l) => `
              <label class="row-gap" style="gap:5px;cursor:pointer;font-size:12px">
                <input type="checkbox" name="label_ids" value="${esc(l.id)}" ${selectedLabels.has(l.id) ? "checked" : ""} />
                <span class="label-pill" style="background:${esc(l.color)}">${esc(l.name)}</span>
              </label>
            `
              )
              .join("")}
          </div>
        </div>

        <div class="row-between" style="padding-top:6px;border-top:1px solid var(--border)">
          <div>
            ${
              canDelete
                ? `<button type="button" class="btn btn-outline btn-sm" id="td-delete-btn" style="color:var(--danger)">${icon("trash", 14)} Delete Task</button>`
                : ""
            }
          </div>
          <div class="row-gap">
            <button type="button" class="btn btn-outline btn-sm" id="td-close">Close</button>
            <button type="submit" class="btn btn-primary btn-sm" id="td-save">Save Changes</button>
          </div>
        </div>
      </form>
    `
    : `
      <div class="stack-sm">
        <div class="row-gap" style="gap:8px">
          ${statusBadge(task.status)}
          ${priorityBadge(task.priority)}
          ${formatDueShort(task.due_date, task.is_overdue)}
        </div>
        <div class="row-gap" style="gap:8px;font-size:13px;color:var(--text-secondary)">
          <span>Assignee:</span>
          ${task.assignee ? `${renderAvatar(task.assignee, "xs")} <strong>${esc(task.assignee.full_name)}</strong>` : `<strong>Unassigned</strong>`}
        </div>
        ${
          task.labels?.length
            ? `<div class="row-gap" style="gap:5px">${task.labels.map((l) => `<span class="label-pill" style="background:${esc(l.color)}">${esc(l.name)}</span>`).join("")}</div>`
            : ""
        }
        <div style="padding:12px 14px;border-radius:10px;background:var(--surface-subtle);border:1px solid var(--border);font-size:13px;white-space:pre-wrap">
          ${esc(task.description || "No description provided.")}
        </div>
        <div class="form-actions">
          <button type="button" class="btn btn-outline btn-sm" id="td-close">Close</button>
        </div>
      </div>
    `;

  openModal({
    title: `[${task.project_key || "TASK"}] ${task.title}`,
    subtitle: `Created by ${task.creator?.full_name || "Unknown"} • ${formatRelative(task.created_at)}`,
    size: "modal-lg",
    bodyHtml: `
      ${
        needsClaim
          ? `
        <div class="row-between" style="padding:10px 13px;border-radius:10px;background:var(--primary-soft);margin-bottom:14px">
          <span style="font-size:12.5px;color:var(--primary-text)">This task is unassigned. Claim it to work on it and move it on the board.</span>
          <button type="button" class="btn btn-primary btn-sm" id="td-claim-btn">${icon("hand", 14)} Claim Task</button>
        </div>
      `
          : ""
      }
      ${mainSectionHtml}

      <div style="margin-top:20px;padding-top:16px;border-top:1px solid var(--border)">
        <h4 style="margin:0 0 10px;font-size:13.5px;font-weight:600">Comments (${(task.comments || []).length})</h4>
        <div class="stack-sm" id="td-comments-list">${renderComments(task.comments || [])}</div>
        <form id="td-comment-form" style="margin-top:12px;display:flex;gap:8px">
          <input class="input" name="content" placeholder="Write a comment..." required />
          <button type="submit" class="btn btn-primary btn-sm" id="td-comment-btn">Post</button>
        </form>
      </div>
    `,
    onMount: (dlg) => {
      dlg.querySelector("#td-close")?.addEventListener("click", closeModal);

      const refreshBoth = () => {
        if (onUpdated) onUpdated();
        else if (state.rerenderCurrentPage) state.rerenderCurrentPage();
      };

      dlg.querySelector("#td-claim-btn")?.addEventListener("click", async () => {
        try {
          await api.claimTask(task.id);
          toast("Task claimed! You can now edit and move it.", "success");
          refreshBoth();
          openTaskDetailModal(task.id, { onUpdated });
        } catch (err) {
          toast(err.message || "Could not claim task.", "error");
        }
      });

      dlg.querySelector("#td-delete-btn")?.addEventListener("click", () => {
        confirmDialog({
          title: "Delete task?",
          description: `Permanently delete "${task.title}"? Activity audit history will be retained.`,
          confirmLabel: "Delete Task",
          onConfirm: async () => {
            await api.deleteTask(task.id);
            toast("Task deleted.", "success");
            refreshBoth();
          },
        });
      });

      dlg.querySelector("#td-edit-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!canEdit) return;
        const form = e.target;
        const btn = dlg.querySelector("#td-save");
        btn.disabled = true;
        btn.textContent = "Saving...";
        try {
          const labelIds = [...form.querySelectorAll('input[name="label_ids"]:checked')].map((i) => i.value);
          const payload = {
            title: form.title.value.trim(),
            description: form.description.value.trim() || null,
            status: form.status.value,
            priority: form.priority.value,
            due_date: form.due_date.value ? new Date(`${form.due_date.value}T17:00:00Z`).toISOString() : null,
            label_ids: labelIds,
          };
          if (isExplicitPM && form.assignee_id) {
            payload.assignee_id = form.assignee_id.value || null;
          }
          await api.updateTask(task.id, payload);
          toast("Task updated!", "success");
          closeModal();
          refreshBoth();
        } catch (err) {
          toast(err.message || "Could not update task.", "error");
          btn.disabled = false;
          btn.textContent = "Save Changes";
        }
      });

      dlg.querySelector("#td-comment-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const input = e.target.content;
        const text = input.value.trim();
        if (!text) return;
        try {
          await api.addComment(task.id, text);
          input.value = "";
          toast("Comment posted.", "success");
          refreshBoth();
          openTaskDetailModal(task.id, { onUpdated });
        } catch (err) {
          toast(err.message || "Could not post comment.", "error");
        }
      });

      dlg.querySelectorAll(".del-comment-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await api.deleteComment(task.id, btn.dataset.cid);
            toast("Comment deleted.", "success");
            refreshBoth();
            openTaskDetailModal(task.id, { onUpdated });
          } catch (err) {
            toast(err.message || "Could not delete comment.", "error");
          }
        });
      });
    },
  });
}
