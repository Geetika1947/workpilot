# ==============================================================================
# File: google_connectors.py
# Project: WorkPilot (AI Work Planner)
# Purpose:
#     Phase 5 optional Google API connectors with minimal OAuth scopes:
#       1. Google Calendar (calendar.readonly) - load today's events into Today.
#       2. Gmail (gmail.readonly) - fetch recent emails & extract reviewable
#          tasks via extractor.py with Gmail message-ID deduplication.
#       3. Google Tasks (tasks) - optional one-way "Push to Google Tasks".
#
# Safety & Resilience:
#     - OAuth access tokens are strictly redacted from logs/gemini_calls.jsonl.
#     - If a source is disconnected, unauthorized, or blocked, returns a clean
#       explanatory error and NEVER fabricates random data.
# ==============================================================================

from __future__ import annotations

import base64
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

import extractor
from gemini_client import logged_call
import inbox_parser
from models import MeetingBlock, Task
import planner
import storage

CALENDAR_EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
GMAIL_MESSAGES_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
GOOGLE_TASKS_INSERT_URL = "https://tasks.googleapis.com/tasks/v1/lists/@default/tasks"


@logged_call(redact_args=frozenset({"access_token"}))
def sync_google_calendar_today(uid: str, access_token: str) -> dict[str, Any]:
    """Fetch today's read-only Google Calendar events and save into Today's plan.

    Args:
        uid: Authenticated user ID.
        access_token: Short-lived Google OAuth access token with calendar.readonly.

    Returns:
        Dictionary containing synced meetings count, meetings, and updated DailyPlan.

    Raises:
        RuntimeError: When Google Calendar API rejects the token or is unreachable.
    """
    settings = storage.get_settings(uid)
    try:
        tz = ZoneInfo(settings.timezone)
    except Exception:
        tz = ZoneInfo("UTC")

    now = datetime.now(tz)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    day_end = day_start + timedelta(days=1)

    headers = {"Authorization": f"Bearer {access_token}"}
    params = {
        "timeMin": day_start.isoformat(),
        "timeMax": day_end.isoformat(),
        "singleEvents": "true",
        "orderBy": "startTime",
        "maxResults": 30,
    }
    try:
        resp = httpx.get(CALENDAR_EVENTS_URL, headers=headers, params=params, timeout=12.0)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        raise RuntimeError(
            "Could not load Google Calendar events. Check Calendar permission in Settings or upload an .ics file in Inbox."
        ) from exc

    meetings: list[MeetingBlock] = []
    for item in data.get("items", []):
        start_iso = (item.get("start") or {}).get("dateTime")
        end_iso = (item.get("end") or {}).get("dateTime")
        if not start_iso or not end_iso:
            continue
        start_dt = datetime.fromisoformat(start_iso.replace("Z", "+00:00")).astimezone(tz)
        end_dt = datetime.fromisoformat(end_iso.replace("Z", "+00:00")).astimezone(tz)
        attendees = [
            (a.get("displayName") or a.get("email", ""))[:2].upper()
            for a in (item.get("attendees") or [])[:4]
            if a.get("displayName") or a.get("email")
        ]
        meetings.append(
            MeetingBlock(
                id=f"gcal-{item.get('id', len(meetings))}",
                title=item.get("summary") or "Untitled Meeting",
                start_time=start_dt.strftime("%H:%M"),
                end_time=end_dt.strftime("%H:%M"),
                location=item.get("location") or "Google Calendar",
                attendees=attendees,
                source="google_calendar",
            )
        )

    storage.save_meetings(uid, meetings)
    settings.connected_sources.google_calendar.enabled = True
    settings.connected_sources.google_calendar.status = f"Connected ({len(meetings)} events today)"
    storage.save_settings(uid, settings)
    updated_plan = planner.replan(uid)
    return {
        "synced_count": len(meetings),
        "meetings": [m.model_dump() for m in meetings],
        "today": updated_plan.model_dump(),
        "settings": settings.model_dump(),
    }


@logged_call()
def _decode_gmail_body(payload: dict[str, Any]) -> str:
    """Extract plain-text snippet or body from a Gmail API message payload.

    Args:
        payload: Gmail message 'payload' dictionary.

    Returns:
        Decoded plain-text string.
    """
    body_data = (payload.get("body") or {}).get("data")
    if body_data:
        try:
            padded = body_data + "=" * (-len(body_data) % 4)
            return base64.urlsafe_b64decode(padded).decode("utf-8", errors="ignore")
        except Exception:
            pass
    for part in payload.get("parts") or []:
        if part.get("mimeType") == "text/plain":
            decoded = _decode_gmail_body(part)
            if decoded:
                return decoded
    return ""


