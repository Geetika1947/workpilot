# ==============================================================================
# File: inbox_processor.py
# Project: WorkPilot (AI Work Planner)
# Purpose:
#     Processes raw text and uploaded files submitted from the Inbox screen
#     across the three supported channels: 'AI chat', 'Email', and
#     'Meeting notes'.
#
# How It Works:
#     1. Combines pasted text and uploaded file text into a structured prompt.
#     2. Calls Gemini via gemini_client.send_prompt using centralized settings
#        from config.py (with automatic 503 exponential backoff and JSONL
#        logging to logs/gemini_calls.jsonl, never exposing GEMINI_API_KEY).
#     3. Falls back cleanly to a deterministic local parser if Gemini is
#        unreachable (for example in an offline environment) so the Inbox UI
#        remains responsive under all conditions.
#     4. Persists newly extracted Task objects, updates ProjectMemory in data/,
#        and triggers planner.replan_today().
# ==============================================================================

from __future__ import annotations

import json
import re
from typing import Any

import config
import gemini_client
from gemini_client import logged_call
from models import (
    InboxProcessRequest,
    ProjectMemory,
    Task,
    TaskSource,
    generate_task_id,
    normalize_priority,
    normalize_source,
)
import planner
import storage


@logged_call()
def _build_extraction_prompt(
    source: TaskSource,
    combined_content: str,
    existing_projects: list[str],
) -> str:
    """Build the Gemini prompt requesting structured task and memory extraction.

    Args:
        source: Selected Inbox channel ('AI chat', 'Email', or 'Meeting notes').
        combined_content: Combined pasted text and uploaded file contents.
        existing_projects: Known project names so tasks align with existing memory.

    Returns:
        Formatted prompt string instructing Gemini to return strict JSON.
    """
    projects_hint = ", ".join(existing_projects) if existing_projects else "General"
    return (
        "You are WorkPilot, an AI work planner. Extract actionable tasks and a "
        f"project memory update from the following {source} input.\n"
        f"Known projects (reuse one when relevant, or create a concise project name): {projects_hint}\n\n"
        "Return ONLY valid JSON matching this exact structure:\n"
        "{\n"
        '  "tasks": [\n'
        "    {\n"
        '      "title": "Actionable task title",\n'
        '      "deadline": "Human-readable deadline e.g. Today, 4:00 PM or Tomorrow, 11:00 AM",\n'
        '      "priority": "high | medium | low",\n'
        '      "project": "Project name",\n'
        '      "estimated_minutes": 30\n'
        "    }\n"
        "  ],\n"
        '  "memory": {\n'
        '    "project": "Primary project name",\n'
        '    "summary": "1-2 sentence synthesis of context from this input",\n'
        '    "key_decision": "Single key takeaway or commitment",\n'
        '    "next_milestone": "Upcoming milestone or deadline"\n'
        "  }\n"
        "}\n\n"
        f"--- INPUT ({source}) ---\n{combined_content}\n--- END INPUT ---"
    )


@logged_call()
def _strip_json_fences(raw_text: str) -> str:
    """Remove optional Markdown code fences around a JSON model response.

    Args:
        raw_text: Raw text returned by Gemini.

    Returns:
        Cleaned JSON string ready for json.loads.
    """
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


