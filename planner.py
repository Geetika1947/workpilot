# ==============================================================================
# File: planner.py
# Project: WorkPilot (AI Work Planner)
# Purpose:
#     Phase 2 & 4 Daily Planner engine (mostly plain Python).
#     Reads per-user profile settings (work_start, work_end, focus_block_minutes,
#     break_minutes, max_focus_hours, overload_alert, timezone) from storage.py,
#     finds free slots around fixed calendar meetings, places blue focus blocks
#     by priority and deadline urgency, and respects max_focus_hours.
#
# Gemini Usage Policy:
#     Uses Gemini ONLY via enrich_missing_task_fields() when a task is missing
#     priority or estimated_minutes; all slot math and scheduling is pure Python.
# ==============================================================================

from __future__ import annotations

from datetime import datetime, timezone
import json
from zoneinfo import ZoneInfo

import config
import gemini_client
from gemini_client import logged_call
from models import (
    DailyPlan,
    MeetingBlock,
    Task,
    TaskEstimateSchema,
    TaskPriority,
    TimelineBlock,
    UserSettings,
    normalize_priority,
)
import storage

PRIORITY_RANK: dict[str, int] = {
    "high": 0,
    "medium": 1,
    "low": 2,
}


@logged_call()
def parse_hhmm_to_minutes(hhmm: str) -> int:
    """Convert a 24-hour 'HH:MM' string into minutes since midnight.

    Args:
        hhmm: Time string formatted as 'HH:MM' (for example '09:30').

    Returns:
        Integer minutes from 00:00.
    """
    parts = (hhmm or "09:00").strip().split(":")
    hours = max(0, min(23, int(parts[0])))
    minutes = max(0, min(59, int(parts[1]))) if len(parts) > 1 else 0
    return hours * 60 + minutes


@logged_call()
def format_minutes_to_hhmm(total_minutes: int) -> str:
    """Format minutes since midnight as a zero-padded 24-hour 'HH:MM' string.

    Args:
        total_minutes: Minutes since 00:00.

    Returns:
        Formatted 'HH:MM' string.
    """
    clamped = max(0, min(23 * 60 + 59, total_minutes))
    return f"{clamped // 60:02d}:{clamped % 60:02d}"


@logged_call()
def _format_duration_hours_minutes(minutes: int) -> str:
    """Format a duration in minutes into concise 'Xh YYm' summary text.

    Args:
        minutes: Non-negative integer minutes.

    Returns:
        Human-friendly duration string such as '3h 30m' or '45m'.
    """
    hours = minutes // 60
    rem = minutes % 60
    if hours and rem:
        return f"{hours}h {rem:02d}m"
    if hours:
        return f"{hours}h 00m"
    return f"{rem}m"


@logged_call()
def _deadline_urgency_rank(deadline: str) -> int:
    """Rank human-readable deadline strings so urgent items schedule earlier.

    Args:
        deadline: Task deadline string.

    Returns:
        Integer rank where lower values represent higher urgency.
    """
    lowered = (deadline or "").lower()
    if "overdue" in lowered or "yesterday" in lowered:
        return 0
    if "today" in lowered or "eod" in lowered:
        return 1 if "am" in lowered else 2
    if "tomorrow" in lowered:
        return 3
    return 4


@logged_call()
def enrich_missing_task_fields(
    title: str,
    deadline: str,
    priority: TaskPriority | None,
    estimated_minutes: int | None,
    default_priority: TaskPriority = "medium",
) -> tuple[TaskPriority, int]:
    """Use Gemini ONLY when priority or estimated_minutes is missing on a task.

    Falls back immediately to defaults if Gemini is unreachable or both fields
    are already provided.

    Args:
        title: Task title.
        deadline: Task deadline string.
        priority: Provided priority or None.
        estimated_minutes: Provided duration in minutes or None.
        default_priority: User's configured default priority.

    Returns:
        Tuple of (resolved_priority, resolved_estimated_minutes).
    """
    if priority is not None and estimated_minutes is not None:
        return priority, estimated_minutes

    prompt = (
        "Estimate a realistic priority ('high', 'medium', or 'low') and "
        "estimated_minutes (integer 15-180) for this work task.\n"
        f"Task: {title}\nDeadline: {deadline}\nDefault priority: {default_priority}"
    )
    try:
        raw_json, _ = gemini_client.send_structured_prompt(
            prompt=prompt,
            response_schema=TaskEstimateSchema,
        )
        estimate = TaskEstimateSchema.model_validate(json.loads(raw_json))
        resolved_priority = priority or normalize_priority(estimate.priority, default=default_priority)
        resolved_minutes = estimated_minutes or max(15, min(180, int(estimate.estimated_minutes)))
        return resolved_priority, resolved_minutes
    except Exception:
        resolved_priority = priority or default_priority
        resolved_minutes = estimated_minutes or (45 if resolved_priority == "high" else 30)
        return resolved_priority, resolved_minutes


