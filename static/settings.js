/* ============================================================================
 * File: static/settings.js
 * Project: WorkPilot (AI Work Planner)
 * Purpose:
 *     Phase 2 & Phase 5 controller for the Profile & Settings drawer:
 *       - Displays and saves display name, email (read-only if from Google),
 *         photo, timezone (default Asia/Kolkata), work hours start/end, focus
 *         block length, break length, max focus hours/day, default task
 *         priority, overload alert on/off, theme light/dark, and Connected
 *         sources (Google Calendar, Gmail, Google Tasks, AI chats).
 *       - Triggers incremental minimal-scope Google OAuth when toggling a
 *         Google source ON.
 *       - Handles "Log out" and 2-step "Delete my WorkPilot data".
 * ========================================================================== */

(function initSettingsModule() {
  "use strict";

  /**
   * Apply light or dark theme to the document root immediately.
   *
   * @param {"light"|"dark"} theme - Theme name.
   */
  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme === "dark" ? "dark" : "light");
  }

  /**
   * Open the Profile & Settings slide-over drawer populated with current state.
   */
  function openDrawer() {
    populateForm();
    document.getElementById("settings-backdrop").classList.remove("hidden");
    document.getElementById("settings-drawer").classList.remove("hidden");
    document.getElementById("delete-step-1").classList.remove("hidden");
    document.getElementById("delete-step-2").classList.add("hidden");
  }

  /**
   * Close the Profile & Settings slide-over drawer.
   */
  function closeDrawer() {
    document.getElementById("settings-backdrop").classList.add("hidden");
    document.getElementById("settings-drawer").classList.add("hidden");
  }

  /**
   * Populate all Profile & Settings form inputs from app state.
   */
  function populateForm() {
    const state = window.WorkPilotApp.getState();
    const profile = state.profile || {};
    const settings = state.settings || {};
    const sources = settings.connected_sources || {};

    document.getElementById("set-display-name").value = profile.display_name || "";
    const emailEl = document.getElementById("set-email");
    emailEl.value = profile.email || "";
    emailEl.readOnly = Boolean(profile.email_readonly);
    document.getElementById("set-email-lock").textContent = profile.email_readonly
      ? "(read-only from Google)"
      : "";

    document.getElementById("set-photo-url").value = profile.photo_url || "";
    document.getElementById("set-timezone").value = settings.timezone || "Asia/Kolkata";
    document.getElementById("set-work-start").value = settings.work_start || "09:00";
    document.getElementById("set-work-end").value = settings.work_end || "18:00";
    document.getElementById("set-focus-len").value = String(settings.focus_block_minutes || 60);
    document.getElementById("set-break-len").value = String(settings.break_minutes ?? 15);
    document.getElementById("set-max-focus").value = String(settings.max_focus_hours || 5);
    document.getElementById("set-default-priority").value = settings.default_task_priority || "medium";
    document.getElementById("set-overload-alert").checked = settings.overload_alert !== false;
    document.getElementById("set-theme").value = settings.theme || "light";

    const cal = sources.google_calendar || {};
    const gmail = sources.gmail || {};
    const gtasks = sources.google_tasks || {};
    const ai = sources.ai_chats || { enabled: true, status: "Ready (Paste / Upload)" };

    document.getElementById("toggle-google-calendar").checked = Boolean(cal.enabled);
    document.getElementById("src-status-calendar").textContent = cal.status || "Not connected";
    document.getElementById("toggle-gmail").checked = Boolean(gmail.enabled);
    document.getElementById("src-status-gmail").textContent = gmail.status || "Not connected";
    document.getElementById("toggle-google-tasks").checked = Boolean(gtasks.enabled);
    document.getElementById("src-status-tasks").textContent = gtasks.status || "Not connected";
    document.getElementById("toggle-ai-chats").checked = ai.enabled !== false;
    document.getElementById("src-status-ai").textContent = ai.status || "Ready (Paste / Upload)";
  }

  /**
   * Handle toggling a Google source ON by requesting only its minimal OAuth scope.
   *
   * @param {"calendar"|"gmail"|"tasks"} sourceKey
   * @param {HTMLInputElement} checkboxEl
   * @param {HTMLElement} statusEl
   */
  async function handleGoogleSourceToggle(sourceKey, checkboxEl, statusEl) {
    if (!checkboxEl.checked) {
      statusEl.textContent = "Disconnected";
      return;
    }
    const state = window.WorkPilotApp.getState();
    if (state.is_demo) {
      checkboxEl.checked = false;
      statusEl.textContent = "Sign in to connect Google sources";
      window.WorkPilotApp.showToast("Sign in with a real account to connect Google sources.");
      return;
    }
    statusEl.textContent = "Requesting minimal Google permission...";
    try {
      const token = await window.WorkPilotAuth.requestGoogleScopeToken(sourceKey);
      statusEl.textContent = "Connected (minimal scope granted)";
      if (sourceKey === "calendar") {
        const res = await window.WorkPilotAPI.syncGoogleCalendar(token);
        window.WorkPilotApp.updateTodayPlan(res.today);
        statusEl.textContent = `Connected (${res.synced_count} events today)`;
        window.WorkPilotApp.showToast(`Synced ${res.synced_count} Google Calendar event(s).`);
      } else {
        window.WorkPilotApp.showToast(`Connected ${sourceKey} with minimal scope.`);
      }
    } catch (err) {
      checkboxEl.checked = false;
      statusEl.textContent = `Unavailable: ${err.message}`;
      window.WorkPilotApp.showToast(err.message);
    }
  }

  /**
   * Bind event handlers for opening/closing Settings, saving, theme switching,
   * Google source toggles, Log out, and 2-step Delete my WorkPilot data.
   */
  function bindSettingsEvents() {
    document.getElementById("profile-open-btn").addEventListener("click", openDrawer);
    document.getElementById("settings-close-btn").addEventListener("click", closeDrawer);
    document.getElementById("settings-backdrop").addEventListener("click", closeDrawer);

    document.getElementById("set-theme").addEventListener("change", (event) => {
      applyTheme(event.target.value);
    });

    document.getElementById("toggle-google-calendar").addEventListener("change", (e) => {
      handleGoogleSourceToggle("calendar", e.target, document.getElementById("src-status-calendar"));
    });
    document.getElementById("toggle-gmail").addEventListener("change", (e) => {
      handleGoogleSourceToggle("gmail", e.target, document.getElementById("src-status-gmail"));
    });
    document.getElementById("toggle-google-tasks").addEventListener("change", (e) => {
      handleGoogleSourceToggle("tasks", e.target, document.getElementById("src-status-tasks"));
    });

    document.getElementById("settings-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const saveBtn = document.getElementById("settings-save-btn");
      saveBtn.disabled = true;
      try {
        const payload = {
          display_name: document.getElementById("set-display-name").value.trim(),
          email: document.getElementById("set-email").value.trim(),
          photo_url: document.getElementById("set-photo-url").value.trim(),
          settings: {
            timezone: document.getElementById("set-timezone").value.trim() || "Asia/Kolkata",
            work_start: document.getElementById("set-work-start").value || "09:00",
            work_end: document.getElementById("set-work-end").value || "18:00",
            focus_block_minutes: parseInt(document.getElementById("set-focus-len").value, 10) || 60,
            break_minutes: parseInt(document.getElementById("set-break-len").value, 10) || 0,
            max_focus_hours: parseFloat(document.getElementById("set-max-focus").value) || 5.0,
            default_task_priority: document.getElementById("set-default-priority").value || "medium",
            overload_alert: document.getElementById("set-overload-alert").checked,
            theme: document.getElementById("set-theme").value || "light",
            connected_sources: {
              google_calendar: {
                enabled: document.getElementById("toggle-google-calendar").checked,
                status: document.getElementById("src-status-calendar").textContent,
                note: "",
              },
              gmail: {
                enabled: document.getElementById("toggle-gmail").checked,
                status: document.getElementById("src-status-gmail").textContent,
                note: "",
              },
              google_tasks: {
                enabled: document.getElementById("toggle-google-tasks").checked,
                status: document.getElementById("src-status-tasks").textContent,
                note: "",
              },
              ai_chats: {
                enabled: document.getElementById("toggle-ai-chats").checked,
                status: document.getElementById("toggle-ai-chats").checked
                  ? "Ready (Paste / Upload)"
                  : "Disabled",
                note: "",
              },
            },
          },
        };
        const res = await window.WorkPilotAPI.updateProfileSettings(payload);
        applyTheme(res.settings.theme);
        window.WorkPilotApp.applyProfileSettingsUpdate(res.profile, res.settings, res.today);
        closeDrawer();
        window.WorkPilotApp.showToast("Settings saved and Today's schedule updated.");
      } catch (err) {
        window.WorkPilotApp.showToast(`Could not save settings: ${err.message}`);
      } finally {
        saveBtn.disabled = false;
      }
    });

    document.getElementById("btn-logout").addEventListener("click", async () => {
      closeDrawer();
      await window.WorkPilotApp.logout();
    });

    document.getElementById("btn-delete-init").addEventListener("click", () => {
      document.getElementById("delete-step-1").classList.add("hidden");
      document.getElementById("delete-step-2").classList.remove("hidden");
    });

    document.getElementById("btn-delete-cancel").addEventListener("click", () => {
      document.getElementById("delete-step-2").classList.add("hidden");
      document.getElementById("delete-step-1").classList.remove("hidden");
    });

    document.getElementById("btn-delete-confirm").addEventListener("click", async () => {
      try {
        await window.WorkPilotAPI.deleteUserData();
        closeDrawer();
        await window.WorkPilotApp.logout();
        window.WorkPilotApp.showToast("Your WorkPilot data was deleted.");
      } catch (err) {
        window.WorkPilotApp.showToast(`Delete failed: ${err.message}`);
      }
    });
  }

  window.WorkPilotSettings = {
    applyTheme,
    openDrawer,
    closeDrawer,
    bindSettingsEvents,
  };
})();
