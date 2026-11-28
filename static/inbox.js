/* ============================================================================
 * File: static/inbox.js
 * Project: WorkPilot (AI Work Planner)
 * Purpose:
 *     Phase 3, 4 & 5 Inbox screen controller:
 *       - Source selector ('AI chat' / 'Email' / 'Meeting notes') + Project input
 *       - Paste box + Quick sample loaders
 *       - File upload supporting .json, .txt, .md, .eml, and .ics calendar files
 *       - "Fetch recent emails" button (Gmail read-only when connected)
 *       - "Process" -> calls /api/inbox/extract -> displays Review Before Saving
 *         cards where the user can edit every field, remove unwanted drafts,
 *         and click "Confirm & Save" (/api/inbox/confirm).
 *       - Handles content-hash / message-ID duplicate notices cleanly.
 * ========================================================================== */

(function initInboxModule() {
  "use strict";

  const SAMPLE_INPUTS = {
    "AI chat":
      "User: Help me break down our Realtime Sync Engine rollout before 5pm.\n" +
      "Assistant:\n" +
      "- Benchmark WebSocket reconnect backoff under 503 spikes today by 3:30 PM (45 mins, high)\n" +
      "- Update reconciliation unit tests before tomorrow 11:00 AM (30 mins)\n" +
      "Decision: Cap batch fan-out at 50 events for the initial rollout.",
    Email:
      "From: Sarah Jenkins <sarah@company.com>\n" +
      "Subject: Q4 Strategy Deck follow-ups\n\n" +
      "1. Add enterprise churn sensitivity table to slide 14 today by 2:00 PM (45 mins, urgent).\n" +
      "2. Share updated cohort appendix with Finance Ops by tomorrow 10:00 AM (30 mins).",
    "Meeting notes":
      "Weekly Engineering & Pricing Sync\n" +
      "- Action: Finalize SOC2 audit evidence packet for Enterprise Pricing Revamp today 4:15 PM (45m, high)\n" +
      "- Action: Schedule dry-run with Enterprise Sales tomorrow 1:00 PM (20m)\n" +
      "- Agreed: Bundle 25k monthly AI actions in Enterprise Base tier.",
  };

  let selectedSource = "AI chat";
  let attachedFileName = null;
  let attachedFileContent = null;
  let pendingReview = null;

  /**
   * Escape HTML special characters before template interpolation.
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
   * Format byte count into readable B/KB string.
   *
   * @param {number} bytes
   * @returns {string}
   */
  function formatFileSize(bytes) {
    return bytes < 1024 ? `${bytes} B` : `${(bytes / 1024).toFixed(1)} KB`;
  }

  /**
   * Update active source channel chip.
   *
   * @param {string} source
   */
  function setSelectedSource(source) {
    selectedSource = source;
    document.querySelectorAll("#inbox-source-group .source-chip").forEach((chip) => {
      const active = chip.getAttribute("data-source") === source;
      chip.classList.toggle("active", active);
      chip.setAttribute("aria-checked", active ? "true" : "false");
    });
  }

  /**
   * Read an attached .json/.txt/.md/.eml/.ics file via FileReader.
   *
   * @param {File} file
   */
  function handleSelectedFile(file) {
    if (!file) {
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      attachedFileName = file.name;
      attachedFileContent = String(reader.result || "");
      document.getElementById("inbox-file-name").textContent = file.name;
      document.getElementById("inbox-file-size").textContent = formatFileSize(file.size);
      document.getElementById("inbox-upload-prompt").classList.add("hidden");
      document.getElementById("inbox-file-pill").classList.remove("hidden");
    };
    reader.onerror = () => window.WorkPilotApp.showToast("Could not read selected file.");
    reader.readAsText(file);
  }

  /**
   * Reset any attached file selection.
   */
  function clearSelectedFile() {
    attachedFileName = null;
    attachedFileContent = null;
    const input = document.getElementById("inbox-file-input");
    if (input) {
      input.value = "";
    }
    document.getElementById("inbox-upload-prompt").classList.remove("hidden");
    document.getElementById("inbox-file-pill").classList.add("hidden");
  }

  /**
   * Render editable draft tasks in the Review Before Saving panel.
   */
  function renderReviewPanel() {
    const container = document.getElementById("inbox-results-container");
    const badge = document.getElementById("inbox-engine-badge");
    if (!pendingReview) {
      badge.textContent = "Ready";
      badge.className = "status-pill status-pill-neutral";
      container.className = "inbox-results-empty";
      container.innerHTML = `
        <span class="material-symbols-outlined empty-icon">fact_check</span>
        <p class="title-md">Waiting for Inbox input</p>
        <p class="body-sm text-muted">
          Paste text, upload a <code>.json</code>/<code>.txt</code>/<code>.md</code>/<code>.ics</code> file, or click <strong>Fetch recent emails</strong> to review extracted tasks here.
        </p>
      `;
      return;
    }

    if (pendingReview.duplicate) {
      badge.textContent = "Duplicate skipped";
      badge.className = "status-pill status-pill-warning";
      container.className = "inbox-results-empty";
      container.innerHTML = `
        <span class="material-symbols-outlined empty-icon">content_copy</span>
        <p class="title-md">Already processed</p>
        <p class="body-sm text-muted">${escapeHtml(pendingReview.message || "Identical input hash detected — no duplicate tasks created.")}</p>
      `;
      return;
    }

    const drafts = pendingReview.draft_tasks || [];
    badge.textContent = pendingReview.engine || "Review";
    badge.className = "status-pill status-pill-success";
    container.className = "extracted-list";

    if (drafts.length === 0) {
      container.innerHTML = `
        <div class="inbox-results-empty">
          <p class="title-md">No draft tasks left to save</p>
          <p class="body-sm text-muted">Process new input on the left or discard this review.</p>
        </div>
      `;
      return;
    }

    const cardsHtml = drafts
      .map(
        (draft, idx) => `
        <div class="draft-review-card" data-draft-idx="${idx}">
          <div class="section-header-row">
            <span class="label-caps">Draft #${idx + 1} • ${escapeHtml(draft.source)}</span>
            <button type="button" class="chip-mini draft-remove-btn" data-remove-idx="${idx}">Remove</button>
          </div>
          <input class="text-input draft-title" type="text" value="${escapeHtml(draft.title)}" placeholder="Task title" />
          <div class="draft-row-inputs">
            <input class="text-input draft-project" type="text" value="${escapeHtml(draft.project)}" placeholder="Project" />
            <input class="text-input draft-deadline" type="text" value="${escapeHtml(draft.deadline)}" placeholder="Deadline" />
          </div>
          <div class="draft-row-3">
            <select class="text-input draft-priority">
              <option value="high" ${draft.priority === "high" ? "selected" : ""}>High</option>
              <option value="medium" ${draft.priority === "medium" ? "selected" : ""}>Medium</option>
              <option value="low" ${draft.priority === "low" ? "selected" : ""}>Low</option>
            </select>
            <select class="text-input draft-source">
              <option value="AI chat" ${draft.source === "AI chat" ? "selected" : ""}>AI chat</option>
              <option value="Email" ${draft.source === "Email" ? "selected" : ""}>Email</option>
              <option value="Meeting notes" ${draft.source === "Meeting notes" ? "selected" : ""}>Meeting notes</option>
            </select>
            <input class="text-input draft-minutes" type="number" min="5" max="480" value="${escapeHtml(draft.estimated_minutes)}" title="Estimated minutes" />
          </div>
        </div>
      `
      )
      .join("");

    const decisionsHtml =
      pendingReview.decisions && pendingReview.decisions.length
        ? `<div class="notice-box"><strong>Decisions captured:</strong> ${escapeHtml(
            pendingReview.decisions.join(" • ")
          )}</div>`
        : "";

    container.innerHTML = `
      ${decisionsHtml}
      ${cardsHtml}
      <div class="task-btn-group" style="padding-top: 6px;">
        <button type="button" id="inbox-confirm-save-btn" class="pill-btn pill-btn-primary pill-btn-cta">
          <span class="material-symbols-outlined icon-sm">check_circle</span>
          <span>Confirm &amp; Save (${drafts.length})</span>
        </button>
        <button type="button" id="inbox-discard-review-btn" class="pill-btn pill-btn-tonal">Discard</button>
      </div>
    `;
  }

  /**
   * Read the user's edited draft fields back from the DOM before confirmation.
   *
   * @returns {Array<Object>}
   */
  function collectEditedDraftsFromDom() {
    const cards = document.querySelectorAll("#inbox-results-container .draft-review-card");
    const edited = [];
    cards.forEach((card, i) => {
      const orig = (pendingReview && pendingReview.draft_tasks[i]) || {};
      const title = card.querySelector(".draft-title").value.trim();
      if (!title) {
        return;
      }
      edited.push({
        title,
        project: card.querySelector(".draft-project").value.trim() || "General",
        deadline: card.querySelector(".draft-deadline").value.trim() || "Today, 5:00 PM",
        priority: card.querySelector(".draft-priority").value || "medium",
        source: card.querySelector(".draft-source").value || selectedSource,
        estimated_minutes: Math.max(5, parseInt(card.querySelector(".draft-minutes").value, 10) || 30),
        decisions: orig.decisions || [],
      });
    });
    return edited;
  }

  /**
   * Bind all Inbox UI listeners (source selector, upload, Process, Review confirm, Gmail fetch).
   */
  function bindInboxEvents() {
    document.querySelectorAll("#inbox-source-group .source-chip").forEach((chip) => {
      chip.addEventListener("click", () => setSelectedSource(chip.getAttribute("data-source") || "AI chat"));
    });

    document.querySelectorAll("[data-sample]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-sample") || "AI chat";
        setSelectedSource(key);
        const ta = document.getElementById("inbox-paste-box");
        ta.value = SAMPLE_INPUTS[key] || "";
        ta.focus();
      });
    });

    const fileInput = document.getElementById("inbox-file-input");
    const dropzone = document.getElementById("inbox-dropzone");
    document.getElementById("inbox-browse-btn").addEventListener("click", () => fileInput.click());
    fileInput.addEventListener("change", () => {
      if (fileInput.files && fileInput.files[0]) {
        handleSelectedFile(fileInput.files[0]);
      }
    });
    document.getElementById("inbox-clear-file-btn").addEventListener("click", clearSelectedFile);

    dropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
        handleSelectedFile(e.dataTransfer.files[0]);
      }
    });

    // Phase 3 & 4: Process -> Extract drafts for review
    const processBtn = document.getElementById("inbox-process-btn");
    const processIcon = document.getElementById("inbox-process-icon");
    const processLabel = document.getElementById("inbox-process-label");

    processBtn.addEventListener("click", async () => {
      const textarea = document.getElementById("inbox-paste-box");
      const projectInput = document.getElementById("inbox-project-input");
      const rawText = textarea.value.trim();
      if (!rawText && !attachedFileContent) {
        window.WorkPilotApp.showToast("Paste text or upload a file before clicking Process.");
        textarea.focus();
        return;
      }

      processBtn.disabled = true;
      processIcon.textContent = "progress_activity";
      processIcon.classList.add("spin");
      processLabel.textContent = "Extracting...";

      try {
        const res = await window.WorkPilotAPI.extractInbox({
          source: selectedSource,
          project: projectInput.value.trim(),
          text: rawText,
          file_name: attachedFileName,
          file_content: attachedFileContent,
        });
        if (res.today) {
          window.WorkPilotApp.updateTodayPlan(res.today);
        }
        pendingReview = {
          duplicate: Boolean(res.duplicate),
          message: res.message || "",
          engine: res.engine || "Extractor",
          source: selectedSource,
          source_hash: res.source_hash,
          draft_tasks: res.draft_tasks || [],
          decisions: res.decisions || [],
          project_summary: res.project_summary || "",
          next_milestone: res.next_milestone || "",
        };
        renderReviewPanel();
        if (res.imported_meetings > 0) {
          window.WorkPilotApp.showToast(`Imported ${res.imported_meetings} calendar event(s) into Today.`);
        } else if (res.duplicate) {
          window.WorkPilotApp.showToast("Duplicate input detected — skipped.");
        } else {
          window.WorkPilotApp.showToast(`Extracted ${pendingReview.draft_tasks.length} draft task(s) for review.`);
        }
      } catch (err) {
        window.WorkPilotApp.showToast(`Extract failed: ${err.message}`);
      } finally {
        processBtn.disabled = false;
        processIcon.classList.remove("spin");
        processIcon.textContent = "auto_awesome";
        processLabel.textContent = "Process";
      }
    });

    // Review panel delegated actions (Remove draft / Confirm & Save / Discard)
    const reviewContainer = document.getElementById("inbox-results-container");
    reviewContainer.addEventListener("click", async (event) => {
      const removeBtn = event.target.closest("[data-remove-idx]");
      if (removeBtn && pendingReview) {
        const idx = parseInt(removeBtn.getAttribute("data-remove-idx"), 10);
        pendingReview.draft_tasks = collectEditedDraftsFromDom().filter((_, i) => i !== idx);
        renderReviewPanel();
        return;
      }

      if (event.target.closest("#inbox-discard-review-btn")) {
        pendingReview = null;
        renderReviewPanel();
        return;
      }

      const confirmBtn = event.target.closest("#inbox-confirm-save-btn");
      if (confirmBtn && pendingReview) {
        const editedDrafts = collectEditedDraftsFromDom();
        confirmBtn.disabled = true;
        try {
          const res = await window.WorkPilotAPI.confirmInbox({
            tasks: editedDrafts,
            decisions: pendingReview.decisions || [],
            project_summary: pendingReview.project_summary || "",
            next_milestone: pendingReview.next_milestone || "",
            source: pendingReview.source || selectedSource,
            source_hash: pendingReview.source_hash,
          });
          window.WorkPilotApp.applyWorkspaceUpdate(res);
          document.getElementById("inbox-paste-box").value = "";
          clearSelectedFile();
          pendingReview = null;
          renderReviewPanel();
          window.WorkPilotApp.showToast(`Saved ${res.created_tasks.length} task(s), updated Memory & Today.`);
        } catch (err) {
          window.WorkPilotApp.showToast(`Save failed: ${err.message}`);
          confirmBtn.disabled = false;
        }
      }
    });

    // Phase 5: Fetch recent emails (Gmail read-only)
    const gmailBtn = document.getElementById("inbox-fetch-gmail-btn");
    gmailBtn.addEventListener("click", async () => {
      const state = window.WorkPilotApp.getState();
      if (state.is_demo) {
        window.WorkPilotApp.showToast("Sign in with a real account to connect Gmail. Paste/upload still works in demo.");
        return;
      }
      const settings = state.settings || {};
      const gmailEnabled = settings.connected_sources && settings.connected_sources.gmail && settings.connected_sources.gmail.enabled;
      let token = window.WorkPilotAuth.getCachedGoogleToken("gmail");
      if (!token) {
        if (!gmailEnabled) {
          window.WorkPilotApp.showToast("Gmail is not connected. Turn on Gmail in Settings or paste an email below.");
          return;
        }
        try {
          token = await window.WorkPilotAuth.requestGoogleScopeToken("gmail");
        } catch (err) {
          window.WorkPilotApp.showToast(err.message);
          return;
        }
      }

      gmailBtn.disabled = true;
      try {
        const res = await window.WorkPilotAPI.fetchRecentGmail(token);
        if (res.settings) {
          window.WorkPilotApp.getState().settings = res.settings;
        }
        pendingReview = {
          duplicate: false,
          engine: res.engine || "Gmail",
          source: "Email",
          source_hash: res.source_hash,
          draft_tasks: res.draft_tasks || [],
          decisions: res.decisions || [],
          project_summary: res.project_summary || "",
          next_milestone: res.next_milestone || "",
        };
        renderReviewPanel();
        if (!pendingReview.draft_tasks.length) {
          window.WorkPilotApp.showToast(
            `Scanned ${res.emails_scanned} email(s); ${res.skipped_duplicates} already processed.`
          );
        } else {
          window.WorkPilotApp.showToast(`Extracted ${pendingReview.draft_tasks.length} task draft(s) from Gmail.`);
        }
      } catch (err) {
        window.WorkPilotApp.showToast(err.message);
      } finally {
        gmailBtn.disabled = false;
      }
    });
  }

  window.WorkPilotInbox = {
    bindInboxEvents,
    resetReview: () => {
      pendingReview = null;
      renderReviewPanel();
    },
  };
})();
