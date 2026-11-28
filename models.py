# ==============================================================================
# File: models.py
# Project: WorkPilot (AI Work Planner)
# Purpose:
#     Canonical Pydantic data models, Gemini structured-output schemas, user
#     profile & settings models, and FastAPI request/response payloads for
#     WorkPilot.
#
# Architectural Notes:
#     - Preserves the core Task shape:
#         id, title, deadline, priority, source, project, status, estimated_minutes
#       plus optional dedupe/connector metadata (source_hash, decisions,
#       google_task_id).
#     - Defines UserProfile, UserSettings, ConnectedSources, and Gemini response
#       schemas used by extractor.py, planner.py, and memory_agent.py.
# ==============================================================================

from __future__ import annotations

from typing import Literal
import uuid

from pydantic import BaseModel, Field

import config
from gemini_client import logged_call

TaskPriority = Literal["high", "medium", "low"]
TaskSource = Literal["AI chat", "Email", "Meeting notes"]
TaskStatus = Literal["todo", "done", "slipped"]
BlockType = Literal["meeting", "focus", "buffer"]
ThemeMode = Literal["light", "dark"]
AuthProvider = Literal["google", "local", "demo"]


class Task(BaseModel):
    """Canonical WorkPilot task item tracked across Inbox, Tasks, and Today.

    Attributes:
        id: Unique stable identifier for the task document.
        title: Concise actionable description of the work item.
        deadline: Human-readable or ISO deadline label (e.g. 'Today, 11:30 AM').
        priority: Urgency tier ('high', 'medium', or 'low').
        source: Origin channel ('AI chat', 'Email', or 'Meeting notes').
        project: Associated project or workstream name.
        status: Lifecycle state ('todo', 'done', or 'slipped').
        estimated_minutes: Expected focus duration in minutes.
        decisions: Optional key decisions captured alongside this task.
        source_hash: Optional SHA-256 dedupe hash linking back to raw input.
        google_task_id: Optional Google Tasks ID when pushed to Google Tasks.
    """

    id: str
    title: str = Field(..., min_length=1)
    deadline: str = Field(default="Today, 5:00 PM")
    priority: TaskPriority = Field(default="medium")
    source: TaskSource = Field(default="AI chat")
    project: str = Field(default="General")
    status: TaskStatus = Field(default="todo")
    estimated_minutes: int = Field(default=30, ge=5, le=480)
    decisions: list[str] = Field(default_factory=list)
    source_hash: str | None = None
    google_task_id: str | None = None


class MeetingBlock(BaseModel):
    """Fixed calendar meeting anchored on the daily timeline.

    Attributes:
        id: Unique meeting identifier.
        title: Calendar event title.
        start_time: 24-hour HH:MM start time (e.g. '09:00').
        end_time: 24-hour HH:MM end time (e.g. '09:30').
        location: Conferencing link or room name.
        attendees: Short list of participant names or initials.
        source: Origin ('manual', 'ics', or 'google_calendar').
    """

    id: str
    title: str
    start_time: str
    end_time: str
    location: str = "Google Meet"
    attendees: list[str] = Field(default_factory=list)
    source: str = "manual"


class TimelineBlock(BaseModel):
    """Single scheduled slot in the Today timeline.

    Attributes:
        id: Unique block identifier.
        block_type: Visual & semantic category ('meeting', 'focus', 'buffer').
        title: Display title for the timeline block.
        start_time: 24-hour HH:MM start timestamp.
        end_time: 24-hour HH:MM end timestamp.
        duration_minutes: Length of the block in minutes.
        subtitle: Supporting metadata, location, or scheduling rationale.
        task_id: Linked Task.id when block_type == 'focus', else None.
        project: Linked project name for focus blocks.
        priority: Priority badge inherited from the linked task, if any.
        badge: Short right-hand status pill text.
    """

    id: str
    block_type: BlockType
    title: str
    start_time: str
    end_time: str
    duration_minutes: int
    subtitle: str = ""
    task_id: str | None = None
    project: str | None = None
    priority: TaskPriority | None = None
    badge: str = ""


