/* ============================================================================
 * File: static/tasks.js
 * Project: WorkPilot (AI Work Planner)
 * Purpose:
 *     Phase 4 & 5 Tasks screen controller:
 *       - Displays tasks with title, deadline, priority badge, source, project,
 *         estimated minutes, Done and Slipped buttons, plus optional "Push to
 *         Google Tasks" button.
 *       - Marking a task Slipped automatically refreshes Today's schedule
 *         returned by backend planner.replan().
 *       - Displays welcoming empty-state guidance for new logged-in users.
 * ========================================================================== */

(function initTasksModule() {
  "use strict";

  const PRIORITY_ORDER = { high: 0, medium: 1, low: 2 };
  const STATUS_ORDER = { todo: 0, slipped: 1, done: 2 };

  let currentFilter = "all";
  let searchQuery = "";

  /**
   * Escape raw text before template interpolation.
   *
   * @param {string} value
   * @returns {string}
   */
  function escapeHtml(value) {
    const div = document.createElement("div");
    div.textContent = value == null ? "" : String(value);
    return div.innerHTML;
  }

  /**
   * Return Material icon name for a task source.
   *
   * @param {string} source
   * @returns {string}
   */
  function getSourceIcon(source) {
    if (source === "Email") {
      return "mail";
    }
    if (source === "Meeting notes") {
      return "groups";
    }
    return "smart_toy";
  }

  /**
   * Format priority tier into user-facing badge text.
   *
   * @param {string} priority
   * @returns {string}
   */
  function formatPriorityLabel(priority) {
    if (priority === "high") {
      return "High Priority";
    }
    if (priority === "low") {
      return "Low Priority";
    }
    return "Medium Priority";
  }

  /**
   * Check whether a task matches the active filter chip & search query.
   *
   * @param {Object} task
   * @returns {boolean}
   */
  function matchesFilter(task) {
    if (currentFilter === "high" && task.priority !== "high") {
      return false;
    }
    if (currentFilter === "done" && task.status !== "done") {
      return false;
    }
    if (currentFilter === "slipped" && task.status !== "slipped") {
      return false;
    }
    if (
      (currentFilter === "AI chat" ||
        currentFilter === "Email" ||
        currentFilter === "Meeting notes") &&
      task.source !== currentFilter
    ) {
      return false;
    }
    if (searchQuery) {
      const hay = `${task.title} ${task.project} ${task.source} ${task.deadline}`.toLowerCase();
      if (!hay.includes(searchQuery)) {
        return false;
      }
    }
    return true;
  }

  /**
   * Update filter chip counts and header progress summary.
   *
   * @param {Array<Object>} tasks
   */
  function updateTaskCounts(tasks) {
    const counts = {
      all: tasks.length,
      high: tasks.filter((t) => t.priority === "high" && t.status === "todo").length,
      "AI chat": tasks.filter((t) => t.source === "AI chat").length,
      Email: tasks.filter((t) => t.source === "Email").length,
      "Meeting notes": tasks.filter((t) => t.source === "Meeting notes").length,
      done: tasks.filter((t) => t.status === "done").length,
      slipped: tasks.filter((t) => t.status === "slipped").length,
    };
    Object.keys(counts).forEach((key) => {
      const el = document.querySelector(`[data-count-for="${CSS.escape(key)}"]`);
      if (el) {
        el.textContent = String(counts[key]);
      }
    });
    const todoCount = tasks.filter((t) => t.status === "todo").length;
    const progressPill = document.getElementById("tasks-progress-pill");
    if (progressPill) {
      progressPill.textContent = `${todoCount} active • ${counts.done} done`;
    }
  }

  /**
   * Render filtered tasks or the new-user empty guidance state.
   *
   * @param {Array<Object>} tasks
   */
  function renderTasks(tasks) {
    const allTasks = tasks || [];
    updateTaskCounts(allTasks);
    const container = document.getElementById("tasks-list-container");
    if (!container) {
      return;
    }

    if (allTasks.length === 0) {
      container.innerHTML = `
        <div class="card-surface inbox-results-empty">
          <span class="material-symbols-outlined empty-icon">inbox</span>
          <p class="title-md">Your task list is empty</p>
          <p class="body-sm text-muted">
            Paste something into Inbox or connect Gmail and Calendar in Settings to get started.
          </p>
          <div class="task-btn-group" style="margin-top: 8px;">
            <button type="button" class="pill-btn pill-btn-primary" id="empty-go-inbox-btn">Open Inbox</button>
            <button type="button" class="pill-btn pill-btn-outlined" id="empty-open-settings-btn">Connect Sources</button>
          </div>
        </div>
      `;
      document.getElementById("empty-go-inbox-btn").addEventListener("click", () => {
        window.WorkPilotApp.switchScreen("inbox");
      });
      document.getElementById("empty-open-settings-btn").addEventListener("click", () => {
        window.WorkPilotSettings.openDrawer();
      });
      return;
    }

    const sorted = [...allTasks]
      .filter(matchesFilter)
      .sort((a, b) => {
        const sDiff = (STATUS_ORDER[a.status] ?? 0) - (STATUS_ORDER[b.status] ?? 0);
        if (sDiff !== 0) {
          return sDiff;
        }
        return (PRIORITY_ORDER[a.priority] ?? 1) - (PRIORITY_ORDER[b.priority] ?? 1);
      });

    if (sorted.length === 0) {
      container.innerHTML = `
        <div class="card-surface inbox-results-empty">
          <span class="material-symbols-outlined empty-icon">filter_alt_off</span>
          <p class="title-md">No tasks match this filter</p>
          <p class="body-sm text-muted">Switch filter chips above or clear your search query.</p>
        </div>
      `;
      return;
    }

    container.innerHTML = sorted
      .map((task) => {
        const isDone = task.status === "done";
        const isSlipped = task.status === "slipped";
        const urgentDeadline =
          task.status === "todo" && /yesterday|overdue|11:30 am/i.test(task.deadline || "");
        const sourceBadgeClass = task.source === "AI chat" ? "badge-source-ai" : "badge-source";
        const statusBanner = isDone
          ? `<span class="task-badge badge-status-done"><span class="material-symbols-outlined icon-xs">task_alt</span>Done</span>`
          : isSlipped
          ? `<span class="task-badge badge-status-slipped"><span class="material-symbols-outlined icon-xs">history</span>Slipped</span>`
          : "";

        return `
          <article class="card-surface task-card status-${escapeHtml(task.status)}" data-task-id="${escapeHtml(task.id)}">
            <div class="task-card-top">
              <div class="task-main-info">
                <h3 class="task-title ${isDone || isSlipped ? "struck" : ""}">${escapeHtml(task.title)}</h3>
                <div class="task-badges-row">
                  ${statusBanner}
                  <span class="task-badge badge-priority-${escapeHtml(task.priority)}">${escapeHtml(formatPriorityLabel(task.priority))}</span>
                  <span class="task-deadline ${urgentDeadline ? "urgent" : ""}">
                    <span class="material-symbols-outlined icon-xs">${urgentDeadline ? "alarm" : "schedule"}</span>
                    ${escapeHtml(task.deadline)}
                  </span>
                  <span class="task-badge ${sourceBadgeClass}">
                    <span class="material-symbols-outlined icon-xs">${getSourceIcon(task.source)}</span>
                    ${escapeHtml(task.source)}
                  </span>
                  <span class="task-badge badge-source">
                    <span class="material-symbols-outlined icon-xs">timelapse</span>
                    ${escapeHtml(task.estimated_minutes)}m
                  </span>
                </div>
              </div>
              <span class="task-project-tag">${escapeHtml(task.project)}</span>
            </div>

            <div class="task-actions-row">
              <div class="task-btn-group">
                <button
                  type="button"
                  class="task-action-btn done-btn ${isDone ? "active" : ""}"
                  data-action="done"
                  data-task-id="${escapeHtml(task.id)}"
                  data-current-status="${escapeHtml(task.status)}"
                >
                  <span class="material-symbols-outlined icon-xs">check_circle</span>
                  <span>${isDone ? "Done (Undo)" : "Done"}</span>
                </button>
                <button
                  type="button"
                  class="task-action-btn slipped-btn ${isSlipped ? "active" : ""}"
                  data-action="slipped"
                  data-task-id="${escapeHtml(task.id)}"
                  data-current-status="${escapeHtml(task.status)}"
                >
                  <span class="material-symbols-outlined icon-xs">update</span>
                  <span>${isSlipped ? "Slipped (Reopen)" : "Slipped"}</span>
                </button>
                <button
                  type="button"
                  class="task-action-btn gtasks-btn"
                  data-push-gtasks="${escapeHtml(task.id)}"
                >
                  <span class="material-symbols-outlined icon-xs">add_task</span>
                  <span>${task.google_task_id ? "Synced to Google Tasks" : "Push to Google Tasks"}</span>
                </button>
              </div>
              <span class="body-sm text-muted">ID: ${escapeHtml(task.id)}</span>
            </div>
          </article>
        `;
      })
      .join("");
  }

  /**
   * Apply global search query to Tasks list.
   *
   * @param {string} query
   */
  function setSearchQuery(query) {
    searchQuery = (query || "").trim().toLowerCase();
    renderTasks(window.WorkPilotApp.getState().tasks);
  }

  /**
   * Bind event handlers for filters, quick-add, Done, Slipped, and Push to Google Tasks.
   */
  function bindTaskEvents() {
    document.querySelectorAll("#task-filter-group .filter-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        document.querySelectorAll("#task-filter-group .filter-chip").forEach((c) => c.classList.remove("active"));
        chip.classList.add("active");
        currentFilter = chip.getAttribute("data-filter") || "all";
        renderTasks(window.WorkPilotApp.getState().tasks);
      });
    });

    document.getElementById("tasks-go-inbox-btn").addEventListener("click", () => {
      window.WorkPilotApp.switchScreen("inbox");
    });

    document.getElementById("tasks-replan-btn").addEventListener("click", async () => {
      await window.WorkPilotToday.triggerReplan(true);
    });

    document.getElementById("quick-add-task-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const titleInput = document.getElementById("quick-task-title");
      const projectInput = document.getElementById("quick-task-project");
      const priorityInput = document.getElementById("quick-task-priority");
      const sourceInput = document.getElementById("quick-task-source");
      const deadlineInput = document.getElementById("quick-task-deadline");
      const title = titleInput.value.trim();
      if (!title) {
        return;
      }
      try {
        const res = await window.WorkPilotAPI.createTask({
          title,
          project: projectInput.value.trim() || "General",
          priority: priorityInput.value || null,
          source: sourceInput.value,
          deadline: deadlineInput.value.trim() || "Today, 5:00 PM",
          estimated_minutes: null,
        });
        titleInput.value = "";
        projectInput.value = "";
        window.WorkPilotApp.insertCreatedTask(res.task, res.today, res.memory);
        window.WorkPilotApp.showToast(`Added "${res.task.title}" (${res.task.priority}, ${res.task.estimated_minutes}m).`);
      } catch (err) {
        window.WorkPilotApp.showToast(`Could not add task: ${err.message}`);
      }
    });

    document.getElementById("tasks-list-container").addEventListener("click", async (event) => {
      const pushBtn = event.target.closest("[data-push-gtasks]");
      if (pushBtn) {
        const taskId = pushBtn.getAttribute("data-push-gtasks");
        const state = window.WorkPilotApp.getState();
        if (state.is_demo) {
          window.WorkPilotApp.showToast("Sign in with a real account to push tasks to Google Tasks.");
          return;
        }
        const gtasksEnabled =
          state.settings &&
          state.settings.connected_sources &&
          state.settings.connected_sources.google_tasks &&
          state.settings.connected_sources.google_tasks.enabled;
        let token = window.WorkPilotAuth.getCachedGoogleToken("tasks");
        if (!token) {
          if (!gtasksEnabled) {
            window.WorkPilotApp.showToast("Enable Google Tasks in Settings first to push tasks.");
            return;
          }
          try {
            token = await window.WorkPilotAuth.requestGoogleScopeToken("tasks");
          } catch (err) {
            window.WorkPilotApp.showToast(err.message);
            return;
          }
        }
        pushBtn.disabled = true;
        try {
          const res = await window.WorkPilotAPI.pushToGoogleTasks(token, taskId);
          window.WorkPilotApp.updateSingleTask(res.task, null, null);
          window.WorkPilotApp.showToast("Pushed task to Google Tasks.");
        } catch (err) {
          window.WorkPilotApp.showToast(err.message);
        } finally {
          pushBtn.disabled = false;
        }
        return;
      }

      const btn = event.target.closest("button[data-action]");
      if (!btn) {
        return;
      }
      const taskId = btn.getAttribute("data-task-id");
      const action = btn.getAttribute("data-action");
      const current = btn.getAttribute("data-current-status");
      const nextStatus = current === action ? "todo" : action;

      btn.disabled = true;
      try {
        const res = await window.WorkPilotAPI.updateTaskStatus(taskId, nextStatus);
        window.WorkPilotApp.updateSingleTask(res.task, res.memory, res.today);
        const msg =
          nextStatus === "done"
            ? "Marked task Done."
            : nextStatus === "slipped"
            ? "Marked Slipped — Today's schedule was automatically re-planned."
            : "Reopened task to Todo.";
        window.WorkPilotApp.showToast(msg);
      } catch (err) {
        window.WorkPilotApp.showToast(`Status update failed: ${err.message}`);
      } finally {
        btn.disabled = false;
      }
    });
  }

  window.WorkPilotTasks = {
    renderTasks,
    setSearchQuery,
    bindTaskEvents,
  };
})();
