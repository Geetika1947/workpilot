/* ============================================================================
 * File: static/onboarding.js
 * Project: WorkPilot (AI Work Planner)
 * Purpose:
 *     Interactive 4-step user onboarding guide explaining:
 *       1. What WorkPilot does (Capture -> Review -> Plan -> Remember)
 *       2. What is directly connected vs. paste/upload (ChatGPT/Claude,
 *          Gmail read-only, Calendar read-only, optional Google Tasks push)
 *       3. How the four screens (Inbox, Tasks, Today, Memory) work together
 *       4. Quick-start actions (jump straight to Inbox with a sample or open
 *          Profile & Settings).
 *
 * Behavior:
 *     - Auto-opens once for new signed-in users (tracked per UID in localStorage).
 *     - Can be re-opened anytime from the "Guide" button in the top header.
 * ========================================================================== */

(function initOnboardingModule() {
  "use strict";

  const STEPS = [
    {
      kicker: "Step 1 of 4 • Welcome to WorkPilot",
      title: "Turn scattered chats, emails & notes into a focused day",
      body:
        "WorkPilot pulls your scattered action items into one place, schedules blue deep-work blocks around your meetings, and remembers your project context so you never start an AI chat from scratch.",
      highlights: [
        { icon: "all_inbox", title: "1. Capture (Inbox)", desc: "Paste AI chats, emails, or meeting notes—or upload .json, .txt, .md, or .ics files." },
        { icon: "fact_check", title: "2. Review & Dedupe", desc: "Gemini extracts tasks & decisions for you to edit, remove, or confirm before saving." },
        { icon: "calendar_today", title: "3. Auto-Plan (Today)", desc: "Packs focus blocks into free slots using your work hours, break length, and max focus cap." },
        { icon: "psychology", title: "4. Remember (Memory)", desc: "Keeps a running summary per project with one-click Copy context for any AI chat." },
      ],
    },
    {
      kicker: "Step 2 of 4 • Connections Explained",
      title: "What connects automatically vs. paste & upload",
      body:
        "WorkPilot uses minimal permissions and never modifies your Google Calendar. Here is exactly how each source works:",
      highlights: [
        { icon: "smart_toy", title: "ChatGPT, Claude & Gemini Chats", desc: "Not auto-connected. Copy-paste any chat snippet or upload exported .json / .txt / .md files in Inbox." },
        { icon: "mail", title: "Email (Gmail — Optional Read-Only)", desc: "Paste emails anytime, or enable Gmail in Settings to use 'Fetch recent emails' in Inbox." },
        { icon: "event", title: "Google Calendar (Optional Read-Only)", desc: "Loads today's meetings (grey blocks) into Today. Never writes back to your Google Calendar. You can also upload .ics files." },
        { icon: "task_alt", title: "Google Tasks (Optional Push)", desc: "When enabled in Settings, click 'Push to Google Tasks' on any task card to send it to your Google Tasks list." },
      ],
    },
    {
      kicker: "Step 3 of 4 • Your 4 Screens",
      title: "How everything stays in sync",
      body:
        "Every button in WorkPilot updates your live workspace immediately:",
      highlights: [
        { icon: "all_inbox", title: "Inbox", desc: "Extract tasks with Gemini, review drafts, and skip duplicates automatically by content hash." },
        { icon: "task_alt", title: "Tasks", desc: "Filter by priority or source, press Cmd/Ctrl+K to search, or mark tasks Done / Slipped." },
        { icon: "auto_fix_high", title: "Today (Auto Re-plan)", desc: "Marking a task Slipped—or clicking Re-plan Today—immediately recalculates your remaining focus blocks." },
        { icon: "content_copy", title: "Memory", desc: "Feeds past decisions into your next Inbox extraction, and copies a ready-to-paste briefing for any AI chat." },
      ],
    },
    {
      kicker: "Step 4 of 4 • Ready to Start",
      title: "Try your first Inbox extraction in 30 seconds",
      body:
        "Configure your work hours & theme in Profile & Settings (top-right avatar), or jump straight into Inbox with a pre-filled sample to see Gemini extract tasks, update Memory, and plan your Today timeline.",
      highlights: [
        { icon: "tune", title: "Personalize Work Hours", desc: "Set timezone (default Asia/Kolkata), start/end time, focus block size, and max focus hours." },
        { icon: "auto_awesome", title: "Test with a Sample", desc: "Click 'Try Sample in Inbox' below to load realistic notes and click Process right away." },
      ],
    },
  ];

  let currentStep = 0;

  /**
   * Build the localStorage key tracking whether a user completed onboarding.
   *
   * @param {string} uid - Authenticated user ID.
   * @returns {string}
   */
  function storageKey(uid) {
    return `workpilot_onboarded_${uid || "anon"}`;
  }

  /**
   * Escape HTML special characters before template rendering.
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
   * Render the active onboarding step inside #onboarding-modal.
   */
  function renderStep() {
    const step = STEPS[currentStep];
    if (!step) {
      return;
    }
    document.getElementById("onb-kicker").textContent = step.kicker;
    document.getElementById("onb-title").textContent = step.title;
    document.getElementById("onb-body").textContent = step.body;

    const listEl = document.getElementById("onb-highlights");
    listEl.innerHTML = step.highlights
      .map(
        (item) => `
        <div class="onb-item">
          <div class="onb-item-icon">
            <span class="material-symbols-outlined icon-sm text-primary">${escapeHtml(item.icon)}</span>
          </div>
          <div>
            <p class="title-md">${escapeHtml(item.title)}</p>
            <p class="body-sm text-muted">${escapeHtml(item.desc)}</p>
          </div>
        </div>
      `
      )
      .join("");

    const dotsEl = document.getElementById("onb-dots");
    dotsEl.innerHTML = STEPS.map(
      (_, idx) => `<span class="onb-dot ${idx === currentStep ? "active" : ""}"></span>`
    ).join("");

    const prevBtn = document.getElementById("onb-prev-btn");
    const nextBtn = document.getElementById("onb-next-btn");
    const trySampleBtn = document.getElementById("onb-try-sample-btn");
    const finishBtn = document.getElementById("onb-finish-btn");

    prevBtn.classList.toggle("hidden", currentStep === 0);
    const isLast = currentStep === STEPS.length - 1;
    nextBtn.classList.toggle("hidden", isLast);
    trySampleBtn.classList.toggle("hidden", !isLast);
    finishBtn.classList.toggle("hidden", !isLast);
  }

  /**
   * Open the onboarding guide modal at step 0.
   */
  function openModal() {
    currentStep = 0;
    renderStep();
    document.getElementById("onboarding-backdrop").classList.remove("hidden");
    document.getElementById("onboarding-modal").classList.remove("hidden");
  }

  /**
   * Close the onboarding modal and record completion for the current user.
   */
  function closeModal() {
    document.getElementById("onboarding-backdrop").classList.add("hidden");
    document.getElementById("onboarding-modal").classList.add("hidden");
    const state = window.WorkPilotApp.getState();
    if (state && state.profile && state.profile.uid && !state.is_demo) {
      localStorage.setItem(storageKey(state.profile.uid), "1");
    }
  }

  /**
   * Auto-open onboarding once for a newly signed-in non-demo user with no tasks.
   *
   * @param {Object} profile - Authenticated UserProfile.
   * @param {boolean} isDemo - Whether demo mode is active.
   * @param {number} taskCount - Number of existing user tasks.
   */
  function maybeShowForUser(profile, isDemo, taskCount) {
    if (isDemo || !profile || !profile.uid) {
      return;
    }
    const alreadySeen = localStorage.getItem(storageKey(profile.uid));
    if (!alreadySeen && taskCount === 0) {
      openModal();
    }
  }

  /**
   * Bind navigation and action buttons for the onboarding modal and header Guide button.
   */
  function bindOnboardingEvents() {
    document.getElementById("header-guide-btn").addEventListener("click", openModal);
    document.getElementById("onb-close-btn").addEventListener("click", closeModal);
    document.getElementById("onboarding-backdrop").addEventListener("click", closeModal);

    document.getElementById("onb-prev-btn").addEventListener("click", () => {
      if (currentStep > 0) {
        currentStep -= 1;
        renderStep();
      }
    });

    document.getElementById("onb-next-btn").addEventListener("click", () => {
      if (currentStep < STEPS.length - 1) {
        currentStep += 1;
        renderStep();
      }
    });

    document.getElementById("onb-finish-btn").addEventListener("click", closeModal);

    document.getElementById("onb-try-sample-btn").addEventListener("click", () => {
      closeModal();
      window.WorkPilotApp.switchScreen("inbox");
      const sampleBtn = document.querySelector('[data-sample="AI chat"]');
      if (sampleBtn) {
        sampleBtn.click();
      }
      window.WorkPilotApp.showToast("Loaded sample AI chat in Inbox — click Process to see Gemini extract tasks!");
    });
  }

  window.WorkPilotOnboarding = {
    openModal,
    closeModal,
    maybeShowForUser,
    bindOnboardingEvents,
  };
})();
