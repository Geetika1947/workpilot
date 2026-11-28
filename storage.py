# ==============================================================================
# File: storage.py
# Project: WorkPilot (AI Work Planner)
# Purpose:
#     Per-user persistence layer storing each authenticated user's data in
#     isolated JSON files under data/users/<uid>/, while serving read-only demo
#     data from data/demo/ without ever writing demo state to disk or any real
#     user's directory.
#
# Firestore Migration Design:
#     Every public function takes `uid: str` and maps cleanly 1-to-1 to
#     Firebase Firestore subcollections under `users/{uid}`:
#       - get_tasks / save_tasks      -> users/{uid}/tasks
#       - get_meetings / save_meetings -> users/{uid}/meetings
#       - get_plan / save_plan        -> users/{uid}/plans/current
#       - get_memory / save_memory    -> users/{uid}/memory
#       - get_profile / save_profile  -> users/{uid}/meta/profile
#       - get_settings / save_settings -> users/{uid}/meta/settings
#       - has_source_hash / record_source_hash -> users/{uid}/dedupe
#       - delete_user_data            -> recursive delete of users/{uid}
# ==============================================================================

from __future__ import annotations

import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
from typing import Any

import config
from gemini_client import logged_call
from models import (
    DailyPlan,
    MeetingBlock,
    ProjectMemory,
    Task,
    TaskStatus,
    UserProfile,
    UserSettings,
)

DEMO_UID: str = "demo"

# In-memory scratch store for Demo mode so clicks feel interactive during a
# demo session while NEVER writing to data/demo/ or data/users/<uid>/.
_DEMO_MEMORY_CACHE: dict[str, Any] = {}


@logged_call()
def _sanitize_uid(uid: str) -> str:
    """Sanitize a user ID so it is strictly safe as a single directory name.

    Args:
        uid: Raw user identifier string.

    Returns:
        Filesystem-safe alphanumeric/hyphen/underscore directory name.

    Raises:
        ValueError: If uid is empty after sanitization.
    """
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]", "_", (uid or "").strip())
    if not cleaned:
        raise ValueError("Invalid empty user ID.")
    return cleaned


@logged_call()
def _user_dir(uid: str) -> Path:
    """Resolve the storage directory for a given user ID.

    Args:
        uid: User ID ('demo' resolves to data/demo/, real users to data/users/<uid>/).

    Returns:
        Path to the user's JSON directory.
    """
    if uid == DEMO_UID:
        return config.DEMO_DATA_DIR
    return config.USERS_DATA_DIR / _sanitize_uid(uid)


@logged_call()
def _read_user_json(uid: str, filename: str, default: Any) -> Any:
    """Read a JSON collection file for a user (or in-memory demo cache).

    Args:
        uid: User identifier.
        filename: Target JSON filename (e.g. 'tasks.json').
        default: Default structure when the file does not yet exist.

    Returns:
        Parsed JSON list/dict or a deep copy of default.
    """
    if uid == DEMO_UID:
        if filename in _DEMO_MEMORY_CACHE:
            return copy.deepcopy(_DEMO_MEMORY_CACHE[filename])
        demo_path = config.DEMO_DATA_DIR / filename
        if demo_path.is_file():
            raw = demo_path.read_text(encoding="utf-8").strip()
            if raw:
                return json.loads(raw)
        return copy.deepcopy(default)

    file_path = _user_dir(uid) / filename
    if not file_path.is_file():
        return copy.deepcopy(default)
    raw = file_path.read_text(encoding="utf-8").strip()
    if not raw:
        return copy.deepcopy(default)
    return json.loads(raw)


@logged_call()
def _write_user_json(uid: str, filename: str, payload: Any) -> str:
    """Persist a JSON file for a real user, or update in-memory cache for demo.

    Demo mode NEVER writes to disk or touches any real user's directory.

    Args:
        uid: User identifier.
        filename: Target JSON filename.
        payload: JSON-serializable object.

    Returns:
        Storage target description string.
    """
    if uid == DEMO_UID:
        _DEMO_MEMORY_CACHE[filename] = copy.deepcopy(payload)
        return f"memory://demo/{filename}"

    target_dir = _user_dir(uid)
    target_dir.mkdir(parents=True, exist_ok=True)
    file_path = target_dir / filename
    temp_path = file_path.with_suffix(file_path.suffix + ".tmp")
    temp_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temp_path.replace(file_path)
    return str(file_path)


@logged_call()
def reset_demo_cache() -> None:
    """Clear ephemeral in-memory demo mutations so demo reloads fresh sample data."""
    _DEMO_MEMORY_CACHE.clear()


