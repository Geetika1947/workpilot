# ==============================================================================
# File: app.py
# Project: WorkPilot (AI Work Planner)
# Purpose:
#     FastAPI application serving the zero-build Stitch frontend in static/
#     and authenticated per-user /api/... endpoints across all 5 runtime phases:
#       - Phase 1: /api/config, /api/auth/local, token-verified /api/... routes,
#                  isolated Demo mode (data/demo/) vs per-user data/users/<uid>/
#       - Phase 2: /api/profile (GET/PUT), /api/user/data (DELETE)
#       - Phase 3: /api/inbox/extract (parse .json/.txt/.md/.ics + dedupe +
#                  reviewable drafts) & /api/inbox/confirm
#       - Phase 4: Gemini agents (extractor.py, planner.py, memory_agent.py)
#                  plus live Tasks (add, Done, Slipped auto-replan)
#       - Phase 5: Optional minimal-scope Google Calendar, Gmail & Tasks routes
#
# Security Invariants:
#     - Every protected /api/... route enforces auth.get_current_user.
#     - Secrets from .env are never returned by /api/config or logged.
# ==============================================================================

from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

import auth
import config
import extractor
from gemini_client import logged_call
import google_connectors
import inbox_parser
import memory_agent
from models import (
    GoogleAccessTokenRequest,
    GoogleTaskPushRequest,
    InboxConfirmRequest,
    InboxExtractRequest,
    LocalLoginRequest,
    ProfileSettingsUpdateRequest,
    Task,
    TaskCreateRequest,
    TaskStatusUpdateRequest,
    UserProfile,
    generate_task_id,
)
import planner
import storage

app = FastAPI(
    title=config.APP_TITLE,
    version=config.APP_VERSION,
)


@app.middleware("http")
async def add_coop_header(request: Request, call_next: Any) -> Response:
    """Attach Cross-Origin-Opener-Policy header so Firebase Google popups work cleanly.

    Args:
        request: Incoming FastAPI HTTP request.
        call_next: Next ASGI handler in the middleware chain.

    Returns:
        HTTP response with same-origin-allow-popups COOP header.
    """
    response: Response = await call_next(request)
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
    return response


config.STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(config.STATIC_DIR)), name="static")


@app.get("/favicon.ico", include_in_schema=False)
def serve_favicon() -> Response:
    """Return 204 No Content for browser favicon probes to avoid 404 log noise.

    Returns:
        Empty 204 HTTP response.
    """
    return Response(status_code=204)


@app.get("/", include_in_schema=False)
@logged_call()
def serve_index() -> FileResponse:
    """Serve the single-page WorkPilot HTML shell.

    Returns:
        FileResponse streaming static/index.html.
    """
    index_path = config.STATIC_DIR / "index.html"
    if not index_path.is_file():
        raise HTTPException(status_code=404, detail="Frontend static/index.html not found.")
    return FileResponse(index_path)


# ------------------------------------------------------------------------------
# Phase 1: Public Config & Local Profile Fallback Auth
# ------------------------------------------------------------------------------


@app.get("/api/config")
@logged_call()
def api_public_config() -> dict[str, Any]:
    """Return non-secret Firebase web config and Google OAuth client metadata.

    Returns:
        Public configuration dictionary (never contains API keys or secrets).
    """
    return config.get_public_client_config()


@app.post("/api/auth/local")
@logged_call()
def api_local_login(payload: LocalLoginRequest) -> dict[str, Any]:
    """Authenticate using the fallback Local Profile (name & email) form.

    Args:
        payload: LocalLoginRequest containing display_name and email.

    Returns:
        Signed local session token and UserProfile.
    """
    token, profile = auth.create_local_session_token(
        display_name=payload.display_name,
        email=payload.email,
    )
    return {
        "token": token,
        "profile": profile.model_dump(),
    }


@app.post("/api/demo/reset")
@logged_call()
def api_reset_demo(user: auth.AuthContext = Depends(auth.get_current_user)) -> dict[str, Any]:
    """Reset ephemeral in-memory Demo mutations back to data/demo/ defaults.

    Args:
        user: Verified AuthContext (must be demo mode).

    Returns:
        Fresh bootstrap payload for Demo mode.
    """
    if user.is_demo:
        storage.reset_demo_cache()
    return api_bootstrap(user=user)


# ------------------------------------------------------------------------------
# Phase 1 & 2: Bootstrap, Profile, Settings & Account Data Deletion
# ------------------------------------------------------------------------------


