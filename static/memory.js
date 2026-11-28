/* ============================================================================
 * File: static/memory.js
 * Project: WorkPilot (AI Work Planner)
 * Purpose:
 *     Phase 4 Memory screen controller rendering running per-project summaries
 *     (decisions, open items, task rollups) with a "Copy context" button ready
 *     to paste into any AI chat, plus welcoming empty states for new users.
 * ========================================================================== */

(function initMemoryModule() {
  "use strict";

  let searchQuery = "";

  /**
   * Escape HTML special characters for safe DOM insertion.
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
   * Copy text to clipboard with execCommand fallback.
   *
   * @param {string} text
   * @returns {Promise<void>}
   */
  async function copyTextToClipboard(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      return;
    }
    const temp = document.createElement("textarea");
    temp.value = text;
    temp.style.position = "fixed";
    temp.style.opacity = "0";
    document.body.appendChild(temp);
    temp.select();
    document.execCommand("copy");
    document.body.removeChild(temp);
  }

  /**
   * Render per-project memory cards into #memory-grid-container.
   *
   * @param {Array<Object>} memories
   */
  function renderMemory(memories) {
    const container = document.getElementById("memory-grid-container");
    if (!container) {
      return;
    }

    const all = memories || [];
    if (all.length === 0) {
      container.innerHTML = `
        <div class="card-surface inbox-results-empty">
          <span class="material-symbols-outlined empty-icon">psychology</span>
          <p class="title-md">No project memory yet</p>
          <p class="body-sm text-muted">
            Paste something into Inbox or connect Gmail and Calendar. WorkPilot will maintain a running summary per project here.
          </p>
        </div>
      `;
      return;
    }

    const filtered = all.filter((item) => {
      if (!searchQuery) {
        return true;
      }
      const hay = `${item.project} ${item.summary} ${(item.key_decisions || []).join(" ")}`.toLowerCase();
      return hay.includes(searchQuery);
    });

    if (filtered.length === 0) {
      container.innerHTML = `
        <div class="card-surface inbox-results-empty">
          <p class="title-md">No matching project summaries</p>
          <p class="body-sm text-muted">Clear your search filter to view all projects.</p>
        </div>
      `;
      return;
    }

    container.innerHTML = filtered
      .map((mem) => {
        const counts = mem.task_counts || { todo: 0, done: 0, slipped: 0 };
        const decisionsHtml = (mem.key_decisions || []).map((d) => `<li>${escapeHtml(d)}</li>`).join("");
        const statusClass = counts.slipped > 0 ? "status-pill-warning" : "status-pill-success";

        return `
          <article class="card-surface memory-card" data-memory-id="${escapeHtml(mem.id)}">
            <div style="display: flex; flex-direction: column; gap: 12px;">
              <div class="memory-card-top">
                <div>
                  <div class="synthesis-title-row">
                    <h3 class="headline-md">${escapeHtml(mem.project)}</h3>
                    <span class="status-pill ${statusClass}">${escapeHtml(mem.status)}</span>
                  </div>
                  <p class="body-sm text-muted">${escapeHtml(mem.updated_at)}</p>
                </div>

                <button
                  type="button"
                  class="pill-btn pill-btn-outlined copy-context-btn"
                  data-memory-id="${escapeHtml(mem.id)}"
                >
                  <span class="material-symbols-outlined icon-sm">content_copy</span>
                  <span class="copy-btn-label">Copy context</span>
                </button>
              </div>

              <p class="memory-summary-text">${escapeHtml(mem.summary)}</p>

              ${
                decisionsHtml
                  ? `<div>
                      <span class="label-caps">Running Decisions &amp; Context</span>
                      <ul class="memory-decisions" style="margin-top: 6px;">${decisionsHtml}</ul>
                    </div>`
                  : ""
              }
            </div>

            <div class="memory-footer">
              <div class="memory-rollup-chips">
                <span class="task-badge badge-source-ai">${counts.todo} Open</span>
                <span class="task-badge badge-status-done">${counts.done} Done</span>
                ${counts.slipped > 0 ? `<span class="task-badge badge-status-slipped">${counts.slipped} Slipped</span>` : ""}
              </div>
              <span class="body-sm text-muted">${escapeHtml(mem.next_milestone || "")}</span>
            </div>
          </article>
        `;
      })
      .join("");
  }

  /**
   * Filter displayed memory cards from header search.
   *
   * @param {string} query
   */
  function setSearchQuery(query) {
    searchQuery = (query || "").trim().toLowerCase();
    renderMemory(window.WorkPilotApp.getState().memory);
  }

  /**
   * Bind Copy context and Copy All Summaries buttons.
   */
  function bindMemoryEvents() {
    document.getElementById("memory-grid-container").addEventListener("click", async (event) => {
      const btn = event.target.closest(".copy-context-btn");
      if (!btn) {
        return;
      }
      const memId = btn.getAttribute("data-memory-id");
      const record = (window.WorkPilotApp.getState().memory || []).find((m) => m.id === memId);
      if (!record) {
        return;
      }
      try {
        await copyTextToClipboard(record.copy_context || record.summary);
        const labelEl = btn.querySelector(".copy-btn-label");
        const orig = labelEl.textContent;
        labelEl.textContent = "Copied!";
        window.WorkPilotApp.showToast(`Copied "${record.project}" context for AI chat.`);
        setTimeout(() => {
          labelEl.textContent = orig;
        }, 1800);
      } catch (err) {
        window.WorkPilotApp.showToast(`Clipboard error: ${err.message}`);
      }
    });

    document.getElementById("memory-copy-all-btn").addEventListener("click", async () => {
      const memories = window.WorkPilotApp.getState().memory || [];
      if (!memories.length) {
        window.WorkPilotApp.showToast("No project summaries to copy yet.");
        return;
      }
      const combined = memories
        .map((m) => m.copy_context || `# ${m.project}\n${m.summary}`)
        .join("\n\n---\n\n");
      try {
        await copyTextToClipboard(combined);
        window.WorkPilotApp.showToast("Copied all project memory summaries.");
      } catch (err) {
        window.WorkPilotApp.showToast(`Clipboard error: ${err.message}`);
      }
    });
  }

  window.WorkPilotMemory = {
    renderMemory,
    setSearchQuery,
    bindMemoryEvents,
  };
})();