@logged_call()
def ensure_user_initialized(uid: str) -> str:
    """Ensure a newly logged-in real user has clean empty data files & default settings.

    Args:
        uid: Authenticated user ID.

    Returns:
        Path to the initialized user directory.
    """
    if uid == DEMO_UID:
        return str(config.DEMO_DATA_DIR)

    target_dir = _user_dir(uid)
    target_dir.mkdir(parents=True, exist_ok=True)
    if not (target_dir / "settings.json").is_file():
        save_settings(uid, UserSettings())
    if not (target_dir / "tasks.json").is_file():
        _write_user_json(uid, "tasks.json", [])
    if not (target_dir / "meetings.json").is_file():
        _write_user_json(uid, "meetings.json", [])
    if not (target_dir / "memory.json").is_file():
        _write_user_json(uid, "memory.json", [])
    if not (target_dir / "dedupe.json").is_file():
        _write_user_json(uid, "dedupe.json", {})
    return str(target_dir)


# ------------------------------------------------------------------------------
# Profile & Settings (Phase 2)
# ------------------------------------------------------------------------------


@logged_call()
def get_profile(uid: str) -> UserProfile | None:
    """Load a user's profile document.

    Args:
        uid: User identifier.

    Returns:
        Validated UserProfile or None if not created yet.
    """
    record = _read_user_json(uid, "profile.json", default=None)
    if not record:
        return None
    return UserProfile.model_validate(record)


@logged_call()
def save_profile(uid: str, profile: UserProfile) -> UserProfile:
    """Save a user's profile document.

    Args:
        uid: User identifier.
        profile: Validated UserProfile model.

    Returns:
        Saved UserProfile model.
    """
    _write_user_json(uid, "profile.json", profile.model_dump())
    return profile


@logged_call()
def get_settings(uid: str) -> UserSettings:
    """Load a user's settings document, returning defaults when unset.

    Args:
        uid: User identifier.

    Returns:
        Validated UserSettings instance.
    """
    record = _read_user_json(uid, "settings.json", default=None)
    if not record:
        return UserSettings()
    return UserSettings.model_validate(record)


@logged_call()
def save_settings(uid: str, settings: UserSettings) -> UserSettings:
    """Persist a user's settings document.

    Args:
        uid: User identifier.
        settings: Validated UserSettings model.

    Returns:
        Saved UserSettings model.
    """
    _write_user_json(uid, "settings.json", settings.model_dump())
    return settings


# ------------------------------------------------------------------------------
# Tasks Collection
# ------------------------------------------------------------------------------


@logged_call()
def get_tasks(uid: str) -> list[Task]:
    """Load all tasks belonging to a user.

    Args:
        uid: User identifier.

    Returns:
        List of validated Task objects.
    """
    records = _read_user_json(uid, "tasks.json", default=[])
    return [Task.model_validate(item) for item in records]


@logged_call()
def save_tasks(uid: str, tasks: list[Task]) -> list[Task]:
    """Persist the complete task list for a user.

    Args:
        uid: User identifier.
        tasks: List of Task models.

    Returns:
        Persisted Task list.
    """
    _write_user_json(uid, "tasks.json", [t.model_dump() for t in tasks])
    return tasks


@logged_call()
def save_task(uid: str, task: Task) -> Task:
    """Upsert a single Task document for a user.

    Args:
        uid: User identifier.
        task: Task model to insert or update.

    Returns:
        Saved Task instance.
    """
    tasks = get_tasks(uid)
    for index, existing in enumerate(tasks):
        if existing.id == task.id:
            tasks[index] = task
            save_tasks(uid, tasks)
            return task
    tasks.insert(0, task)
    save_tasks(uid, tasks)
    return task


@logged_call()
def update_task_status(uid: str, task_id: str, status: TaskStatus) -> Task | None:
    """Update one task's status ('todo', 'done', or 'slipped') for a user.

    Args:
        uid: User identifier.
        task_id: Unique task ID.
        status: Target TaskStatus.

    Returns:
        Updated Task when found, otherwise None.
    """
    tasks = get_tasks(uid)
    for index, existing in enumerate(tasks):
        if existing.id == task_id:
            updated = existing.model_copy(update={"status": status})
            tasks[index] = updated
            save_tasks(uid, tasks)
            return updated
    return None


# ------------------------------------------------------------------------------
# Meetings Collection
# ------------------------------------------------------------------------------


@logged_call()
def get_meetings(uid: str) -> list[MeetingBlock]:
    """Load chronologically sorted workday meetings for a user.

    Args:
        uid: User identifier.

    Returns:
        Sorted list of MeetingBlock records.
    """
    records = _read_user_json(uid, "meetings.json", default=[])
    meetings = [MeetingBlock.model_validate(item) for item in records]
    return sorted(meetings, key=lambda m: m.start_time)