@app.get("/api/bootstrap")
@logged_call()
def api_bootstrap(user: auth.AuthContext = Depends(auth.get_current_user)) -> dict[str, Any]:
    """Load the authenticated user's profile, settings, tasks, today plan, and memory.

    Args:
        user: Verified AuthContext injected from Authorization Bearer token.

    Returns:
        Complete per-user workspace bootstrap payload.
    """
    profile = storage.get_profile(user.uid) or UserProfile(
        uid=user.uid,
        display_name=user.display_name,
        email=user.email,
        photo_url=user.photo_url,
        auth_provider=user.auth_provider,
        email_readonly=user.auth_provider in {"google", "demo"},
    )
    settings = storage.get_settings(user.uid)
    tasks = storage.get_tasks(user.uid)
    meetings = storage.get_meetings(user.uid)
    plan = storage.get_plan(user.uid) or planner.replan(user.uid)
    return {
        "is_demo": user.is_demo,
        "profile": profile.model_dump(),
        "settings": settings.model_dump(),
        "tasks": [t.model_dump() for t in tasks],
        "today": plan.model_dump(),
        "meetings": [m.model_dump() for m in meetings],
        "memory": memory_agent.build_enriched_memory_payload(user.uid),
    }


@app.get("/api/profile")
@logged_call()
def api_get_profile(user: auth.AuthContext = Depends(auth.get_current_user)) -> dict[str, Any]:
    """Return the authenticated user's profile and settings.

    Args:
        user: Verified AuthContext.

    Returns:
        Dictionary with 'profile' and 'settings'.
    """
    profile = storage.get_profile(user.uid) or UserProfile(
        uid=user.uid,
        display_name=user.display_name,
        email=user.email,
        photo_url=user.photo_url,
        auth_provider=user.auth_provider,
        email_readonly=user.auth_provider in {"google", "demo"},
    )
    settings = storage.get_settings(user.uid)
    return {
        "profile": profile.model_dump(),
        "settings": settings.model_dump(),
    }


@app.put("/api/profile")
@logged_call()
def api_update_profile(
    payload: ProfileSettingsUpdateRequest,
    user: auth.AuthContext = Depends(auth.get_current_user),
) -> dict[str, Any]:
    """Save edited profile & settings for the user and re-plan Today's schedule.

    Keeps Google-authenticated email read-only.

    Args:
        payload: ProfileSettingsUpdateRequest with profile fields & UserSettings.
        user: Verified AuthContext.

    Returns:
        Updated profile, settings, and recomputed Today DailyPlan.
    """
    existing = storage.get_profile(user.uid)
    is_google = (existing.auth_provider if existing else user.auth_provider) == "google"
    resolved_email = (existing.email if existing and is_google else payload.email.strip())

    updated_profile = UserProfile(
        uid=user.uid,
        display_name=payload.display_name.strip(),
        email=resolved_email,
        photo_url=payload.photo_url.strip(),
        auth_provider=existing.auth_provider if existing else user.auth_provider,
        email_readonly=is_google or user.is_demo,
    )
    storage.save_profile(user.uid, updated_profile)
    storage.save_settings(user.uid, payload.settings)
    updated_plan = planner.replan(user.uid)
    return {
        "profile": updated_profile.model_dump(),
        "settings": payload.settings.model_dump(),
        "today": updated_plan.model_dump(),
    }


@app.delete("/api/user/data")
@logged_call()
def api_delete_user_data(user: auth.AuthContext = Depends(auth.get_current_user)) -> dict[str, Any]:
    """Permanently delete the authenticated user's WorkPilot data directory.

    Args:
        user: Verified AuthContext.

    Returns:
        Confirmation object indicating deletion status.
    """
    storage.delete_user_data(user.uid)
    return {"deleted": True, "is_demo": user.is_demo}


# ------------------------------------------------------------------------------
# Phase 3 & 4: Inbox Parse, Dedupe, Extract (Review) & Confirm
# ------------------------------------------------------------------------------


