<!--
================================================================================
File: README.md
Project: WorkPilot (AI Work Planner)
Purpose:
    Plain-English project overview, Connect -> Capture -> Plan -> Learn
    workflow diagram, full repository file/folder table, Google tool stack
    breakdown, Windows PowerShell setup guide, .env reference, known limits,
    roadmap, and a 3-minute live demo script.
================================================================================
-->

# WorkPilot — AI Command Center

**WorkPilot** is a per-user AI work planner built exclusively with Google AI and Google Cloud tools.

Modern knowledge work is scattered across AI chats, email threads, meeting notes, and calendars. Action items get buried in long conversations, deadlines slip silently, and starting a new AI chat usually means re-explaining your project from scratch. WorkPilot brings those inputs into one calm workspace: it extracts structured tasks for your review, schedules realistic focus blocks around your meetings using your personal work hours, and maintains a running per-project memory you can copy into any AI chat in one click.

---

## Workflow: Connect → Capture → Plan → Learn

```mermaid
flowchart LR
    C["1. Connect\nFirebase Auth Google Login\n(or Local Profile / Demo)\n+ Optional Calendar, Gmail, Tasks"]
    K["2. Capture\nInbox: Paste AI chat, Email,\nMeeting notes, or Upload\n.json / .txt / .md / .ics\n-> Gemini Extractor -> Review & Dedupe"]
    P["3. Plan\nPlain-Python Planner\nReads Profile Work Hours,\nFocus & Break Lengths, Max Focus Cap\n-> Grey Meetings & Blue Focus Blocks"]
    L["4. Learn\nRunning Project Memory\nDecisions & Open Items fed back\ninto next Extractor call\n+ Copy Context for any AI chat"]

    C --> K --> P --> L
    L -. "Project context improves\nnext extraction" .-> K
```

---

## Project Structure

| File / Folder | Purpose |
| :--- | :--- |
| `app.py` | FastAPI web server serving `static/` and all token-verified `/api/...` endpoints. |
| `config.py` | Single source of truth for Gemini model IDs (`MODEL_NAME`, `FALLBACK_MODEL`), default user settings, paths, OAuth minimal scopes, and safe `.env` loading. |
| `auth.py` | Verifies Firebase Auth Google ID tokens on every `/api/...` call, signs/verifies fallback Local Profile tokens, and isolates `Try demo` mode. |
| `models.py` | Pydantic data models (`Task`, `MeetingBlock`, `TimelineBlock`, `DailyPlan`, `ProjectMemory`, `UserProfile`, `UserSettings`) and Gemini structured-output schemas. |
| `storage.py` | Per-user JSON storage under `data/users/<uid>/` and read-only sample mode under `data/demo/`, designed with a clean interface to swap to Firebase Firestore later. |
| `gemini_client.py` | Official `google-genai` wrapper with HTTP 503 exponential backoff, automatic fallback to `config.FALLBACK_MODEL`, structured JSON output, and JSONL call logging (never logging secrets). |
| `inbox_parser.py` | Parses uploaded `.json` chat exports, `.txt`, `.md`, `.eml`, and `.ics` calendar files into plain text or meeting events, plus SHA-256 deduplication hashing. |
| `extractor.py` | Gemini Extractor agent converting raw text + user timezone + running project memory into editable draft tasks (`title`, `deadline`, `priority`, `source`, `project`, `estimated_minutes`, `decisions`). |
| `planner.py` | Plain-Python daily scheduler reading work hours, focus/break lengths, and max focus hours from user settings; uses Gemini only when priority or time estimate are missing; auto-replans when a task is marked Slipped. |
| `memory_agent.py` | Maintains running per-project summaries (decisions, open items, milestones), feeds context into `extractor.py`, and formats the `Copy context` Markdown block. |
| `google_connectors.py` | Optional minimal-scope Google Calendar (read-only), Gmail (read-only), and Google Tasks (optional push) connectors with safe error handling. |
| `inbox_processor.py` | Legacy direct-process helper retained from initial prototype; superseded by `inbox_parser.py` + `extractor.py` review-before-save flow. |
| `list_models.py` | CLI helper to list all Gemini models available for your `GEMINI_API_KEY`. |
| `smoke_test.py` | Quick connectivity script that asks the configured Gemini model to reply `"ok"`. |
| `static/` | Zero-build frontend (`index.html`, `styles.css`, `api.js`, `auth.js`, `settings.js`, `inbox.js`, `tasks.js`, `today.js`, `memory.js`, `app.js`) matching the Stitch UI with light/dark themes. |
| `data/demo/` | Sample tasks, meetings, daily plan, memory, profile, and settings loaded exclusively by **Try demo** (never written to disk). |
| `data/users/` | Per-user runtime JSON folders (`data/users/<uid>/`), git-ignored for privacy. |
| `logs/` | Runtime JSONL trace of function and Gemini API calls (`logs/gemini_calls.jsonl`), git-ignored and redacted of all secrets. |
| `stitch_workpilot_ai_command_center/` | Original Google Stitch UI export (`DESIGN.md`, `code.html`, `screen.png`) used as the visual design reference. |
| `.env.example` | Template listing all supported `.env` variables with empty values. |
| `Design.md` | Living engineering rules, security invariants, and complete feature inventory. |
| `PROMPTS.md` | Chronological log of prompts used to build WorkPilot. |

---

## Google Tools Used