class DailyPlan(BaseModel):
    """Complete workday plan rendered on the Today screen.

    Attributes:
        date: Display date string for the scheduled workday.
        work_start: Configured workday start ('HH:MM').
        work_end: Configured workday end ('HH:MM').
        timezone: User's configured IANA timezone.
        summary: One-line rollup of meetings, focus time, and buffer.
        meeting_minutes: Total minutes committed to meetings.
        focus_minutes: Total minutes allocated to blue focus blocks.
        buffer_minutes: Remaining recovery/break/buffer minutes.
        max_focus_hours: Configured daily focus hour cap from user settings.
        overload_warning: Optional alert string when open work exceeds capacity.
        blocks: Chronologically ordered timeline blocks.
        updated_at: ISO-8601 UTC timestamp of the last plan computation.
    """

    date: str
    work_start: str = config.DEFAULT_WORK_START
    work_end: str = config.DEFAULT_WORK_END
    timezone: str = config.DEFAULT_TIMEZONE
    summary: str
    meeting_minutes: int
    focus_minutes: int
    buffer_minutes: int
    max_focus_hours: float = config.DEFAULT_MAX_FOCUS_HOURS
    overload_warning: str | None = None
    blocks: list[TimelineBlock] = Field(default_factory=list)
    updated_at: str


class ProjectMemory(BaseModel):
    """Synthesized running per-project context card displayed on Memory screen.

    Attributes:
        id: Unique slug or document ID for the project memory record.
        project: Human-readable project name matching Task.project.
        status: Current health/stage pill (e.g. 'On Track', 'At Risk').
        updated_at: Human-friendly or ISO last-updated label.
        summary: Concise narrative summary of current project context.
        key_decisions: Running list of decisions captured across inputs.
        open_items: Highlighted open commitments or blockers.
        stakeholders: Key collaborators involved in the project.
        next_milestone: Upcoming target deliverable or review checkpoint.
    """

    id: str
    project: str
    status: str = "Active"
    updated_at: str = "Updated today"
    summary: str
    key_decisions: list[str] = Field(default_factory=list)
    open_items: list[str] = Field(default_factory=list)
    stakeholders: list[str] = Field(default_factory=list)
    next_milestone: str = ""


class ConnectedSourceState(BaseModel):
    """Connection toggle and status metadata for a single data source.

    Attributes:
        enabled: Whether the user turned this source on in Settings.
        status: Short status label ('Connected', 'Not connected', 'Always on', etc.).
        note: Helpful guidance or last-sync message.
    """

    enabled: bool = False
    status: str = "Not connected"
    note: str = ""


class ConnectedSources(BaseModel):
    """Per-user source toggles shown in Profile & Settings.

    Attributes:
        google_calendar: Read-only Google Calendar connection state.
        gmail: Read-only Gmail connection state.
        google_tasks: Optional Google Tasks push connection state.
        ai_chats: Paste/upload AI chat import toggle (enabled by default).
    """

    google_calendar: ConnectedSourceState = Field(
        default_factory=lambda: ConnectedSourceState(
            enabled=False,
            status="Not connected",
            note="Read-only today events. Connect in Settings or upload an .ics file in Inbox.",
        )
    )
    gmail: ConnectedSourceState = Field(
        default_factory=lambda: ConnectedSourceState(
            enabled=False,
            status="Not connected",
            note="Read-only recent emails. Connect in Settings or paste emails in Inbox.",
        )
    )
    google_tasks: ConnectedSourceState = Field(
        default_factory=lambda: ConnectedSourceState(
            enabled=False,
            status="Not connected",
            note="Optional one-way push of WorkPilot tasks to Google Tasks.",
        )
    )
    ai_chats: ConnectedSourceState = Field(
        default_factory=lambda: ConnectedSourceState(
            enabled=True,
            status="Ready (Paste / Upload)",
            note="Paste transcripts or upload .json / .txt / .md exports in Inbox.",
        )
    )


