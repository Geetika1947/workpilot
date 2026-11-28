<!--
================================================================================
File: Design.md
Project: WorkPilot (AI Work Planner)
Purpose:
    Living architecture and engineering design document for WorkPilot.
    This file defines the non-negotiable engineering rules, security constraints,
    observability requirements, and feature inventory for the entire repository.
    Every time a new feature is added or an existing feature changes, this file
    MUST be updated in the same change so the documentation never drifts from
    the implementation.
================================================================================
-->

# WorkPilot — Design & Engineering Rules

**WorkPilot** is an AI-powered work planner built exclusively on Google AI tools using the official `google-genai` Python SDK and Gemini models.

## Core Engineering Rules

1. **Google AI Only**
   - Use only Google AI tools: the `google-genai` SDK (`from google import genai`) with Gemini models.
   - Do not introduce non-Google LLM providers or wrapper frameworks.

2. **One File Per Feature**
   - Organize the codebase so each distinct feature or capability lives in its own dedicated module.
   - Keep responsibilities focused and boundaries explicit.

3. **Long Header Comment at the Top of Every File**
   - Begin every file in the project with a thorough multi-line comment (or module-level comment block) explaining the file's purpose, responsibilities, inputs/outputs, and how it fits into WorkPilot.

4. **Docstrings on Every Function**
   - Every function and method—public or private—must include a clear docstring describing its behavior, parameters, return value, and any notable exceptions.

5. **Keep `Design.md` Updated with Every Feature**
   - Update the **Feature Inventory** section of this document whenever a feature is created, modified, or removed.

6. **Comprehensive JSONL Logging (`logs/gemini_calls.jsonl`)**
   - Log **all function calls** (function name, arguments, output/error, timestamp) to `logs/gemini_calls.jsonl`.
   - Log **every Gemini API call** (`model`, `prompt`, `config`, `output`, attempt number, error if any, timestamp) to `logs/gemini_calls.jsonl`.
   - Keep `logs/` ignored in `.gitignore` so runtime logs are not committed.

7. **Centralized Model Names & Configuration (`config.py`)**
   - Define all model identifiers (such as `MODEL_NAME`) and runtime configuration values (generation settings, retry/backoff parameters, file paths) **only** in `config.py`.
   - Feature modules must import configuration from `config.py` rather than defining local model strings or magic numbers.

8. **Strict API Key Hygiene**
   - Read `GEMINI_API_KEY` exclusively from `.env` via `config.load_api_key()`.
   - **Never** hardcode, print, return in user-facing output, or write the API key to `logs/gemini_calls.jsonl` or any other log/exception message.

9. **Retry on HTTP 503 with Exponential Backoff**
   - Wrap every Gemini API request in retry logic that detects HTTP `503` (service unavailable / overloaded) responses and retries automatically with exponential backoff configured in `config.py`.

---

## Feature Inventory