@app.post("/api/inbox/extract")
@logged_call()
def api_inbox_extract(
    payload: InboxExtractRequest,
    user: auth.AuthContext = Depends(auth.get_current_user),
) -> dict[str, Any]:
    """Parse pasted text / uploaded file (.json, .txt, .md, .ics) and extract drafts.

    Checks dedupe hash before returning drafts. If an .ics file is uploaded,
    its calendar events are imported into Today's meetings immediately.

    Args:
        payload: InboxExtractRequest.
        user: Verified AuthContext.

    Returns:
        Draft tasks for user review, dedupe status, imported calendar count,
        and refreshed Today plan when calendar events were added.

    Raises:
        HTTPException: 400 if both text and file_content are empty.
    """
    settings = storage.get_settings(user.uid)
    parsed = inbox_parser.parse_inbox_payload(
        text=payload.text,
        file_name=payload.file_name,
        file_content=payload.file_content,
        user_tz=settings.timezone,
    )
    combined_text = parsed["combined_text"]
    cal_events = parsed["calendar_events"]

    if not combined_text and not cal_events:
        raise HTTPException(
            status_code=400,
            detail="Please paste text or upload a .json, .txt, .md, or .ics file first.",
        )

    imported_meetings = 0
    updated_plan = None
    if cal_events:
        existing_meetings = storage.get_meetings(user.uid)
        existing_keys = {(m.title.lower(), m.start_time, m.end_time) for m in existing_meetings}
        merged = list(existing_meetings)
        for ev in cal_events:
            key = (ev.title.lower(), ev.start_time, ev.end_time)
            if key not in existing_keys:
                merged.append(ev)
                existing_keys.add(key)
                imported_meetings += 1
        storage.save_meetings(user.uid, merged)
        updated_plan = planner.replan(user.uid)

    source_hash = inbox_parser.compute_source_hash(
        source=payload.source,
        text=combined_text,
        message_id=payload.message_id,
    )
    if storage.has_source_hash(user.uid, source_hash):
        return {
            "duplicate": True,
            "message": "This exact input was already processed. No duplicate tasks were created.",
            "source_hash": source_hash,
            "draft_tasks": [],
            "decisions": [],
            "project_summary": "",
            "next_milestone": "",
            "imported_meetings": imported_meetings,
            "today": updated_plan.model_dump() if updated_plan else None,
        }

    extracted = extractor.extract_tasks_for_review(
        user.uid,
        source=payload.source,
        raw_text=combined_text,
        project_hint=payload.project,
    )
    return {
        "duplicate": False,
        "engine": extracted["engine"],
        "source_hash": source_hash,
        "draft_tasks": extracted["draft_tasks"],
        "decisions": extracted["decisions"],
        "project_summary": extracted["project_summary"],
        "next_milestone": extracted["next_milestone"],
        "imported_meetings": imported_meetings,
        "today": updated_plan.model_dump() if updated_plan else None,
    }


@app.post("/api/inbox/confirm")
@logged_call()
def api_inbox_confirm(
    payload: InboxConfirmRequest,
    user: auth.AuthContext = Depends(auth.get_current_user),
) -> dict[str, Any]:
    """Persist user-reviewed Inbox drafts, update Memory, and re-plan Today.

    Args:
        payload: InboxConfirmRequest containing edited/approved draft tasks.
        user: Verified AuthContext.

    Returns:
        Created tasks, full refreshed task list, updated Today plan, and Memory.
    """
    if payload.source_hash and storage.has_source_hash(user.uid, payload.source_hash):
        return {
            "duplicate": True,
            "created_tasks": [],
            "tasks": [t.model_dump() for t in storage.get_tasks(user.uid)],
            "today": (storage.get_plan(user.uid) or planner.replan(user.uid)).model_dump(),
            "memory": memory_agent.build_enriched_memory_payload(user.uid),
        }

    created: list[Task] = []
    for draft in payload.tasks:
        new_task = Task(
            id=generate_task_id(),
            title=draft.title.strip(),
            deadline=draft.deadline.strip() or "Today, 5:00 PM",
            priority=draft.priority,
            source=draft.source,
            project=draft.project.strip() or "General",
            status="todo",
            estimated_minutes=draft.estimated_minutes,
            decisions=draft.decisions,
            source_hash=payload.source_hash,
        )
        created.append(new_task)

    for task in reversed(created):
        storage.save_task(user.uid, task)

    if payload.source_hash:
        storage.record_source_hash(
            user.uid,
            source_hash=payload.source_hash,
            source=payload.source,
            task_count=len(created),
        )

    memory_agent.update_project_memory_from_confirmation(
        user.uid,
        confirmed_tasks=created,
        decisions=payload.decisions,
        project_summary=payload.project_summary,
        next_milestone=payload.next_milestone,
        source=payload.source,
    )
    updated_plan = planner.replan(user.uid)
    return {
        "duplicate": False,
        "created_tasks": [t.model_dump() for t in created],
        "tasks": [t.model_dump() for t in storage.get_tasks(user.uid)],
        "today": updated_plan.model_dump(),
        "memory": memory_agent.build_enriched_memory_payload(user.uid),
    }


# ------------------------------------------------------------------------------
# Phase 4: Tasks, Today & Memory Routes
# ------------------------------------------------------------------------------


@app.get("/api/tasks")
@logged_call()
def api_list_tasks(user: auth.AuthContext = Depends(auth.get_current_user)) -> dict[str, Any]:
    """List all tasks belonging to the authenticated user."""
    return {"tasks": [t.model_dump() for t in storage.get_tasks(user.uid)]}