| Google Tool | Role in WorkPilot |
| :--- | :--- |
| **Gemini API (`google-genai`)** | Powers `extractor.py` (structured task extraction), `memory_agent.py` (running project summaries), and missing priority/time estimates in `planner.py`, using `config.MODEL_NAME` (`gemini-4-neon`) with automatic fallback to `config.FALLBACK_MODEL` (`gemini-2.5-flash`). |
| **Firebase Auth** | Powers **Continue with Google** login in the browser and ID token verification on every FastAPI `/api/...` request (with automatic Local Profile fallback if unconfigured). |
| **Google Calendar API (read-only)** | Optional connector (`calendar.readonly`) that loads today's calendar events into the Today timeline. |
| **Gmail API (read-only)** | Optional connector (`gmail.readonly`) powering **Fetch recent emails** in Inbox with Gmail message-ID deduplication. |
| **Google Tasks API** | Optional connector (`tasks`) powering **Push to Google Tasks** on individual task cards. |
| **Google Stitch** | Used to design the visual system, color tokens, typography (`Plus Jakarta Sans` + `Inter`), and layout exported in `stitch_workpilot_ai_command_center/`. |
| **Google Antigravity** | Used as the AI development environment to architect, implement, and verify all phases of WorkPilot. |

---

## Setup & Running on Windows PowerShell

### 1. Prerequisites
- Python 3.11+ installed (`python --version`)
- Required Python packages:

```powershell
pip install fastapi uvicorn pydantic google-genai google-auth httpx python-dotenv
```

### 2. Configure `.env`
Copy `.env.example` to `.env` and fill in your values:

```powershell
Copy-Item .env.example .env
```

| Variable | Required? | Purpose |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | **Required** | Your Google AI Studio API key for Gemini (`google-genai`). |
| `FIREBASE_API_KEY`, `FIREBASE_AUTH_DOMAIN`, `FIREBASE_PROJECT_ID`, `FIREBASE_STORAGE_BUCKET`, `FIREBASE_MESSAGING_SENDER_ID`, `FIREBASE_APP_ID` | Optional | Enables **Continue with Google** via Firebase Auth. If left blank, WorkPilot automatically falls back to **Local profile** login (and **Try demo** always works). |
| `GOOGLE_OAUTH_CLIENT_ID` | Optional | Enables incremental Google Calendar, Gmail, and Google Tasks connections inside Settings. If left blank, paste/upload/manual workflows continue working normally. |
| `APP_SESSION_SECRET` | Optional | Secret for signing Local Profile session tokens across server restarts (auto-generated per run if empty). |

### 3. Start the Server

```powershell
python app.py
```

*(or with Uvicorn directly)*:

```powershell
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --reload
```

Then open **http://127.0.0.1:8000** in your browser.

---

## Known Limits & Roadmap

### Known Limits
- **No automatic import from AI chat apps**: ChatGPT, Claude, and Gemini web apps do not expose a live pull API for third-party planners. WorkPilot supports AI chats cleanly via **paste** and **file upload** (`.json`, `.txt`, `.md`).
- **Incremental Google OAuth tokens live in browser memory**: Refreshing the tab requires re-granting the short-lived Google API token when syncing Calendar/Gmail/Tasks again.

### Roadmap
- **Learn Phase**: Daily completed-vs-slipped work log, weekly focus & estimation accuracy insights, and proactive overload coaching.
- **Browser Extension**: One-click capture directly from web-based AI chats and email tabs into WorkPilot Inbox.
- **Firebase Firestore Backend**: Swap `storage.py` internals from `data/users/<uid>/*.json` to Firestore subcollections (`users/{uid}/...`) with zero changes to `app.py` or the frontend.

---

## 3-Minute Demo Script

1. **0:00 – 0:30 | Login First & Demo Isolation**
   - Open `http://127.0.0.1:8000`. Show that **only** the clean Login screen appears (no leaked tasks or fake data).
   - Click **Try demo** to show the `DEMO DATA, not saved` banner, realistic tasks, grey meetings, blue focus blocks, and project memory. Click **Sign in** to return to Login.
2. **0:30 – 1:15 | Per-User Login & Profile Settings**
   - Sign in with **Continue with Google** (or **Local profile**). Point out the clean empty states guiding a brand-new user.
   - Click the top-right profile avatar to open **Profile & Settings**: adjust work hours (e.g., `09:30`–`17:30`), focus block length (`45` min), max focus hours (`4`), toggle **Dark theme**, and click **Save Settings & Re-plan**.
3. **1:15 – 2:15 | Inbox Capture, Review & Dedupe**
   - Go to **Inbox**, select **AI chat** (or upload a `.json` chat export / `.ics` calendar file), enter a project name, click a Quick sample or paste notes, and press **Process**.
   - Edit a draft task's title/minutes in **Review Before Saving**, remove one draft if desired, and click **Confirm & Save**.
   - Click **Process** again on the exact same text to show automatic hash deduplication preventing duplicate tasks.
4. **2:15 – 3:00 | Dynamic Re-plan & Portable Memory**
   - Open **Tasks**, mark a top task **Slipped**, and switch to **Today** to see focus blocks automatically re-packed around meetings (with an overload alert if open work exceeds your daily focus cap).
   - Open **Memory**, click **Copy context** on a project card, and show the ready-to-paste Markdown summary containing running decisions and open tasks for your next AI chat.