@logged_call()
def _compute_free_windows(
    day_start: int,
    day_end: int,
    occupied: list[tuple[int, int]],
) -> list[tuple[int, int]]:
    """Compute sorted non-overlapping free intervals within [day_start, day_end].

    Args:
        day_start: Workday start in minutes from midnight.
        day_end: Workday end in minutes from midnight.
        occupied: List of (start_min, end_min) busy intervals.

    Returns:
        List of available (start_min, end_min) windows >= 15 minutes.
    """
    merged: list[tuple[int, int]] = []
    for raw_start, raw_end in sorted(occupied):
        start = max(day_start, raw_start)
        end = min(day_end, raw_end)
        if end <= start:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))

    free_windows: list[tuple[int, int]] = []
    cursor = day_start
    for start, end in merged:
        if start - cursor >= 15:
            free_windows.append((cursor, start))
        cursor = max(cursor, end)
    if day_end - cursor >= 15:
        free_windows.append((cursor, day_end))
    return free_windows


@logged_call()
def build_daily_plan(
    tasks: list[Task],
    meetings: list[MeetingBlock],
    settings: UserSettings,
    plan_date: str | None = None,
) -> DailyPlan:
    """Build a complete workday plan in pure Python honoring UserSettings.

    Args:
        tasks: User's tasks (only 'todo' tasks are allocated focus blocks).
        meetings: Fixed calendar meetings (from Google Calendar, .ics, or manual).
        settings: UserSettings defining work hours, focus block size, break
            length, max focus hours per day, overload alert, and timezone.
        plan_date: Optional display date label.

    Returns:
        Populated DailyPlan with chronological meeting, focus, and buffer blocks.
    """
    day_start = parse_hhmm_to_minutes(settings.work_start)
    day_end = parse_hhmm_to_minutes(settings.work_end)
    if day_end <= day_start + 60:
        day_start = parse_hhmm_to_minutes(config.DEFAULT_WORK_START)
        day_end = parse_hhmm_to_minutes(config.DEFAULT_WORK_END)

    blocks: list[TimelineBlock] = []
    occupied: list[tuple[int, int]] = []
    meeting_minutes = 0

    for meeting in sorted(meetings, key=lambda m: m.start_time):
        start_min = max(day_start, parse_hhmm_to_minutes(meeting.start_time))
        end_min = min(day_end, parse_hhmm_to_minutes(meeting.end_time))
        if end_min <= start_min:
            continue
        duration = end_min - start_min
        meeting_minutes += duration
        occupied.append((start_min, end_min))
        subtitle = (
            f"Participants: {', '.join(meeting.attendees)}"
            if meeting.attendees
            else f"Source: {meeting.source}"
        )
        blocks.append(
            TimelineBlock(
                id=meeting.id,
                block_type="meeting",
                title=meeting.title,
                start_time=format_minutes_to_hhmm(start_min),
                end_time=format_minutes_to_hhmm(end_min),
                duration_minutes=duration,
                subtitle=subtitle,
                badge=meeting.location,
            )
        )

    # Preserve midday lunch buffer if inside work hours and not overlapping meetings.
    lunch_start = parse_hhmm_to_minutes(config.LUNCH_START_TIME)
    lunch_end = parse_hhmm_to_minutes(config.LUNCH_END_TIME)
    buffer_minutes = 0
    if day_start <= lunch_start and lunch_end <= day_end:
        lunch_overlaps = any(
            not (lunch_end <= s or lunch_start >= e) for s, e in occupied
        )
        if not lunch_overlaps:
            lunch_dur = lunch_end - lunch_start
            occupied.append((lunch_start, lunch_end))
            buffer_minutes += lunch_dur
            blocks.append(
                TimelineBlock(
                    id="buffer-lunch",
                    block_type="buffer",
                    title="Lunch & Cognitive Rest Buffer",
                    start_time=format_minutes_to_hhmm(lunch_start),
                    end_time=format_minutes_to_hhmm(lunch_end),
                    duration_minutes=lunch_dur,
                    subtitle="Protected midday recovery window",
                    badge=f"{lunch_dur}m Protected",
                )
            )

    free_windows = _compute_free_windows(day_start, day_end, occupied)
    todo_tasks = sorted(
        [t for t in tasks if t.status == "todo"],
        key=lambda t: (
            PRIORITY_RANK.get(t.priority, 1),
            _deadline_urgency_rank(t.deadline),
            t.id,
        ),
    )

    total_todo_minutes = sum(t.estimated_minutes for t in todo_tasks)
    max_focus_minutes = int(round(settings.max_focus_hours * 60))
    focus_chunk_cap = max(15, settings.focus_block_minutes)
    break_len = max(0, settings.break_minutes)

    remaining_by_task = [[t, max(15, t.estimated_minutes)] for t in todo_tasks]
    focus_minutes = 0
    task_cursor = 0
    part_counters: dict[str, int] = {}

    for win_start, win_end in free_windows:
        cursor = win_start
        while (
            cursor + 15 <= win_end
            and task_cursor < len(remaining_by_task)
            and focus_minutes < max_focus_minutes
        ):
            task_obj, mins_left = remaining_by_task[task_cursor]
            remaining_daily_budget = max_focus_minutes - focus_minutes
            available = min(win_end - cursor, focus_chunk_cap, remaining_daily_budget)
            allocated = min(mins_left, available)
            if allocated < 15:
                break

            part_num = part_counters.get(task_obj.id, 0) + 1
            part_counters[task_obj.id] = part_num
            slot_end = cursor + allocated

            blocks.append(
                TimelineBlock(
                    id=f"focus-{task_obj.id}-{part_num}",
                    block_type="focus",
                    title=f"Focus Block: {task_obj.title}",
                    start_time=format_minutes_to_hhmm(cursor),
                    end_time=format_minutes_to_hhmm(slot_end),
                    duration_minutes=allocated,
                    subtitle=f"{task_obj.project} • Due {task_obj.deadline} • Auto-scheduled",
                    task_id=task_obj.id,
                    project=task_obj.project,
                    priority=task_obj.priority,
                    badge="High Priority Focus" if task_obj.priority == "high" else "Focus Block",
                )
            )
            focus_minutes += allocated
            cursor = slot_end
            remaining_by_task[task_cursor][1] -= allocated
            if remaining_by_task[task_cursor][1] <= 0:
                task_cursor += 1

            # Insert configured recovery break between consecutive focus blocks.
            has_more_focus = (
                task_cursor < len(remaining_by_task)
                and focus_minutes < max_focus_minutes
                and cursor + break_len + 15 <= win_end
            )
            if break_len >= 5 and has_more_focus:
                break_end = cursor + break_len
                buffer_minutes += break_len
                blocks.append(
                    TimelineBlock(
                        id=f"break-{format_minutes_to_hhmm(cursor).replace(':', '')}",
                        block_type="buffer",
                        title="Focus Recovery Break",
                        start_time=format_minutes_to_hhmm(cursor),
                        end_time=format_minutes_to_hhmm(break_end),
                        duration_minutes=break_len,
                        subtitle=f"Configured {break_len}m break between focus blocks",
                        badge=f"{break_len}m Break",
                    )
                )
                cursor = break_end

        if win_end - cursor >= 15:
            leftover = win_end - cursor
            buffer_minutes += leftover
            blocks.append(
                TimelineBlock(
                    id=f"buffer-{format_minutes_to_hhmm(cursor).replace(':', '')}",
                    block_type="buffer",
                    title="Open Buffer / Async Window",
                    start_time=format_minutes_to_hhmm(cursor),
                    end_time=format_minutes_to_hhmm(win_end),
                    duration_minutes=leftover,
                    subtitle="Flexible buffer for slipped work or quick replies",
                    badge=f"{leftover}m Buffer",
                )
            )

    blocks.sort(key=lambda b: parse_hhmm_to_minutes(b.start_time))

    overload_warning: str | None = None
    if settings.overload_alert and total_todo_minutes > max_focus_minutes:
        excess = total_todo_minutes - max_focus_minutes
        overload_warning = (
            f"Overload alert: {_format_duration_hours_minutes(total_todo_minutes)} of open tasks "
            f"exceeds your {settings.max_focus_hours:g}h daily focus cap by "
            f"{_format_duration_hours_minutes(excess)}."
        )

    try:
        local_date = datetime.now(ZoneInfo(settings.timezone)).strftime("%A, %b %d, %Y")
    except Exception:
        local_date = datetime.now().strftime("%A, %b %d, %Y")

    summary = (
        f"{_format_duration_hours_minutes(meeting_minutes)} Meetings • "
        f"{_format_duration_hours_minutes(focus_minutes)} Focus • "
        f"{_format_duration_hours_minutes(buffer_minutes)} Buffer"
    )
    return DailyPlan(
        date=plan_date or local_date,
        work_start=settings.work_start,
        work_end=settings.work_end,
        timezone=settings.timezone,
        summary=summary,
        meeting_minutes=meeting_minutes,
        focus_minutes=focus_minutes,
        buffer_minutes=buffer_minutes,
        max_focus_hours=settings.max_focus_hours,
        overload_warning=overload_warning,
        blocks=blocks,
        updated_at=datetime.now(timezone.utc).isoformat(),
    )


@logged_call()
def replan(uid: str) -> DailyPlan:
    """Recompute and persist Today's plan for a user using their profile settings.

    Automatically called when a task is marked Slipped, when settings change,
    when Inbox items are confirmed, or when the user clicks 'Re-plan Today'.

    Args:
        uid: Authenticated user ID.

    Returns:
        Newly computed and saved DailyPlan.
    """
    tasks = storage.get_tasks(uid)
    meetings = storage.get_meetings(uid)
    settings = storage.get_settings(uid)
    new_plan = build_daily_plan(tasks=tasks, meetings=meetings, settings=settings)
    return storage.save_plan(uid, new_plan)
