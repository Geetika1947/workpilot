# ==============================================================================
# File: memory_agent.py
# Project: WorkPilot (AI Work Planner)
# Purpose:
#     Phase 4 Gemini-backed Memory Agent maintaining running per-project
#     summaries (decisions, open items, context, next milestone) for each user.
#
# Responsibilities:
#     1. Build compact existing project context fed into the next extractor.py
#        call so Gemini resolves project names, continuity, and decisions.
#     2. Refresh per-project memory whenever new tasks/decisions are confirmed.
#     3. Format the ready-to-paste Markdown block for the Memory screen's
#        "Copy context" button.
# ==============================================================================

from __future__ import annotations

import json
import re
from typing import Any

import gemini_client
from gemini_client import logged_call
from models import MemorySummarySchema, ProjectMemory, Task, TaskSource
import storage


@logged_call()
def _slugify_project(project_name: str) -> str:
    """Create a deterministic memory ID slug from a project name.

    Args:
        project_name: Human-readable project title.

    Returns:
        Lowercase slug prefixed with 'mem-'.
    """
    slug = re.sub(r"[^a-z0-9]+", "-", (project_name or "general").lower()).strip("-")
    return f"mem-{slug or 'general'}"


@logged_call()
def build_extractor_memory_context(uid: str, project_hint: str = "") -> str:
    """Compile a concise text summary of existing project memory for extractor.py.

    Args:
        uid: Authenticated user ID.
        project_hint: Optional project name supplied by the user in Inbox.

    Returns:
        Formatted context string fed into the next Gemini extraction prompt.
    """
    memories = storage.get_memory(uid)
    if not memories:
        return "No prior project memory recorded yet."

    lines: list[str] = []
    prioritized = sorted(
        memories,
        key=lambda m: 0 if project_hint and project_hint.lower() in m.project.lower() else 1,
    )
    for mem in prioritized[:6]:
        decisions_str = "; ".join(mem.key_decisions[:3]) or "None yet"
        open_str = "; ".join(mem.open_items[:3]) or "None listed"
        lines.append(
            f"- Project: {mem.project} | Status: {mem.status}\n"
            f"  Summary: {mem.summary}\n"
            f"  Decisions: {decisions_str}\n"
            f"  Open items: {open_str}"
        )
    return "\n".join(lines)


@logged_call()
def update_project_memory_from_confirmation(
    uid: str,
    *,
    confirmed_tasks: list[Task],
    decisions: list[str],
    project_summary: str,
    next_milestone: str,
    source: TaskSource,
) -> list[ProjectMemory]:
    """Update running per-project memory records after Inbox task confirmation.

    Uses Gemini structured output when available to synthesize a crisp updated
    project summary, falling back cleanly to deterministic merging when offline.

    Args:
        uid: Authenticated user ID.
        confirmed_tasks: Newly saved Task models.
        decisions: Decisions extracted during Inbox processing.
        project_summary: Summary snippet returned by extractor.py.
        next_milestone: Upcoming milestone string.
        source: Source channel ('AI chat', 'Email', or 'Meeting notes').

    Returns:
        List of updated ProjectMemory records saved for affected projects.
    """
    existing_all = storage.get_memory(uid)
    by_project: dict[str, list[Task]] = {}
    for task in confirmed_tasks:
        key = task.project.strip() or "General"
        by_project.setdefault(key, []).append(task)

    if not by_project and project_summary:
        by_project["General"] = []

    updated_records: list[ProjectMemory] = []
    for project_name, proj_tasks in by_project.items():
        existing = next(
            (m for m in existing_all if m.project.lower() == project_name.lower()),
            None,
        )
        all_decisions: list[str] = list(existing.key_decisions) if existing else []
        for dec in decisions + [d for t in proj_tasks for d in t.decisions]:
            clean = dec.strip()
            if clean and clean not in all_decisions:
                all_decisions.insert(0, clean)

        open_items = [t.title for t in proj_tasks if t.status == "todo"]
        if existing:
            for item in existing.open_items:
                if item not in open_items:
                    open_items.append(item)

        summary_text = (
            project_summary.strip()
            or (existing.summary if existing else "")
            or f"Active workstream updated from {source} with {len(proj_tasks)} task(s)."
        )
        milestone = (
            next_milestone.strip()
            or (proj_tasks[0].deadline if proj_tasks else "")
            or (existing.next_milestone if existing else "Ongoing")
        )

        # Optionally refine running summary with Gemini when prior memory exists.
        if existing is not None and (proj_tasks or decisions):
            prompt = (
                f"Update the running WorkPilot memory summary for project '{project_name}'.\n"
                f"Previous summary: {existing.summary}\n"
                f"Previous decisions: {existing.key_decisions}\n"
                f"New decisions: {decisions}\n"
                f"New tasks from {source}: {[t.title for t in proj_tasks]}\n"
                "Return concise, factual JSON with summary (1-2 sentences), up to 5 key_decisions, "
                "up to 5 open_items, and next_milestone."
            )
            try:
                raw_json, _ = gemini_client.send_structured_prompt(
                    prompt=prompt,
                    response_schema=MemorySummarySchema,
                )
                refined = MemorySummarySchema.model_validate(json.loads(raw_json))
                if refined.summary.strip():
                    summary_text = refined.summary.strip()
                if refined.key_decisions:
                    all_decisions = refined.key_decisions[:5]
                if refined.open_items:
                    open_items = refined.open_items[:5]
                if refined.next_milestone.strip():
                    milestone = refined.next_milestone.strip()
            except Exception:
                pass

        stakeholders = list(existing.stakeholders) if existing else []
        if source not in stakeholders:
            stakeholders.append(source)

        entry = ProjectMemory(
            id=existing.id if existing else _slugify_project(project_name),
            project=project_name,
            status="Active",
            updated_at="Just now",
            summary=summary_text,
            key_decisions=all_decisions[:6],
            open_items=open_items[:6],
            stakeholders=stakeholders[:5],
            next_milestone=milestone,
        )
        storage.upsert_project_memory(uid, entry)
        updated_records.append(entry)

    return updated_records


