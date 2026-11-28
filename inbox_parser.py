# ==============================================================================
# File: inbox_parser.py
# Project: WorkPilot (AI Work Planner)
# Purpose:
#     Phase 3 file and input parser + deduplication hash generator for Inbox.
#     Converts uploaded chat exports (.json, .txt, .md), emails (.eml), and
#     calendar files (.ics) into clean plain text and optional MeetingBlock
#     events, and computes stable SHA-256 hashes so identical pasted text or
#     email message IDs never create duplicate tasks.
# ==============================================================================

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import re
from typing import Any
from zoneinfo import ZoneInfo

from gemini_client import logged_call
from models import MeetingBlock, TaskSource


@logged_call()
def compute_source_hash(
    source: TaskSource,
    text: str,
    message_id: str | None = None,
) -> str:
    """Compute a deterministic SHA-256 dedupe hash for an inbox submission.

    Uses message_id when available (for example from Gmail), otherwise hashes
    the normalized source channel + whitespace-collapsed text.

    Args:
        source: Source channel ('AI chat', 'Email', or 'Meeting notes').
        text: Parsed plain-text content.
        message_id: Optional external message identifier (e.g. Gmail ID).

    Returns:
        Hexadecimal SHA-256 digest string.
    """
    if message_id and message_id.strip():
        canonical = f"msg:{source}:{message_id.strip()}"
    else:
        normalized = " ".join((text or "").strip().lower().split())
        canonical = f"text:{source}:{normalized}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@logged_call()
def _extract_messages_from_json(parsed: Any) -> list[str]:
    """Recursively pull readable conversation lines from chat export JSON.

    Supports ChatGPT export trees ('mapping'), Gemini/OpenAI message arrays
    ('messages' / 'turns' / 'content' / 'parts'), and generic key-value JSON.

    Args:
        parsed: Decoded JSON object or list.

    Returns:
        List of readable 'Role: message' text lines.
    """
    lines: list[str] = []

    if isinstance(parsed, list):
        for item in parsed:
            lines.extend(_extract_messages_from_json(item))
        return lines

    if isinstance(parsed, dict):
        if "mapping" in parsed and isinstance(parsed["mapping"], dict):
            for node in parsed["mapping"].values():
                msg = (node or {}).get("message") or {}
                author = ((msg.get("author") or {}).get("role") or "speaker").title()
                parts = (msg.get("content") or {}).get("parts") or []
                text_parts = [str(p).strip() for p in parts if isinstance(p, str) and p.strip()]
                if text_parts:
                    lines.append(f"{author}: {' '.join(text_parts)}")
            return lines

        if "messages" in parsed and isinstance(parsed["messages"], list):
            return _extract_messages_from_json(parsed["messages"])

        if "role" in parsed or "sender" in parsed or "author" in parsed:
            role = str(parsed.get("role") or parsed.get("sender") or parsed.get("author") or "Speaker").title()
            content = parsed.get("content") or parsed.get("text") or parsed.get("message") or ""
            if isinstance(content, list):
                content = " ".join(str(c) for c in content if c)
            if str(content).strip():
                lines.append(f"{role}: {str(content).strip()}")
                return lines

        for key, value in parsed.items():
            if isinstance(value, (dict, list)):
                lines.extend(_extract_messages_from_json(value))
            elif isinstance(value, str) and len(value.strip()) >= 8:
                lines.append(f"{key}: {value.strip()}")
    return lines


@logged_call()
def parse_chat_json(raw_content: str) -> str:
    """Parse a .json chat export into readable plain-text conversation lines.

    Args:
        raw_content: Raw UTF-8 JSON file string.

    Returns:
        Plain-text conversation transcript.
    """
    try:
        decoded = json.loads(raw_content)
    except json.JSONDecodeError:
        return raw_content.strip()
    extracted = _extract_messages_from_json(decoded)
    if extracted:
        return "\n".join(extracted[:150])
    return json.dumps(decoded, indent=2)[:8000]


