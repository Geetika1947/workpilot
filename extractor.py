# ==============================================================================
# File: extractor.py
# Project: WorkPilot (AI Work Planner)
# Purpose:
#     Phase 4 Gemini Extractor Agent: takes raw text (from AI chats, emails,
#     or meeting notes), the user's timezone, default priority, optional project
#     name, and running project memory from memory_agent.py, and returns
#     structured task drafts (title, deadline, priority, source, project,
#     estimated_minutes, decisions) for user review before saving.
#
# Model Policy:
#     Uses config.MODEL_NAME via gemini_client.send_structured_prompt with
#     ExtractionResponseSchema and automatic fallback to config.FALLBACK_MODEL.
#     Falls back gracefully to a local heuristic parser only if all Gemini calls
#     fail (for example offline), so the UI never crashes.
# ==============================================================================

from __future__ import annotations

from datetime import datetime
import json
import re
from typing import Any
from zoneinfo import ZoneInfo

import gemini_client
from gemini_client import logged_call
import memory_agent
from models import (
    ExtractionResponseSchema,
    TaskPriority,
    TaskSource,
    normalize_priority,
    normalize_source,
)
import storage


@logged_call()
def _build_extractor_prompt(
    *,
    source: TaskSource,
    raw_text: str,
    project_hint: str,
    user_tz: str,
    default_priority: TaskPriority,
    prior_memory_context: str,
) -> str:
    """Construct the Gemini prompt for schema-constrained task extraction.

    Args:
        source: Source channel ('AI chat', 'Email', or 'Meeting notes').
        raw_text: Parsed input text.
        project_hint: Optional user-entered project name.
        user_tz: User's configured IANA timezone (e.g. 'Asia/Kolkata').
        default_priority: User's default task priority from settings.
        prior_memory_context: Running per-project summaries from memory_agent.

    Returns:
        Prompt string instructing Gemini to extract structured tasks & decisions.
    """
    try:
        now_local = datetime.now(ZoneInfo(user_tz)).strftime("%A, %Y-%m-%d %H:%M %Z")
    except Exception:
        now_local = datetime.now().strftime("%A, %Y-%m-%d %H:%M")

    project_instruction = (
        f"Prefer project name '{project_hint}' unless the text clearly names another project."
        if project_hint
        else "Match an existing project from memory when relevant, otherwise pick a concise 2-4 word project name."
    )

    return (
        "You are WorkPilot's Extractor agent. Convert raw unstructured work input into "
        "clear, actionable tasks and key decisions.\n"
        f"Current local time ({user_tz}): {now_local}\n"
        f"Input source channel: {source}\n"
        f"Default priority when urgency is vague: {default_priority}\n"
        f"{project_instruction}\n\n"
        "Guidelines:\n"
        "- Tolerate vague, messy, or informal input; infer realistic concise titles and time estimates (15-180 min).\n"
        "- Express deadlines clearly in the user's timezone (e.g. 'Today, 4:00 PM' or 'Tomorrow, 11:00 AM').\n"
        "- Always set each task's `source` field strictly to one of: 'AI chat', 'Email', 'Meeting notes'.\n"
        "- Capture concrete agreements or conclusions in `decisions`.\n\n"
        f"--- EXISTING PROJECT MEMORY ---\n{prior_memory_context}\n--- END MEMORY ---\n\n"
        f"--- RAW INPUT ({source}) ---\n{raw_text[:12000]}\n--- END INPUT ---"
    )