@app.post("/api/tasks")
@logged_call()
def api_create_task(
    payload: TaskCreateRequest,
    user: auth.AuthContext = Depends(auth.get_current_user),
) -> dict[str, Any]:
    """Create a manual task, using Gemini only if priority/estimate are missing.

    Args:
        payload: TaskCreateRequest body.
        user: Verified AuthContext.

    Returns:
        Created task, updated Today plan, and refreshed Memory.
    """
    settings = storage.get_settings(user.uid)
    priority, est_minutes = planner.enrich_missing_task_fields(
        title=payload.title.strip(),
        deadline=payload.deadline.strip() or "Today, 5:00 PM",
        priority=payload.priority,
        estimated_minutes=payload.estimated_minutes,
        default_priority=settings.default_task_priority,
    )
    new_task = Task(
        id=generate_task_id(),
        title=payload.title.strip(),
        deadline=payload.deadline.strip() or "Today, 5:00 PM",
        priority=priority,
        source=payload.source,
        project=payload.project.strip() or "General",
        status="todo",
        estimated_minutes=est_minutes,
    )
    storage.save_task(user.uid, new_task)
    updated_plan = planner.replan(user.uid)
    return {
        "task": new_task.model_dump(),
        "today": updated_plan.model_dump(),
        "memory": memory_agent.build_enriched_memory_payload(user.uid),
    }


@app.patch("/api/tasks/{task_id}")
@logged_call()
def api_update_task_status(
    task_id: str,
    payload: TaskStatusUpdateRequest,
    user: auth.AuthContext = Depends(auth.get_current_user),
) -> dict[str, Any]:
    """Update a task's status; automatically re-plans Today when marked Slipped.

    Args:
        task_id: Target task ID.
        payload: TaskStatusUpdateRequest ('todo', 'done', or 'slipped').
        user: Verified AuthContext.

    Returns:
        Updated task, refreshed Memory, and updated Today plan (always replanned
        when marked Slipped).
    """
    updated = storage.update_task_status(user.uid, task_id=task_id, status=payload.status)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")

    replanned = planner.replan(user.uid) if payload.status == "slipped" else None
    return {
        "task": updated.model_dump(),
        "today": replanned.model_dump() if replanned else None,
        "memory": memory_agent.build_enriched_memory_payload(user.uid),
    }


@app.get("/api/today")
@logged_call()
def api_get_today(user: auth.AuthContext = Depends(auth.get_current_user)) -> dict[str, Any]:
    """Retrieve the authenticated user's active DailyPlan and meetings."""
    plan = storage.get_plan(user.uid) or planner.replan(user.uid)
    meetings = storage.get_meetings(user.uid)
    return {
        "today": plan.model_dump(),
        "meetings": [m.model_dump() for m in meetings],
    }


@app.post("/api/today/replan")
@logged_call()
def api_replan_today(user: auth.AuthContext = Depends(auth.get_current_user)) -> dict[str, Any]:
    """Re-plan Today's timeline using the user's current tasks, meetings, and settings."""
    plan = planner.replan(user.uid)
    return {"today": plan.model_dump()}


@app.get("/api/memory")
@logged_call()
def api_get_memory(user: auth.AuthContext = Depends(auth.get_current_user)) -> dict[str, Any]:
    """Return enriched per-project memory summaries and Copy context strings."""
    return {"memory": memory_agent.build_enriched_memory_payload(user.uid)}


# ------------------------------------------------------------------------------
# Phase 5: Optional Minimal-Scope Google Connections
# ------------------------------------------------------------------------------


@app.post("/api/google/calendar/sync")
@logged_call()
def api_google_calendar_sync(
    payload: GoogleAccessTokenRequest,
    user: auth.AuthContext = Depends(auth.get_current_user),
) -> dict[str, Any]:
    """Load today's read-only Google Calendar events into the Today timeline."""
    if user.is_demo:
        raise HTTPException(status_code=400, detail="Sign in with a real account to connect Google Calendar.")
    try:
        return google_connectors.sync_google_calendar_today(user.uid, payload.access_token)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/google/gmail/fetch")
@logged_call()
def api_google_gmail_fetch(
    payload: GoogleAccessTokenRequest,
    user: auth.AuthContext = Depends(auth.get_current_user),
) -> dict[str, Any]:
    """Fetch recent read-only Gmail messages and extract reviewable task drafts."""
    if user.is_demo:
        raise HTTPException(status_code=400, detail="Sign in with a real account to connect Gmail.")
    try:
        return google_connectors.fetch_recent_gmail_drafts(user.uid, payload.access_token)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/google/tasks/push")
@logged_call()
def api_google_tasks_push(
    payload: GoogleTaskPushRequest,
    user: auth.AuthContext = Depends(auth.get_current_user),
) -> dict[str, Any]:
    """Push a single WorkPilot task to the user's Google Tasks list."""
    if user.is_demo:
        raise HTTPException(status_code=400, detail="Sign in with a real account to push to Google Tasks.")
    try:
        return google_connectors.push_task_to_google_tasks(
            user.uid,
            payload.access_token,
            payload.task_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


if __name__ == "__main__":
    uvicorn.run("app:app", host=config.APP_HOST, port=config.APP_PORT, reload=True)