@logged_call()
def _parse_ics_timestamp(raw_value: str, user_tz: str) -> tuple[str, str]:
    """Parse an iCalendar DTSTART/DTEND value into (YYYY-MM-DD, HH:MM).

    Args:
        raw_value: Raw iCalendar timestamp such as '20261128T093000Z' or '20261128T093000'.
        user_tz: Target IANA timezone name (e.g. 'Asia/Kolkata').

    Returns:
        Tuple of (date_iso, hhmm_24h).
    """
    cleaned = raw_value.strip()
    try:
        tz = ZoneInfo(user_tz)
    except Exception:
        tz = timezone.utc

    match = re.match(r"^(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2})(\d{2})?(Z)?)?", cleaned)
    if not match:
        return "", ""
    year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
    if match.group(4) is None:
        return f"{year:04d}-{month:02d}-{day:02d}", "09:00"
    hour, minute = int(match.group(4)), int(match.group(5))
    is_utc = bool(match.group(7))
    dt = datetime(year, month, day, hour, minute, tzinfo=timezone.utc if is_utc else tz)
    if is_utc:
        dt = dt.astimezone(tz)
    return dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M")


@logged_call()
def parse_ics_calendar(raw_content: str, user_tz: str) -> tuple[list[MeetingBlock], str]:
    """Parse an RFC 5545 .ics calendar file into MeetingBlock events & plain text.

    Args:
        raw_content: Raw .ics file content.
        user_tz: User's configured IANA timezone.

    Returns:
        Tuple of (list of MeetingBlock events, plain-text event summary).
    """
    unfolded = re.sub(r"\r?\n[ \t]", "", raw_content)
    events: list[MeetingBlock] = []
    text_lines: list[str] = []

    vevent_blocks = re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", unfolded, flags=re.DOTALL | re.IGNORECASE)
    for index, block in enumerate(vevent_blocks, start=1):
        fields: dict[str, str] = {}
        for line in block.splitlines():
            if ":" not in line:
                continue
            raw_key, raw_val = line.split(":", 1)
            key = raw_key.split(";", 1)[0].strip().upper()
            fields[key] = raw_val.strip()

        summary = fields.get("SUMMARY", "").replace("\\,", ",").replace("\\n", " ").strip()
        if not summary:
            continue
        start_date, start_hhmm = _parse_ics_timestamp(fields.get("DTSTART", ""), user_tz)
        _, end_hhmm = _parse_ics_timestamp(fields.get("DTEND", ""), user_tz)
        if not start_hhmm:
            continue
        if not end_hhmm or end_hhmm <= start_hhmm:
            h, m = map(int, start_hhmm.split(":"))
            total = min(23 * 60 + 55, h * 60 + m + 30)
            end_hhmm = f"{total // 60:02d}:{total % 60:02d}"

        location = fields.get("LOCATION", "Calendar Event").replace("\\,", ",").strip() or "Calendar Event"
        description = fields.get("DESCRIPTION", "").replace("\\n", " ").strip()

        events.append(
            MeetingBlock(
                id=f"ics-{index}-{abs(hash(summary + start_hhmm)) % 100000}",
                title=summary,
                start_time=start_hhmm,
                end_time=end_hhmm,
                location=location,
                attendees=[],
                source="ics",
            )
        )
        desc_note = f" — {description[:140]}" if description else ""
        text_lines.append(f"- Calendar Event ({start_date} {start_hhmm}-{end_hhmm}): {summary}{desc_note}")

    return events, "\n".join(text_lines)


@logged_call()
def parse_inbox_payload(
    *,
    text: str,
    file_name: str | None,
    file_content: str | None,
    user_tz: str,
) -> dict[str, Any]:
    """Combine pasted text and uploaded file (.json, .txt, .md, .ics) into structured input.

    Args:
        text: Text pasted into the Inbox textarea.
        file_name: Optional uploaded filename.
        file_content: Optional UTF-8 uploaded file body.
        user_tz: User's configured timezone for .ics parsing.

    Returns:
        Dictionary with 'combined_text' (str) and 'calendar_events' (list[MeetingBlock]).
    """
    segments: list[str] = []
    calendar_events: list[MeetingBlock] = []

    if text and text.strip():
        segments.append(text.strip())

    if file_content and file_content.strip():
        lower_name = (file_name or "").lower()
        if lower_name.endswith(".ics") or "BEGIN:VEVENT" in file_content:
            calendar_events, ics_text = parse_ics_calendar(file_content, user_tz)
            if ics_text:
                segments.append(f"[Calendar file: {file_name or 'calendar.ics'}]\n{ics_text}")
        elif lower_name.endswith(".json"):
            parsed_chat = parse_chat_json(file_content)
            segments.append(f"[Chat export: {file_name or 'chat.json'}]\n{parsed_chat}")
        else:
            segments.append(f"[Uploaded file: {file_name or 'notes.txt'}]\n{file_content.strip()}")

    return {
        "combined_text": "\n\n".join(segments).strip(),
        "calendar_events": calendar_events,
    }