@logged_call()
def _heuristic_extract(
    source: TaskSource,
    combined_content: str,
    existing_projects: list[str],
) -> dict[str, Any]:
    """Deterministically extract tasks and memory when Gemini is unavailable.

    Splits bullet lines or action sentences, detects urgency keywords, time
    estimates, deadlines, and project names so Inbox processing always works.

    Args:
        source: Selected Inbox source channel.
        combined_content: Combined pasted text and file text.
        existing_projects: Known project names for keyword matching.

    Returns:
        Dictionary with 'tasks' list and 'memory' summary object.
    """
    default_project = existing_projects[0] if existing_projects else "Inbox Triage"
    lowered_full = combined_content.lower()
    for project in existing_projects:
        if project.lower() in lowered_full:
            default_project = project
            break
        for token in project.lower().split():
            if len(token) >= 5 and token in lowered_full:
                default_project = project
                break

    action_verbs = (
        "todo",
        "action",
        "need to",
        "please",
        "finalize",
        "review",
        "send",
        "draft",
        "update",
        "fix",
        "prepare",
        "approve",
        "ship",
        "schedule",
        "follow up",
        "verify",
        "write",
    )

    candidate_lines: list[str] = []
    for raw_line in combined_content.splitlines():
        line = re.sub(r"^[\s\-\*\u2022\d\.\)\[\]xX]+", "", raw_line).strip()
        if len(line) < 8:
            continue
        lower_line = line.lower()
        if lower_line.startswith(("from:", "to:", "date:", "subject:", "attendees:")):
            continue
        if any(verb in lower_line for verb in action_verbs) or raw_line.lstrip().startswith(
            ("-", "*", "1.", "2.", "3.", "[ ]")
        ):
            candidate_lines.append(line)

    if not candidate_lines:
        first_sentence = re.split(r"(?<=[.!?])\s+", combined_content.strip())[0].strip()
        candidate_lines = [first_sentence[:140] or "Review processed inbox note"]

    extracted_tasks: list[dict[str, Any]] = []
    for line in candidate_lines[:5]:
        lower_line = line.lower()
        if any(w in lower_line for w in ("urgent", "asap", "critical", "blocker", "high", "vp", "today")):
            priority = "high"
        elif any(w in lower_line for w in ("low", "later", "nice to have", "next week")):
            priority = "low"
        else:
            priority = "medium"

        est_minutes = 45 if priority == "high" else 30
        min_match = re.search(r"(\d+)\s*(?:m|min|mins|minutes)\b", lower_line)
        hr_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:h|hr|hrs|hour|hours)\b", lower_line)
        if min_match:
            est_minutes = max(15, min(240, int(min_match.group(1))))
        elif hr_match:
            est_minutes = max(15, min(240, int(float(hr_match.group(1)) * 60)))

        deadline = "Today, 5:00 PM"
        deadline_match = re.search(
            r"\b((?:today|tomorrow|friday|monday|eod)(?:[^.,;]{0,18})?|\d{1,2}(?::\d{2})?\s*(?:am|pm))\b",
            line,
            flags=re.IGNORECASE,
        )
        if deadline_match:
            matched = deadline_match.group(1).strip()
            deadline = matched[0].upper() + matched[1:]

        title = line[0].upper() + line[1:]
        if len(title) > 120:
            title = title[:117].rstrip() + "..."

        extracted_tasks.append(
            {
                "title": title,
                "deadline": deadline,
                "priority": priority,
                "project": default_project,
                "estimated_minutes": est_minutes,
            }
        )

    snippet = " ".join(combined_content.strip().split())
    summary_text = snippet[:220] + ("..." if len(snippet) > 220 else "")
    return {
        "tasks": extracted_tasks,
        "memory": {
            "project": default_project,
            "summary": f"Captured from {source}: {summary_text}",
            "key_decision": f"Extracted {len(extracted_tasks)} actionable item(s) from {source}.",
            "next_milestone": extracted_tasks[0]["deadline"],
        },
    }


@logged_call()
def _slugify_project(project_name: str) -> str:
    """Create a clean memory ID slug from a project display name.

    Args:
        project_name: Human-readable project title.

    Returns:
        Lowercase hyphenated identifier prefixed with 'mem-'.
    """
    slug = re.sub(r"[^a-z0-9]+", "-", project_name.lower()).strip("-")
    return f"mem-{slug or 'general'}"