@logged_call()
def save_meetings(uid: str, meetings: list[MeetingBlock]) -> list[MeetingBlock]:
    """Persist workday meetings for a user.

    Args:
        uid: User identifier.
        meetings: List of MeetingBlock models.

    Returns:
        Sorted list of persisted MeetingBlock models.
    """
    ordered = sorted(meetings, key=lambda m: m.start_time)
    _write_user_json(uid, "meetings.json", [m.model_dump() for m in ordered])
    return ordered


# ------------------------------------------------------------------------------
# Plans Collection
# ------------------------------------------------------------------------------


@logged_call()
def get_plan(uid: str) -> DailyPlan | None:
    """Load the active DailyPlan for a user.

    Args:
        uid: User identifier.

    Returns:
        Validated DailyPlan or None when not computed yet.
    """
    record = _read_user_json(uid, "plans.json", default=None)
    if not record:
        return None
    return DailyPlan.model_validate(record)


@logged_call()
def save_plan(uid: str, plan: DailyPlan) -> DailyPlan:
    """Persist the active DailyPlan for a user.

    Args:
        uid: User identifier.
        plan: DailyPlan model.

    Returns:
        Saved DailyPlan model.
    """
    _write_user_json(uid, "plans.json", plan.model_dump())
    return plan


# ------------------------------------------------------------------------------
# Memory Collection
# ------------------------------------------------------------------------------


@logged_call()
def get_memory(uid: str) -> list[ProjectMemory]:
    """Load all project memory summaries for a user.

    Args:
        uid: User identifier.

    Returns:
        List of validated ProjectMemory objects.
    """
    records = _read_user_json(uid, "memory.json", default=[])
    return [ProjectMemory.model_validate(item) for item in records]


@logged_call()
def save_memory(uid: str, memories: list[ProjectMemory]) -> list[ProjectMemory]:
    """Persist all project memory summaries for a user.

    Args:
        uid: User identifier.
        memories: List of ProjectMemory models.

    Returns:
        Persisted list of ProjectMemory models.
    """
    _write_user_json(uid, "memory.json", [m.model_dump() for m in memories])
    return memories


@logged_call()
def upsert_project_memory(uid: str, entry: ProjectMemory) -> ProjectMemory:
    """Insert or update a ProjectMemory card matched by ID or project name.

    Args:
        uid: User identifier.
        entry: ProjectMemory model to save.

    Returns:
        Saved ProjectMemory instance.
    """
    memories = get_memory(uid)
    for index, existing in enumerate(memories):
        if existing.id == entry.id or existing.project.lower() == entry.project.lower():
            memories[index] = entry
            save_memory(uid, memories)
            return entry
    memories.insert(0, entry)
    save_memory(uid, memories)
    return entry


# ------------------------------------------------------------------------------
# Deduplication Registry (Phase 3)
# ------------------------------------------------------------------------------


@logged_call()
def has_source_hash(uid: str, source_hash: str) -> bool:
    """Check whether an inbox text hash or message ID was already processed.

    Args:
        uid: User identifier.
        source_hash: SHA-256 hex digest of source input or message ID.

    Returns:
        True if already recorded for this user, otherwise False.
    """
    if not source_hash:
        return False
    registry = _read_user_json(uid, "dedupe.json", default={})
    return source_hash in registry


@logged_call()
def record_source_hash(uid: str, source_hash: str, source: str, task_count: int) -> None:
    """Record a processed inbox hash so duplicate submissions are prevented.

    Args:
        uid: User identifier.
        source_hash: SHA-256 hex digest.
        source: Origin channel ('AI chat', 'Email', or 'Meeting notes').
        task_count: Number of tasks confirmed from this source.
    """
    if not source_hash:
        return
    registry = _read_user_json(uid, "dedupe.json", default={})
    registry[source_hash] = {
        "source": source,
        "task_count": task_count,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }
    _write_user_json(uid, "dedupe.json", registry)


# ------------------------------------------------------------------------------
# Account Data Deletion (Phase 2)
# ------------------------------------------------------------------------------


@logged_call()
def delete_user_data(uid: str) -> bool:
    """Permanently delete a real user's data directory under data/users/<uid>/.

    Demo data in data/demo/ is never deleted on disk (only in-memory cache resets).

    Args:
        uid: Authenticated user identifier.

    Returns:
        True when data was deleted or reset.
    """
    if uid == DEMO_UID:
        reset_demo_cache()
        return True
    target_dir = _user_dir(uid)
    if target_dir.is_dir():
        shutil.rmtree(target_dir)
    return True
