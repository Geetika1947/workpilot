<!--
================================================================================
File: PROMPTS.md
Project: WorkPilot (AI Work Planner)
Purpose:
    Chronological log for recording user prompts used throughout the design,
    scaffolding, and feature development of WorkPilot. Keeping a structured
    prompt history makes iterative AI-assisted engineering reproducible and
    easy to audit.
================================================================================
-->

# WorkPilot — Prompt Log

Record prompts given during the development of WorkPilot below in chronological order.

---

## Prompt 001 — Initial Project Scaffolding

> I am building "WorkPilot", an AI work planner, in this folder. Use only Google AI tools: the google-genai SDK with Gemini models. Create these files in the project root:
>
> Design.md with rules: one file per feature; docstrings on every function; a long comment at the top of each file; keep Design.md updated with every feature; log all function calls and every Gemini call (model, prompt, config, output) to logs/gemini_calls.jsonl; keep model names and config only in config.py; never hardcode, print or log the API key; read GEMINI_API_KEY from .env; retry Gemini calls on 503 with exponential backoff.
> config.py with MODEL_NAME = "MODEL_ID_HERE" and a function that loads the API key from .env.
> gemini_client.py, a wrapper around google-genai that sends a prompt, retries on 503, and logs each call (never the key).
> list_models.py that prints all available model names for my key.
> smoke_test.py that asks the model to reply "ok" and prints it.
> PROMPTS.md for recording my prompts.
> Add logs/ to .gitignore. Do not print my API key. Create the files only, do not run them. Tell me what you created.

---

## Prompt 002 — Web Frontend (Stitch UI), FastAPI Server, Local JSON Storage & Seed Data

> Read Design.md. Look at all files in the folder stitch_workpilot_ai_command_center/ (my Stitch UI export). Build the web frontend in static/ matching that design closely. Four screens with left nav: Inbox (paste box with source selector AI chat / Email / Meeting notes, file upload, Process button), Tasks (title, deadline, priority badge, source, Done and Slipped buttons), Today (timeline 9 AM to 6 PM, meetings grey, focus blocks blue, Re-plan button), Memory (project summaries, Copy context button). Plain HTML, CSS and vanilla JS, no build step. Create app.py (FastAPI) serving static/ plus /api/... endpoints. Create storage.py that saves tasks, plans and memory to local JSON in data/, with clear functions so I can swap to Firebase Firestore later. Create models.py with the Task shape: id, title, deadline, priority, source, project, status, estimated_minutes. Seed data/ with realistic fake tasks, meetings and memory so the UI works now. One file per feature. Update Design.md and PROMPTS.md. Do not print my API key. Tell me how to run it.

---

## Prompt 003 — Dynamic Per-User App (Phases 1–6: Auth, Settings, Inbox Review/Dedupe, Gemini Agents, Google Connectors & README)

> Read Design.md and PROMPTS.md first. I am building WorkPilot, an AI command center that turns AI chats, emails and meeting notes into a planned workday. The UI in static/ currently runs on a fixed static dataset. Make it a real, dynamic, per-user app. Use only Google tools (Gemini API via google-genai, Firebase Auth, Google APIs). Keep one file per feature, docstrings everywhere, all model names and config in config.py, log every Gemini call to logs/gemini_calls.jsonl. Never hardcode, print or log any key or secret. Everything secret comes from .env. Create .env.example listing every variable with empty values. Work in the phases below, and keep the app runnable after each phase.
>
> Phase 1: Login first (Continue with Google via Firebase Auth + /api/config + backend ID token verification, Local profile fallback, Try demo from data/demo/ with "DEMO DATA, not saved" banner, empty states for new users, per-user storage under data/users/<uid>/).
> Phase 2: Profile and settings (profile drawer, timezone Asia/Kolkata, work hours, focus/break lengths, max focus hours, default priority, overload alert, light/dark theme, Connected sources, Log out, Delete my WorkPilot data with confirm step; Planner reads profile settings).
> Phase 3: Inbox input system (source selector, project name, .json/.txt/.md/.ics parsing, Process -> review/edit/remove/confirm before saving, hash/message-ID dedupe).
> Phase 4: Gemini agents (MODEL_NAME = gemini-4-neon with automatic fallback to FALLBACK_MODEL; extractor.py with response schema, planner.py mostly plain Python, memory_agent.py running per-project summary fed into Extractor + Copy context).
> Phase 5: Optional minimal-scope Google Calendar (read-only), Gmail (read-only Fetch recent emails), and Google Tasks (Push to Google Tasks).
> Phase 6: README.md in plain English (problem, Connect/Capture/Plan/Learn diagram, file table, Google tools, PowerShell setup & .env, known limits & roadmap, 3-minute demo script). Update Design.md and PROMPTS.md. Make sure .env and data/users/ are in .gitignore.

---

## Prompt Template

```markdown
## Prompt NNN — <Short Title>

> <Paste exact prompt here>
```