@logged_call()
def process_inbox_submission(request: InboxProcessRequest) -> dict[str, Any]:
    """Extract tasks and project memory from an Inbox text/file submission.

    Args:
        request: Validated InboxProcessRequest with source, text, and optional
            uploaded file name/content.

    Returns:
        Dictionary containing 'created_tasks', 'updated_memory', 'plan', and
        'engine' ('gemini' or 'local_fallback').

    Raises:
        ValueError: If both pasted text and uploaded file content are empty.
    """
    source = normalize_source(request.source)
    segments: list[str] = []
    if request.text and request.text.strip():
        segments.append(request.text.strip())
    if request.file_content and request.file_content.strip():
        header = f"[Uploaded file: {request.file_name or 'attachment.txt'}]"
        segments.append(f"{header}\n{request.file_content.strip()}")

    combined_content = "\n\n".join(segments).strip()
    if not combined_content:
        raise ValueError("Please paste text or attach a non-empty file to process.")

    existing_memories = storage.list_memory()
    existing_projects = [mem.project for mem in existing_memories]

    engine_used = "gemini"
    parsed_payload: dict[str, Any]
    try:
        prompt = _build_extraction_prompt(source, combined_content, existing_projects)
        raw_response = gemini_client.send_prompt(
            prompt=prompt,
            model=config.MODEL_NAME,
            generation_config=config.JSON_GENERATION_CONFIG,
        )
        parsed_payload = json.loads(_strip_json_fences(raw_response))
        if not isinstance(parsed_payload, dict) or not parsed_payload.get("tasks"):
            parsed_payload = _heuristic_extract(source, combined_content, existing_projects)
            engine_used = "local_fallback"
    except Exception:
        parsed_payload = _heuristic_extract(source, combined_content, existing_projects)
        engine_used = "local_fallback"

    raw_tasks = parsed_payload.get("tasks") or []
    created_tasks: list[Task] = []
    for item in raw_tasks:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        raw_est = item.get("estimated_minutes", 30)
        try:
            estimated_minutes = max(5, min(480, int(raw_est)))
        except (TypeError, ValueError):
            estimated_minutes = 30

        new_task = Task(
            id=generate_task_id(),
            title=title,
            deadline=str(item.get("deadline") or "Today, 5:00 PM").strip(),
            priority=normalize_priority(str(item.get("priority") or "medium")),
            source=source,
            project=str(item.get("project") or "General").strip() or "General",
            status="todo",
            estimated_minutes=estimated_minutes,
        )
        created_tasks.append(new_task)

    for task in reversed(created_tasks):
        storage.save_task(task)

    mem_data = parsed_payload.get("memory") or {}
    target_project = (
        str(mem_data.get("project") or "").strip()
        or (created_tasks[0].project if created_tasks else "General")
    )
    existing_match = next(
        (m for m in existing_memories if m.project.lower() == target_project.lower()),
        None,
    )
    new_decision = str(mem_data.get("key_decision") or "").strip()
    if existing_match is not None:
        decisions = list(existing_match.key_decisions)
        if new_decision and new_decision not in decisions:
            decisions.insert(0, new_decision)
        updated_memory = existing_match.model_copy(
            update={
                "status": "Updated via Inbox",
                "updated_at": "Just now",
                "summary": str(mem_data.get("summary") or existing_match.summary).strip(),
                "key_decisions": decisions[:5],
                "next_milestone": str(
                    mem_data.get("next_milestone") or existing_match.next_milestone
                ).strip(),
            }
        )
    else:
        updated_memory = ProjectMemory(
            id=_slugify_project(target_project),
            project=target_project,
            status="New Workstream",
            updated_at="Just now",
            summary=str(
                mem_data.get("summary")
                or f"Synthesized from {source} with {len(created_tasks)} task(s)."
            ).strip(),
            key_decisions=[new_decision] if new_decision else [],
            stakeholders=[source],
            next_milestone=str(mem_data.get("next_milestone") or "Today, 5:00 PM").strip(),
        )
    storage.upsert_project_memory(updated_memory)
    updated_plan = planner.replan_today()

    return {
        "engine": engine_used,
        "created_tasks": [t.model_dump() for t in created_tasks],
        "updated_memory": updated_memory.model_dump(),
        "today": updated_plan.model_dump(),
    }