@logged_call()
def format_copy_context(memory: ProjectMemory, project_tasks: list[Task]) -> str:
    """Format a ready-to-paste Markdown context block for any AI chat.

    Args:
        memory: ProjectMemory record.
        project_tasks: Tasks belonging to this project.

    Returns:
        Structured plain-text/Markdown context string.
    """
    lines: list[str] = [
        f"# WorkPilot Project Context: {memory.project}",
        f"Status: {memory.status} ({memory.updated_at})",
        "",
        "## Running Summary",
        memory.summary,
    ]
    if memory.key_decisions:
        lines.append("")
        lines.append("## Decisions")
        for decision in memory.key_decisions:
            lines.append(f"- {decision}")

    open_tasks = [t for t in project_tasks if t.status == "todo"]
    slipped_tasks = [t for t in project_tasks if t.status == "slipped"]
    done_tasks = [t for t in project_tasks if t.status == "done"]

    if open_tasks or slipped_tasks:
        lines.append("")
        lines.append("## Open & Slipped Items")
        for task in open_tasks + slipped_tasks:
            lines.append(
                f"- [{task.status.upper()}] {task.title} "
                f"(Priority: {task.priority}, Due: {task.deadline}, Est: {task.estimated_minutes}m)"
            )
    if done_tasks:
        lines.append("")
        lines.append(f"## Recently Completed ({len(done_tasks)})")
        for task in done_tasks[:5]:
            lines.append(f"- [DONE] {task.title}")

    if memory.next_milestone:
        lines.append("")
        lines.append(f"Next Milestone: {memory.next_milestone}")
    return "\n".join(lines)


@logged_call()
def build_enriched_memory_payload(uid: str) -> list[dict[str, Any]]:
    """Combine a user's ProjectMemory records with live task counts & copy blocks.

    Args:
        uid: Authenticated user ID.

    Returns:
        List of enriched project memory dictionaries ready for /api/memory.
    """
    memories = storage.get_memory(uid)
    tasks = storage.get_tasks(uid)
    enriched: list[dict[str, Any]] = []

    for memory in memories:
        project_tasks = [t for t in tasks if t.project.lower() == memory.project.lower()]
        todo_count = sum(1 for t in project_tasks if t.status == "todo")
        done_count = sum(1 for t in project_tasks if t.status == "done")
        slipped_count = sum(1 for t in project_tasks if t.status == "slipped")

        payload = memory.model_dump()
        payload["task_counts"] = {
            "todo": todo_count,
            "done": done_count,
            "slipped": slipped_count,
            "total": len(project_tasks),
        }
        payload["tasks"] = [t.model_dump() for t in project_tasks]
        payload["copy_context"] = format_copy_context(memory, project_tasks)
        enriched.append(payload)

    return enriched