@logged_call(redact_args=frozenset({"access_token"}))
def fetch_recent_gmail_drafts(uid: str, access_token: str, max_results: int = 5) -> dict[str, Any]:
    """Fetch recent read-only Gmail messages and extract reviewable task drafts.

    Deduplicates by Gmail message ID so already-processed emails are skipped.

    Args:
        uid: Authenticated user ID.
        access_token: Short-lived OAuth token with gmail.readonly scope.
        max_results: Maximum recent messages to inspect.

    Returns:
        Dictionary with extracted 'draft_tasks', 'decisions', 'project_summary',
        'source_hash', 'emails_scanned', and 'skipped_duplicates'.

    Raises:
        RuntimeError: If Gmail API returns an error or is unreachable.
    """
    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        list_resp = httpx.get(
            GMAIL_MESSAGES_URL,
            headers=headers,
            params={"maxResults": max_results, "q": "in:inbox -category:promotions"},
            timeout=12.0,
        )
        list_resp.raise_for_status()
        message_refs = list_resp.json().get("messages") or []
    except Exception as exc:
        raise RuntimeError(
            "Could not fetch recent Gmail messages. Check Gmail permission in Settings or paste emails into Inbox."
        ) from exc

    collected_blocks: list[str] = []
    skipped_duplicates = 0
    new_message_ids: list[str] = []

    for ref in message_refs:
        msg_id = str(ref.get("id") or "")
        if not msg_id:
            continue
        msg_hash = inbox_parser.compute_source_hash("Email", "", message_id=msg_id)
        if storage.has_source_hash(uid, msg_hash):
            skipped_duplicates += 1
            continue
        detail_resp = httpx.get(
            f"{GMAIL_MESSAGES_URL}/{msg_id}",
            headers=headers,
            params={"format": "full"},
            timeout=12.0,
        )
        if detail_resp.status_code != 200:
            continue
        msg = detail_resp.json()
        payload = msg.get("payload") or {}
        hdrs = {h["name"].lower(): h["value"] for h in (payload.get("headers") or []) if "name" in h}
        subject = hdrs.get("subject", "(No subject)")
        sender = hdrs.get("from", "Unknown sender")
        body = _decode_gmail_body(payload)[:1000] or msg.get("snippet", "")
        collected_blocks.append(f"From: {sender}\nSubject: {subject}\n{body}")
        new_message_ids.append(msg_id)

    settings = storage.get_settings(uid)
    settings.connected_sources.gmail.enabled = True
    settings.connected_sources.gmail.status = f"Connected ({len(new_message_ids)} new email(s))"
    storage.save_settings(uid, settings)

    if not collected_blocks:
        return {
            "engine": "gmail",
            "draft_tasks": [],
            "decisions": [],
            "project_summary": "",
            "next_milestone": "",
            "source_hash": None,
            "emails_scanned": len(message_refs),
            "skipped_duplicates": skipped_duplicates,
            "settings": settings.model_dump(),
        }

    combined = "\n\n---\n\n".join(collected_blocks)
    batch_hash = inbox_parser.compute_source_hash(
        "Email",
        combined,
        message_id=",".join(sorted(new_message_ids)),
    )
    extracted = extractor.extract_tasks_for_review(
        uid,
        source="Email",
        raw_text=combined,
        project_hint="",
    )
    extracted["source_hash"] = batch_hash
    extracted["emails_scanned"] = len(message_refs)
    extracted["skipped_duplicates"] = skipped_duplicates
    extracted["settings"] = settings.model_dump()
    return extracted


@logged_call(redact_args=frozenset({"access_token"}))
def push_task_to_google_tasks(uid: str, access_token: str, task_id: str) -> dict[str, Any]:
    """Push a single WorkPilot task to the user's default Google Tasks list.

    Args:
        uid: Authenticated user ID.
        access_token: Short-lived OAuth token with tasks scope.
        task_id: WorkPilot Task.id to push.

    Returns:
        Dictionary with updated 'task' and 'google_task_id'.

    Raises:
        ValueError: When task_id does not exist.
        RuntimeError: When Google Tasks API fails or rejects the token.
    """
    tasks = storage.get_tasks(uid)
    target: Task | None = next((t for t in tasks if t.id == task_id), None)
    if target is None:
        raise ValueError(f"Task '{task_id}' not found.")

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    body = {
        "title": target.title,
        "notes": f"Project: {target.project} | Priority: {target.priority} | Deadline: {target.deadline} | Est: {target.estimated_minutes}m (WorkPilot)",
    }
    try:
        resp = httpx.post(GOOGLE_TASKS_INSERT_URL, headers=headers, json=body, timeout=12.0)
        resp.raise_for_status()
        created = resp.json()
    except Exception as exc:
        raise RuntimeError(
            "Could not push to Google Tasks. Check Google Tasks permission in Settings."
        ) from exc

    google_task_id = str(created.get("id") or "")
    updated_task = target.model_copy(update={"google_task_id": google_task_id})
    storage.save_task(uid, updated_task)
    settings = storage.get_settings(uid)
    settings.connected_sources.google_tasks.enabled = True
    settings.connected_sources.google_tasks.status = "Connected"
    storage.save_settings(uid, settings)

    return {
        "task": updated_task.model_dump(),
        "google_task_id": google_task_id,
        "settings": settings.model_dump(),
    }
