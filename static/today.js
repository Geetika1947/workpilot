/* ============================================================================
 * File: static/today.js
 * Project: WorkPilot (AI Work Planner)
 * Purpose:
 *     Phase 2, 4 & 5 Today screen controller:
 *       - Renders the user's configured workday timeline (default 9 AM - 6 PM,
 *         updated dynamically from Profile & Settings)
 *       - Grey blocks for calendar meetings, blue blocks for focus sessions,
 *         dashed cards for breaks/buffers
 *       - Displays Overload Alert banner when open tasks exceed max focus hours
 *       - Provides "Re-plan Today" and optional "Sync Calendar" (read-only).
 * ========================================================================== */

(function initTodayModule() {
  "use strict";

  /**
   * Escape HTML characters for safe rendering.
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
   * Convert 24-hour 'HH:MM' into 12-hour 'H:MM AM/PM'.
   *
   * @param {string} hhmm
   * @returns {string}
   */
  function format12Hour(hhmm) {
    if (!hhmm || !hhmm.includes(":")) {
      return hhmm || "";
    }
    const parts = hhmm.split(":");
    const hour24 = parseInt(parts[0], 10);
    const mins = parts[1];
    const suffix = hour24 >= 12 ? "PM" : "AM";
    const hour12 = hour24 % 12 === 0 ? 12 : hour24 % 12;
    return `${hour12}:${mins} ${suffix}`;
  }

  /**
   * Render DailyPlan blocks, configured work hours, and overload alert.
   *
   * @param {Object} plan - DailyPlan payload.
   */
  function renderToday(plan) {
    if (!plan) {
      return;
    }

    const workStart12 = format12Hour(plan.work_start || "09:00");
    const workEnd12 = format12Hour(plan.work_end || "18:00");
    const heading = document.getElementById("today-heading");
    const dateSubtitle = document.getElementById("today-date-subtitle");
    const summaryPill = document.getElementById("today-summary-pill");
    const windowLabel = document.getElementById("today-window-label");
    const overloadEl = document.getElementById("today-overload-banner");
    const container = document.getElementById("today-timeline-container");

    if (heading) {
      heading.textContent = `Today's Schedule (${workStart12} – ${workEnd12})`;
    }
    if (dateSubtitle) {
      dateSubtitle.textContent = `${plan.date} • ${plan.timezone || "Asia/Kolkata"}`;
    }
    if (summaryPill) {
      summaryPill.textContent = plan.summary || "";
    }
    if (windowLabel) {
      windowLabel.textContent = `Synchronized Timeline • ${workStart12} – ${workEnd12} (Max ${plan.max_focus_hours || 5}h focus)`;
    }

    if (overloadEl) {
      if (plan.overload_warning) {
        overloadEl.innerHTML = `<span class="material-symbols-outlined icon-sm">warning</span><span>${escapeHtml(plan.overload_warning)}</span>`;
        overloadEl.classList.remove("hidden");
      } else {
        overloadEl.classList.add("hidden");
      }
    }

    if (!container) {
      return;
    }

    const blocks = plan.blocks || [];
    const hasWork = blocks.some((b) => b.block_type === "meeting" || b.block_type === "focus");
    if (!hasWork) {
      container.innerHTML = `
        <div class="inbox-results-empty">
          <span class="material-symbols-outlined empty-icon">calendar_today</span>
          <p class="title-md">Your ${escapeHtml(workStart12)} – ${escapeHtml(workEnd12)} day is wide open</p>
          <p class="body-sm text-muted">
            Paste something into Inbox, upload an <code>.ics</code> calendar file, or connect Gmail and Calendar in Settings.
          </p>
        </div>
      `;
      return;
    }

    const rowsHtml = blocks
      .map((block) => {
        const start12 = format12Hour(block.start_time);
        const end12 = format12Hour(block.end_time);
        const rangeLabel = `${start12} – ${end12} (${block.duration_minutes}m)`;

        if (block.block_type === "meeting") {
          return `
            <div class="timeline-row">
              <div class="timeline-time-col">${escapeHtml(start12)}</div>
              <div class="timeline-block timeline-block-meeting">
                <div class="timeline-block-header">
                  <div class="timeline-block-title">
                    <span class="material-symbols-outlined icon-sm">videocam</span>
                    <span>${escapeHtml(block.title)}</span>
                  </div>
                  <span class="status-pill status-pill-neutral">${escapeHtml(block.badge || "Meeting")}</span>
                </div>
                <div class="timeline-block-meta">
                  <span>${escapeHtml(rangeLabel)}</span>
                  <span>${escapeHtml(block.subtitle || "Scheduled meeting")}</span>
                </div>
              </div>
            </div>
          `;
        }

        if (block.block_type === "focus") {
          return `
            <div class="timeline-row">
              <div class="timeline-time-col">${escapeHtml(start12)}</div>
              <div class="timeline-block timeline-block-focus">
                <div class="timeline-block-header">
                  <div class="timeline-block-title">
                    <span class="material-symbols-outlined icon-sm">bolt</span>
                    <span>${escapeHtml(block.title)}</span>
                  </div>
                  <span class="task-badge badge-source-ai">${escapeHtml(block.badge || "Focus Block")}</span>
                </div>
                <p class="body-sm text-muted">${escapeHtml(block.subtitle || "")}</p>
                <div class="timeline-block-meta">
                  <strong class="text-primary">${escapeHtml(rangeLabel)}</strong>
                  ${block.task_id ? `<span class="label-caps">${escapeHtml(block.task_id)}</span>` : ""}
                </div>
              </div>
            </div>
          `;
        }

        return `
          <div class="timeline-row">
            <div class="timeline-time-col">${escapeHtml(start12)}</div>
            <div class="timeline-block timeline-block-buffer">
              <div class="timeline-block-header">
                <div class="timeline-block-title text-muted">
                  <span class="material-symbols-outlined icon-sm text-secondary">self_improvement</span>
                  <span>${escapeHtml(block.title)}</span>
                </div>
                <span class="body-sm text-muted">${escapeHtml(block.badge || "Buffer")}</span>
              </div>
              <div class="timeline-block-meta">
                <span>${escapeHtml(rangeLabel)}</span>
                <span>${escapeHtml(block.subtitle || "")}</span>
              </div>
            </div>
          </div>
        `;
      })
      .join("");

    container.innerHTML = `
      ${rowsHtml}
      <div class="timeline-end-marker">
        <div class="timeline-time-col">${escapeHtml(workEnd12)}</div>
        <div class="timeline-end-line"></div>
        <span class="label-caps">End of Workday</span>
      </div>
    `;
  }

  /**
   * Call POST /api/today/replan and update the Today timeline.
   *
   * @param {boolean} [navigateToToday=false]
   */
  async function triggerReplan(navigateToToday) {
    const btn = document.getElementById("today-replan-btn");
    const icon = document.getElementById("today-replan-icon");
    const label = document.getElementById("today-replan-label");

    if (btn) btn.disabled = true;
    if (icon) {
      icon.classList.add("spin");
      icon.textContent = "sync";
    }
    if (label) label.textContent = "Re-planning...";

    try {
      const response = await window.WorkPilotAPI.replanToday();
      window.WorkPilotApp.updateTodayPlan(response.today);
      if (navigateToToday) {
        window.WorkPilotApp.switchScreen("today");
      }
      window.WorkPilotApp.showToast("Schedule re-planned around your meetings and focus settings.");
    } catch (err) {
      window.WorkPilotApp.showToast(`Re-plan failed: ${err.message}`);
    } finally {
      if (btn) btn.disabled = false;
      if (icon) {
        icon.classList.remove("spin");
        icon.textContent = "auto_fix_high";
      }
      if (label) label.textContent = "Re-plan Today";
    }
  }

  /**
   * Bind Re-plan and Sync Google Calendar buttons.
   */
  function bindTodayEvents() {
    document.getElementById("today-replan-btn").addEventListener("click", () => triggerReplan(false));

    document.getElementById("today-sync-cal-btn").addEventListener("click", async () => {
      const state = window.WorkPilotApp.getState();
      if (state.is_demo) {
        window.WorkPilotApp.showToast("Sign in with a real account to sync Google Calendar, or upload an .ics file in Inbox.");
        return;
      }
      const calEnabled =
        state.settings &&
        state.settings.connected_sources &&
        state.settings.connected_sources.google_calendar &&
        state.settings.connected_sources.google_calendar.enabled;
      let token = window.WorkPilotAuth.getCachedGoogleToken("calendar");
      if (!token) {
        if (!calEnabled) {
          window.WorkPilotApp.showToast("Google Calendar is not connected. Enable it in Settings or upload an .ics file in Inbox.");
          return;
        }
        try {
          token = await window.WorkPilotAuth.requestGoogleScopeToken("calendar");
        } catch (err) {
          window.WorkPilotApp.showToast(err.message);
          return;
        }
      }
      try {
        const res = await window.WorkPilotAPI.syncGoogleCalendar(token);
        window.WorkPilotApp.updateTodayPlan(res.today);
        window.WorkPilotApp.showToast(`Loaded ${res.synced_count} event(s) from Google Calendar.`);
      } catch (err) {
        window.WorkPilotApp.showToast(err.message);
      }
    });
  }

  window.WorkPilotToday = {
    renderToday,
    triggerReplan,
    bindTodayEvents,
  };
})();