@logged_call()
def _heuristic_extract_drafts(
    *,
    source: TaskSource,
    raw_text: str,
    project_hint: str,
    default_priority: TaskPriority,
) -> dict[str, Any]:
    """Deterministic fallback extractor when Gemini is unreachable.

    Args:
        source: Source channel.
        raw_text: Combined plain-text input.
        project_hint: Optional project name.
        default_priority: Fallback priority from user settings.

    Returns:
        Dictionary matching ExtractionResponseSchema fields.
    """
    project = project_hint.strip() or "General"
    decisions: list[str] = []
    candidate_lines: list[str] = []

    for raw_line in raw_text.splitlines():
        cleaned = re.sub(r"^[\s\-\*\u2022\d\.\)\[\]xX]+", "", raw_line).strip()
        if len(cleaned) < 6:
            continue
        low = cleaned.lower()
        if low.startswith(("from:", "to:", "date:", "subject:", "attendees:")):
            continue
        if low.startswith(("decision:", "agreed", "decided:")):
            decisions.append(cleaned)
            continue
        candidate_lines.append(cleaned)

    if not candidate_lines:
        candidate_lines = [raw_text.strip()[:120] or "Review captured inbox note"]

    tasks: list[dict[str, Any]] = []
    for line in candidate_lines[:6]:
        low = line.lower()
        if any(w in low for w in ("urgent", "asap", "critical", "blocker", "high", "vp")):
            priority = "high"
        elif any(w in low for w in ("low", "later", "nice to have", "next week")):
            priority = "low"
        else:
            priority = default_priority

        est_minutes = 45 if priority == "high" else 30
        min_match = re.search(r"(\d+)\s*(?:m|min|mins|minutes)\b", low)
        hr_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:h|hr|hrs|hour|hours)\b", low)
        if min_match:
            est_minutes = max(15, min(240, int(min_match.group(1))))
        elif hr_match:
            est_minutes = max(15, min(240, int(float(hr_match.group(1)) * 60)))

        deadline = "Today, 5:00 PM"
        dl_match = re.search(
            r"\b((?:today|tomorrow|friday|monday|eod)(?:[^.,;]{0,18})?|\d{1,2}(?::\d{2})?\s*(?:am|pm))\b",
            line,
            flags=re.IGNORECASE,
        )
        if dl_match:
            matched = dl_match.group(1).strip()
            deadline = matched[0].upper() + matched[1:]

        title = line[0].upper() + line[1:]
        if len(title) > 120:
            title = title[:117].rstrip() + "..."

        tasks.append(
            {
                "title": title,
                "deadline": deadline,
                "priority": priority,
                "source": source,
                "project": project,
                "estimated_minutes": est_minutes,
                "decisions": [],
            }
        )

    snippet = " ".join(raw_text.strip().split())
    return {
        "tasks": tasks,
        "decisions": decisions[:5],
        "project_summary": f"Synthesized from {source}: {snippet[:200]}",
        "next_milestone": tasks[0]["deadline"] if tasks else "",
    }


@logged_call()
def extract_tasks_for_review(
    uid: str,
    *,
    source: TaskSource,
    raw_text: str,
    project_hint: str = "",
) -> dict[str, Any]:
    """Run the Gemini Extractor Agent and return editable draft tasks for review.

    Does NOT persist tasks to storage; the user edits, removes, or confirms
    the returned drafts in the Inbox review panel first.

    Args:
        uid: Authenticated user ID.
        source: Source channel ('AI chat', 'Email', or 'Meeting notes').
        raw_text: Parsed plain-text content.
        project_hint: Optional project name entered by the user.

    Returns:
        Dictionary with 'draft_tasks', 'decisions', 'project_summary',
        'next_milestone', and 'engine' (model ID or 'local_fallback').
    """
    settings = storage.get_settings(uid)
    clean_source = normalize_source(source)
    prior_memory = memory_agent.build_extractor_memory_context(uid, project_hint)

    prompt = _build_extractor_prompt(
        source=clean_source,
        raw_text=raw_text,
        project_hint=project_hint.strip(),
        user_tz=settings.timezone,
        default_priority=settings.default_task_priority,
        prior_memory_context=prior_memory,
    )

    engine_used = "local_fallback"
    parsed_data: dict[str, Any]
    try:
        raw_json, model_used = gemini_client.send_structured_prompt(
            prompt=prompt,
            response_schema=ExtractionResponseSchema,
        )
        validated = ExtractionResponseSchema.model_validate(json.loads(raw_json))
        parsed_data = validated.model_dump()
        engine_used = model_used
        if not parsed_data.get("tasks"):
            parsed_data = _heuristic_extract_drafts(
                source=clean_source,
                raw_text=raw_text,
                project_hint=project_hint,
                default_priority=settings.default_task_priority,
            )
            engine_used = "local_fallback"
    except Exception:
        parsed_data = _heuristic_extract_drafts(
            source=clean_source,
            raw_text=raw_text,
            project_hint=project_hint,
            default_priority=settings.default_task_priority,
        )

    normalized_tasks: list[dict[str, Any]] = []
    for item in parsed_data.get("tasks", []):
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        try:
            est = max(5, min(480, int(item.get("estimated_minutes") or 30)))
        except (TypeError, ValueError):
            est = 30
        normalized_tasks.append(
            {
                "title": title,
                "deadline": str(item.get("deadline") or "Today, 5:00 PM").strip(),
                "priority": normalize_priority(item.get("priority"), default=settings.default_task_priority),
                "source": clean_source,
                "project": (str(item.get("project") or project_hint or "General").strip() or "General"),
                "estimated_minutes": est,
                "decisions": [str(d).strip() for d in (item.get("decisions") or []) if str(d).strip()],
            }
        )

    return {
        "engine": engine_used,
        "draft_tasks": normalized_tasks,
        "decisions": [str(d).strip() for d in (parsed_data.get("decisions") or []) if str(d).strip()],
        "project_summary": str(parsed_data.get("project_summary") or "").strip(),
        "next_milestone": str(parsed_data.get("next_milestone") or "").strip(),
    }