class UserProfile(BaseModel):
    """Per-user identity record stored under data/users/<uid>/profile.json.

    Attributes:
        uid: Stable user identifier (Firebase UID, local-<hash>, or 'demo').
        display_name: Editable display name.
        email: User email address (read-only when signed in via Google).
        photo_url: Optional profile avatar URL or data URL.
        auth_provider: Authentication mode ('google', 'local', or 'demo').
        email_readonly: True when email comes from verified Google identity.
    """

    uid: str
    display_name: str
    email: str = ""
    photo_url: str = ""
    auth_provider: AuthProvider = "local"
    email_readonly: bool = False


class UserSettings(BaseModel):
    """Per-user work schedule, theme, and connector preferences.

    Attributes:
        timezone: IANA timezone (default 'Asia/Kolkata').
        work_start: Daily workday start in 24-hour 'HH:MM' (default '09:00').
        work_end: Daily workday end in 24-hour 'HH:MM' (default '18:00').
        focus_block_minutes: Preferred focus block chunk length in minutes.
        break_minutes: Recovery break between consecutive focus blocks.
        max_focus_hours: Maximum daily focus hours before capping/alerting.
        default_task_priority: Fallback priority for new/vague tasks.
        overload_alert: Whether to surface overload warnings on Today.
        theme: UI color scheme ('light' or 'dark').
        connected_sources: Toggles and status for Google & AI chat sources.
    """

    timezone: str = config.DEFAULT_TIMEZONE
    work_start: str = config.DEFAULT_WORK_START
    work_end: str = config.DEFAULT_WORK_END
    focus_block_minutes: int = Field(default=config.DEFAULT_FOCUS_BLOCK_MINUTES, ge=15, le=180)
    break_minutes: int = Field(default=config.DEFAULT_BREAK_MINUTES, ge=0, le=60)
    max_focus_hours: float = Field(default=config.DEFAULT_MAX_FOCUS_HOURS, ge=1.0, le=12.0)
    default_task_priority: TaskPriority = config.DEFAULT_TASK_PRIORITY  # type: ignore[assignment]
    overload_alert: bool = config.DEFAULT_OVERLOAD_ALERT
    theme: ThemeMode = config.DEFAULT_THEME  # type: ignore[assignment]
    connected_sources: ConnectedSources = Field(default_factory=ConnectedSources)


# ------------------------------------------------------------------------------
# Gemini Structured Output Schemas (Phase 4)
# ------------------------------------------------------------------------------


class ExtractedTaskItemSchema(BaseModel):
    """Single task item schema requested from Gemini in extractor.py."""

    title: str
    deadline: str
    priority: Literal["high", "medium", "low"]
    source: Literal["AI chat", "Email", "Meeting notes"]
    project: str
    estimated_minutes: int
    decisions: list[str] = Field(default_factory=list)


class ExtractionResponseSchema(BaseModel):
    """Top-level structured output schema for extractor.py Gemini calls."""

    tasks: list[ExtractedTaskItemSchema] = Field(default_factory=list)
    decisions: list[str] = Field(default_factory=list)
    project_summary: str = ""
    next_milestone: str = ""


class TaskEstimateSchema(BaseModel):
    """Minimal structured output schema used by planner.py when fields are missing."""

    priority: Literal["high", "medium", "low"]
    estimated_minutes: int


class MemorySummarySchema(BaseModel):
    """Structured output schema used by memory_agent.py to refresh project memory."""

    summary: str
    key_decisions: list[str] = Field(default_factory=list)
    open_items: list[str] = Field(default_factory=list)
    next_milestone: str = ""


# ------------------------------------------------------------------------------
# API Request Payloads
# ------------------------------------------------------------------------------


