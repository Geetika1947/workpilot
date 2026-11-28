/* ============================================================================
 * File: static/api.js
 * Project: WorkPilot (AI Work Planner)
 * Purpose:
 *     Centralized authenticated fetch client for all FastAPI /api/... routes.
 *     Automatically attaches 'Authorization: Bearer <token>' from WorkPilotAuth
 *     on every protected API call so Firebase ID tokens, local session tokens,
 *     and demo tokens are verified consistently on the backend.
 * ========================================================================== */

(function initApiModule() {
  "use strict";

  /**
   * Perform a JSON HTTP request against a backend /api/... endpoint.
   *
   * @param {string} url - Relative API path.
   * @param {RequestInit} [options] - Optional fetch init options.
   * @param {boolean} [includeAuth=true] - Attach Bearer token when true.
   * @returns {Promise<any>} Parsed JSON response body.
   */
  async function requestJson(url, options, includeAuth) {
    const headers = Object.assign(
      { "Content-Type": "application/json" },
      (options && options.headers) || {}
    );
    if (includeAuth !== false && window.WorkPilotAuth) {
      const token = await window.WorkPilotAuth.getActiveBearerToken();
      if (token) {
        headers.Authorization = `Bearer ${token}`;
      }
    }
    const response = await fetch(url, Object.assign({}, options || {}, { headers }));
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = data && data.detail ? data.detail : `HTTP ${response.status}`;
      throw new Error(detail);
    }
    return data;
  }

  /** Fetch public Firebase Web config & Google OAuth scopes (no auth needed). */
  async function fetchPublicConfig() {
    return requestJson("/api/config", { method: "GET" }, false);
  }

  /** Sign in with fallback Local Profile (name + email). */
  async function loginLocalProfile(displayName, email) {
    return requestJson(
      "/api/auth/local",
      {
        method: "POST",
        body: JSON.stringify({ display_name: displayName, email }),
      },
      false
    );
  }

  /** Load full authenticated per-user bootstrap payload. */
  async function fetchBootstrap() {
    return requestJson("/api/bootstrap", { method: "GET" });
  }

  /** Reset ephemeral demo mutations back to data/demo/. */
  async function resetDemo() {
    return requestJson("/api/demo/reset", { method: "POST" });
  }

  /** Save edited Profile and Settings (Phase 2). */
  async function updateProfileSettings(payload) {
    return requestJson("/api/profile", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }

  /** Permanently delete the authenticated user's WorkPilot data. */
  async function deleteUserData() {
    return requestJson("/api/user/data", { method: "DELETE" });
  }

  /** Parse and extract editable task drafts from Inbox text/files (Phase 3/4). */
  async function extractInbox(payload) {
    return requestJson("/api/inbox/extract", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  /** Confirm reviewed Inbox task drafts and save to user storage (Phase 3/4). */
  async function confirmInbox(payload) {
    return requestJson("/api/inbox/confirm", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  /** Create a single task directly from Tasks quick-add. */
  async function createTask(payload) {
    return requestJson("/api/tasks", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  /** Update task status ('todo' | 'done' | 'slipped'). */
  async function updateTaskStatus(taskId, status) {
    return requestJson(`/api/tasks/${encodeURIComponent(taskId)}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
  }

  /** Trigger backend scheduler to re-plan Today. */
  async function replanToday() {
    return requestJson("/api/today/replan", { method: "POST" });
  }

  /** Phase 5: Sync read-only Google Calendar events for Today. */
  async function syncGoogleCalendar(accessToken) {
    return requestJson("/api/google/calendar/sync", {
      method: "POST",
      body: JSON.stringify({ access_token: accessToken }),
    });
  }

  /** Phase 5: Fetch recent read-only Gmail messages & extract drafts. */
  async function fetchRecentGmail(accessToken) {
    return requestJson("/api/google/gmail/fetch", {
      method: "POST",
      body: JSON.stringify({ access_token: accessToken }),
    });
  }

  /** Phase 5: Push one WorkPilot task to Google Tasks. */
  async function pushToGoogleTasks(accessToken, taskId) {
    return requestJson("/api/google/tasks/push", {
      method: "POST",
      body: JSON.stringify({ access_token: accessToken, task_id: taskId }),
    });
  }

  window.WorkPilotAPI = {
    fetchPublicConfig,
    loginLocalProfile,
    fetchBootstrap,
    resetDemo,
    updateProfileSettings,
    deleteUserData,
    extractInbox,
    confirmInbox,
    createTask,
    updateTaskStatus,
    replanToday,
    syncGoogleCalendar,
    fetchRecentGmail,
    pushToGoogleTasks,
  };
})();
