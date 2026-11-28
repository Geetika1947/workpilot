/* ============================================================================
 * File: static/app.js
 * Project: WorkPilot (AI Work Planner)
 * Purpose:
 *     Top-level application coordinator gating the entire workspace behind
 *     Phase 1 Login-first authentication:
 *       - Shows only #login-screen until authenticated or in Demo mode
 *       - Shows persistent "DEMO DATA, not saved" banner during Demo mode
 *       - Hydrates per-user profile, settings, theme, tasks, Today plan, and
 *         Memory from GET /api/bootstrap
 *       - Coordinates navigation, top synthesis metrics, Cmd+K search, and logout.
 * ========================================================================== */

(function initWorkPilotApp() {
  "use strict";

  const state = {
    is_demo: false,
    profile: null,
    settings: null,
    activeScreen: "tasks",
    tasks: [],
    today: null,
    meetings: [],
    memory: [],
  };

  let toastTimer = null;

  /**
   * Return current in-memory workspace state.
   *
   * @returns {Object}
   */
  function getState() {
    return state;
  }

  /**
   * Display a non-blocking floating toast notification.
   *
   * @param {string} message
   */
  function showToast(message) {
    const banner = document.getElementById("toast-banner");
    if (!banner) {
      return;
    }
    banner.textContent = message;
    banner.classList.remove("hidden");
    if (toastTimer) {
      clearTimeout(toastTimer);
    }
    toastTimer = setTimeout(() => banner.classList.add("hidden"), 3400);
  }

  /**
   * Format minutes into 'Xh YYm'.
   *
   * @param {number} minutes
   * @returns {string}
   */
  function formatMinutes(minutes) {
    const total = Number(minutes) || 0;
    const hrs = Math.floor(total / 60);
    const rem = total % 60;
    return `${hrs}h ${String(rem).padStart(2, "0")}m`;
  }

  /**
   * Compute 1-2 uppercase initials from display name for avatar fallback.
   *
   * @param {string} name
   * @returns {string}
   */
  function getInitials(name) {
    const parts = (name || "WP").trim().split(/\s+/);
    if (parts.length >= 2) {
      return (parts[0][0] + parts[1][0]).toUpperCase();
    }
    return (parts[0].slice(0, 2) || "WP").toUpperCase();
  }

  /**
   * Switch active workspace screen ('inbox' | 'tasks' | 'today' | 'memory').
   *
   * @param {string} screenName
   */
  function switchScreen(screenName) {
    state.activeScreen = screenName;
    ["inbox", "tasks", "today", "memory"].forEach((name) => {
      const panel = document.getElementById(`screen-${name}`);
      if (panel) {
        panel.classList.toggle("hidden", name !== screenName);
      }
    });
    document.querySelectorAll("#primary-nav .nav-item").forEach((btn) => {
      const active = btn.getAttribute("data-screen") === screenName;
      btn.classList.toggle("active", active);
      if (active) {
        btn.setAttribute("aria-current", "page");
      } else {
        btn.removeAttribute("aria-current");
      }
    });
  }

  /**
   * Update header avatar, work-hour pill, demo banner, and synthesis metrics.
   */
  function refreshHeaderAndBanner() {
    const profile = state.profile || { display_name: "User", auth_provider: "local" };
    const settings = state.settings || { work_start: "09:00", work_end: "18:00" };

    // Demo banner toggle
    const demoBanner = document.getElementById("demo-banner");
    demoBanner.classList.toggle("hidden", !state.is_demo);
    document.body.classList.toggle("has-demo-banner", Boolean(state.is_demo));

    // Profile avatar
    const imgEl = document.getElementById("header-avatar-img");
    const initEl = document.getElementById("header-avatar-initials");
    if (profile.photo_url) {
      imgEl.src = profile.photo_url;
      imgEl.classList.remove("hidden");
      initEl.classList.add("hidden");
    } else {
      initEl.textContent = getInitials(profile.display_name);
      initEl.classList.remove("hidden");
      imgEl.classList.add("hidden");
    }

    document.getElementById("header-hours-label").textContent = `${settings.work_start} – ${settings.work_end}`;
    document.getElementById("sidebar-user-caption").textContent = state.is_demo
      ? "Demo mode (read-only sample data)"
      : `${profile.display_name} (${profile.auth_provider})`;

    const todoTasks = state.tasks.filter((t) => t.status === "todo");
    const doneTasks = state.tasks.filter((t) => t.status === "done");
    const slippedTasks = state.tasks.filter((t) => t.status === "slipped");
    const highTodoTasks = todoTasks.filter((t) => t.priority === "high");

    document.getElementById("nav-badge-tasks").textContent = String(todoTasks.length);
    document.getElementById("nav-badge-memory").textContent = String(state.memory.length);
    document.getElementById("header-memory-summary").textContent =
      `Work Memory: ${highTodoTasks.length} high-priority, ${state.memory.length} projects`;

    document.getElementById("metric-todo-count").textContent = `${todoTasks.length} Open`;
    document.getElementById("metric-done-label").textContent = `${doneTasks.length} done`;

    const focusMins = state.today ? state.today.focus_minutes : 0;
    const focusLabel = formatMinutes(focusMins);
    document.getElementById("metric-focus-time").textContent = focusLabel;
    document.getElementById("metric-risk-count").textContent = `${slippedTasks.length + highTodoTasks.length} Tasks`;

    if (state.today && state.today.date) {
      document.getElementById("banner-date-pill").textContent = state.today.date;
    }

    const synthesisEl = document.getElementById("banner-synthesis-copy");
    if (state.tasks.length === 0 && state.memory.length === 0) {
      synthesisEl.textContent =
        "Welcome! Paste something into Inbox or connect Gmail and Calendar in Settings to build your workday plan.";
    } else {
      synthesisEl.innerHTML =
        `Tracking <strong>${todoTasks.length} active task(s)</strong> across <strong>${state.memory.length} project(s)</strong>. ` +
        `<span class="text-tertiary"><strong>${highTodoTasks.length} high-priority</strong> &amp; <strong>${slippedTasks.length} slipped</strong></span>; ` +
        `<span class="text-primary"><strong>${focusLabel} focus time</strong> scheduled (${settings.work_start} – ${settings.work_end}).</span>`;
    }
  }

  /**
   * Re-render all workspace views from current state.
   */
  function renderAllScreens() {
    refreshHeaderAndBanner();
    window.WorkPilotTasks.renderTasks(state.tasks);
    window.WorkPilotToday.renderToday(state.today);
    window.WorkPilotMemory.renderMemory(state.memory);
  }

  /**
   * Enter the authenticated workspace shell after login or Try demo.
   */
  async function enterWorkspace() {
    const data = await window.WorkPilotAPI.fetchBootstrap();
    state.is_demo = Boolean(data.is_demo);
    state.profile = data.profile || null;
    state.settings = data.settings || null;
    state.tasks = data.tasks || [];
    state.today = data.today || null;
    state.meetings = data.meetings || [];
    state.memory = data.memory || [];

    if (state.settings && state.settings.theme) {
      window.WorkPilotSettings.applyTheme(state.settings.theme);
    }

    document.getElementById("login-screen").classList.add("hidden");
    document.getElementById("app-shell").classList.remove("hidden");
    window.WorkPilotInbox.resetReview();
    renderAllScreens();
    switchScreen(state.tasks.length === 0 ? "inbox" : "tasks");
    if (window.WorkPilotOnboarding) {
      window.WorkPilotOnboarding.maybeShowForUser(state.profile, state.is_demo, state.tasks.length);
    }
  }

  /**
   * Log out, clear all in-memory user data, and return strictly to the Login screen.
   */
  async function logout() {
    await window.WorkPilotAuth.clearSession();
    state.is_demo = false;
    state.profile = null;
    state.settings = null;
    state.tasks = [];
    state.today = null;
    state.meetings = [];
    state.memory = [];
    document.body.classList.remove("has-demo-banner");
    window.WorkPilotSettings.applyTheme("light");
    document.getElementById("app-shell").classList.add("hidden");
    document.getElementById("login-screen").classList.remove("hidden");
  }

  /** Apply full workspace update after Inbox confirmation. */
  function applyWorkspaceUpdate(payload) {
    if (payload.tasks) state.tasks = payload.tasks;
    if (payload.today) state.today = payload.today;
    if (payload.memory) state.memory = payload.memory;
    renderAllScreens();
  }

  /** Apply updated profile, settings, and recomputed Today plan. */
  function applyProfileSettingsUpdate(profile, settings, today) {
    if (profile) state.profile = profile;
    if (settings) state.settings = settings;
    if (today) state.today = today;
    renderAllScreens();
  }

  /** Insert a newly added manual task and refresh views. */
  function insertCreatedTask(newTask, updatedPlan, updatedMemory) {
    state.tasks = [newTask, ...state.tasks];
    if (updatedPlan) state.today = updatedPlan;
    if (updatedMemory) state.memory = updatedMemory;
    renderAllScreens();
  }

  /** Replace a single updated task (Done/Slipped/Google Tasks push). */
  function updateSingleTask(updatedTask, updatedMemory, updatedPlan) {
    state.tasks = state.tasks.map((t) => (t.id === updatedTask.id ? updatedTask : t));
    if (updatedMemory) state.memory = updatedMemory;
    if (updatedPlan) state.today = updatedPlan;
    renderAllScreens();
  }

  /** Update Today plan after Re-plan or Calendar sync. */
  function updateTodayPlan(updatedPlan) {
    state.today = updatedPlan;
    refreshHeaderAndBanner();
    window.WorkPilotToday.renderToday(state.today);
  }

  /**
   * Bind navigation, Cmd+K search, and demo banner actions.
   */
  function bindShellEvents() {
    document.querySelectorAll("#primary-nav .nav-item").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-screen");
        if (target) switchScreen(target);
      });
    });

    document.getElementById("header-memory-pill").addEventListener("click", () => switchScreen("memory"));
    document.getElementById("header-replan-shortcut").addEventListener("click", () => switchScreen("today"));

    document.getElementById("demo-exit-btn").addEventListener("click", logout);
    document.getElementById("demo-reset-btn").addEventListener("click", async () => {
      try {
        const fresh = await window.WorkPilotAPI.resetDemo();
        state.tasks = fresh.tasks || [];
        state.today = fresh.today || null;
        state.memory = fresh.memory || [];
        renderAllScreens();
        showToast("Demo sample data reset.");
      } catch (err) {
        showToast(`Reset failed: ${err.message}`);
      }
    });

    const searchInput = document.getElementById("global-search-input");
    searchInput.addEventListener("input", () => {
      const q = searchInput.value;
      window.WorkPilotTasks.setSearchQuery(q);
      window.WorkPilotMemory.setSearchQuery(q);
      if (state.activeScreen !== "tasks" && state.activeScreen !== "memory" && q.trim()) {
        switchScreen("tasks");
      }
    });

    document.addEventListener("keydown", (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        searchInput.focus();
        searchInput.select();
      }
    });
  }

  /**
   * Initialize all controllers and start Phase 1 Auth gate on DOM ready.
   */
  async function bootstrap() {
    bindShellEvents();
    window.WorkPilotSettings.bindSettingsEvents();
    window.WorkPilotOnboarding.bindOnboardingEvents();
    window.WorkPilotInbox.bindInboxEvents();
    window.WorkPilotTasks.bindTaskEvents();
    window.WorkPilotToday.bindTodayEvents();
    window.WorkPilotMemory.bindMemoryEvents();
    await window.WorkPilotAuth.initAuth(enterWorkspace);
  }

  window.WorkPilotApp = {
    getState,
    showToast,
    switchScreen,
    logout,
    applyWorkspaceUpdate,
    applyProfileSettingsUpdate,
    insertCreatedTask,
    updateSingleTask,
    updateTodayPlan,
  };

  document.addEventListener("DOMContentLoaded", bootstrap);
})();