class LocalLoginRequest(BaseModel):
    """Payload for fallback Local Profile login when Firebase is unavailable."""

    display_name: str = Field(..., min_length=1, max_length=80)
    email: str = Field(..., min_length=3, max_length=160)


class ProfileSettingsUpdateRequest(BaseModel):
    """Payload for saving edited Profile and Settings fields."""

    display_name: str = Field(..., min_length=1, max_length=80)
    email: str = ""
    photo_url: str = ""
    settings: UserSettings


class InboxExtractRequest(BaseModel):
    """Payload submitted from Inbox to parse and extract reviewable task drafts."""

    source: TaskSource = "AI chat"
    project: str = ""
    text: str = ""
    file_name: str | None = None
    file_content: str | None = None
    message_id: str | None = None


class InboxDraftTask(BaseModel):
    """Editable task draft confirmed by the user in Inbox review before saving."""

    title: str = Field(..., min_length=1)
    deadline: str = "Today, 5:00 PM"
    priority: TaskPriority = "medium"
    source: TaskSource = "AI chat"
    project: str = "General"
    estimated_minutes: int = Field(default=30, ge=5, le=480)
    decisions: list[str] = Field(default_factory=list)


class InboxConfirmRequest(BaseModel):
    """Payload confirming reviewed tasks and optional decisions to persist."""

    tasks: list[InboxDraftTask] = Field(default_factory=list)
    decisions: list[str] = Field(default_factory=list)
    project_summary: str = ""
    next_milestone: str = ""
    source: TaskSource = "AI chat"
    source_hash: str | None = None


class TaskCreateRequest(BaseModel):
    """Payload for creating a task manually on the Tasks screen."""

    title: str = Field(..., min_length=1)
    deadline: str = "Today, 5:00 PM"
    priority: TaskPriority | None = None
    source: TaskSource = "AI chat"
    project: str = "General"
    estimated_minutes: int | None = Field(default=None, ge=5, le=480)


class TaskStatusUpdateRequest(BaseModel):
    """Payload for updating a task's status (todo / done / slipped)."""

    status: TaskStatus


class GoogleAccessTokenRequest(BaseModel):
    """Payload carrying a user's short-lived Google OAuth access token."""

    access_token: str = Field(..., min_length=10)


class GoogleTaskPushRequest(BaseModel):
    """Payload pushing one WorkPilot task to Google Tasks."""

    access_token: str = Field(..., min_length=10)
    task_id: str = Field(..., min_length=1)


@logged_call()
def generate_task_id() -> str:
    """Generate a readable unique identifier for a newly created Task.

    Returns:
        Short prefixed identifier string (e.g. 'task-a1b2c3d4').
    """
    return f"task-{uuid.uuid4().hex[:8]}"


@logged_call()
def normalize_priority(raw_value: str | None, default: TaskPriority = "medium") -> TaskPriority:
    """Normalize an arbitrary priority string into a valid TaskPriority literal.

    Args:
        raw_value: Priority label returned by user input or model extraction.
        default: Fallback priority when raw_value is empty or unrecognized.

    Returns:
        One of 'high', 'medium', or 'low'.
    """
    cleaned = (raw_value or "").strip().lower()
    if cleaned in {"high", "urgent", "critical", "p0", "p1"}:
        return "high"
    if cleaned in {"low", "minor", "p3", "later"}:
        return "low"
    if cleaned in {"medium", "normal", "p2"}:
        return "medium"
    return default


@logged_call()
def normalize_source(raw_value: str | None) -> TaskSource:
    """Normalize a source string into one of the three supported Inbox sources.

    Args:
        raw_value: Raw source channel string.

    Returns:
        One of 'AI chat', 'Email', or 'Meeting notes'.
    """
    cleaned = (raw_value or "").strip().lower()
    if "mail" in cleaned or "gmail" in cleaned:
        return "Email"
    if "meet" in cleaned or "note" in cleaned or "standup" in cleaned or "cal" in cleaned:
        return "Meeting notes"
    return "AI chat"