| File | Feature / Responsibility |
| :--- | :--- |
| `Design.md` | Living architectural rules, security invariants, logging contract, and feature registry. |
| `README.md` | Plain-English product overview, Connect→Capture→Plan→Learn workflow diagram, full file map, Google tools table, PowerShell setup, known limits, roadmap, and 3-minute demo script. |
| `.env.example` | Template listing all `.env` variables with empty values (never committed with secrets). |
| `config.py` | Central configuration (`MODEL_NAME = "gemini-4-neon"`, `FALLBACK_MODEL = "gemini-2.5-flash"`, generation configs, retry/backoff settings, `data/demo/`, `data/users/`, `static/`, `logs/` paths, default profile/schedule settings, minimal Google OAuth scopes) and secure `.env` loader. |
| `gemini_client.py` | Wrapper around `google-genai` providing client initialization, `@logged_call` function logging, structured JSON schema calls, 503 exponential backoff retry, automatic fallback to `FALLBACK_MODEL`, and JSONL call logging to `logs/gemini_calls.jsonl`. |
| `auth.py` | Phase 1 authentication module verifying Firebase Auth Google ID tokens via `google-auth` on every `/api/...` request, signing/verifying fallback Local Profile tokens, and isolating read-only `demo` mode. |
| `models.py` | Canonical Pydantic schemas (`Task`, `MeetingBlock`, `TimelineBlock`, `DailyPlan`, `ProjectMemory`, `UserProfile`, `UserSettings`, `ConnectedSources`), Gemini structured-output schemas, and API request payloads. |
| `storage.py` | Per-user persistence adapter saving real users under `data/users/<uid>/` and isolating `Try demo` to `data/demo/` (in-memory only), structured for a drop-in swap to Firebase Firestore. |
| `inbox_parser.py` | Phase 3 parser converting uploaded `.json` chat exports, `.txt`, `.md`, `.eml`, and `.ics` calendar files into plain text or `MeetingBlock` events, plus SHA-256 deduplication hashing. |
| `extractor.py` | Phase 4 Gemini Extractor agent turning raw text + user timezone + running project memory into editable draft tasks (`title`, `deadline`, `priority`, `source`, `project`, `estimated_minutes`, `decisions`) for review before saving. |
| `planner.py` | Phase 2 & 4 plain-Python daily planner reading user work hours, focus/break lengths, max focus cap, and overload alert from settings; calls Gemini only when priority or time estimate are missing; runs automatically on Slipped or `Re-plan Today`. |
| `memory_agent.py` | Phase 4 running per-project memory agent maintaining decisions, open items, and summaries, feeding context back into `extractor.py`, and formatting `Copy context` Markdown blocks. |
| `google_connectors.py` | Phase 5 minimal-scope Google Calendar (read-only), Gmail (read-only), and Google Tasks (optional push) connectors with safe error handling and zero fake fallback data. |
| `app.py` | FastAPI web server serving `static/`, public `/api/config`, fallback `/api/auth/local`, and authenticated per-user `/api/...` routes across all 5 runtime phases. |
| `static/index.html` | Zero-build single-page HTML shell with Login-first gate, Demo banner, Profile & Settings drawer, and Inbox / Tasks / Today / Memory screens. |
| `static/styles.css` | Plain CSS Stitch design system supporting Light & Dark themes, login screen, settings drawer, Inbox review cards, grey meeting blocks, and blue focus blocks. |
| `static/api.js` | Authenticated browser `fetch` client attaching `Authorization: Bearer <token>` on every `/api/...` call. |
| `static/auth.js` | Browser Firebase Auth Google sign-in, Local Profile fallback, Try demo session manager, and incremental Google Identity Services minimal-scope requester. |
| `static/settings.js` | Profile & Settings drawer controller (editable profile/schedule fields, light/dark theme, Connected sources toggles, Log out, 2-step Delete my WorkPilot data). |
| `static/onboarding.js` | Interactive 4-step user onboarding guide auto-shown once to new users and accessible anytime via the header `Guide` button. |
| `static/inbox.js` | Inbox screen controller (source selector, project input, paste box, `.json`/`.txt`/`.md`/`.ics` upload, Gmail fetch, and Review/Edit/Remove/Confirm workflow). |
| `static/tasks.js` | Tasks screen controller (filters, quick-add, Done/Slipped auto-replan, Push to Google Tasks, and new-user empty state). |
| `static/today.js` | Today screen controller (profile-aware work hours timeline, overload alert, grey meetings, blue focus blocks, Sync Calendar, and Re-plan Today). |
| `static/memory.js` | Memory screen controller (running project summaries, task rollups, and Copy context clipboard button). |
| `static/app.js` | Top-level workspace router, login gate coordinator, Demo banner controller, synthesis metrics updater, and `Cmd+K` search shortcut. |
| `data/demo/*.json` | Read-only sample dataset loaded exclusively by **Try demo**. |
| `list_models.py` | CLI utility listing available Gemini models for `GEMINI_API_KEY`. |
| `smoke_test.py` | Connectivity verification script asking Gemini to reply `"ok"`. |
| `PROMPTS.md` | Chronological log of user prompts used to build and evolve WorkPilot. |
| `requirements.txt` | Python dependency manifest for local installs and Google Cloud Run builds. |
| `Dockerfile` | Production container definition serving WorkPilot via Uvicorn on Google Cloud Run (`$PORT`). |
| `.dockerignore` | Build-context exclusions keeping `.env`, `logs/`, and `data/users/` out of container images. |
