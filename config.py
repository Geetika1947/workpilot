# ==============================================================================
# File: config.py
# Project: WorkPilot (AI Work Planner)
# Purpose:
#     Single source of truth for all WorkPilot configuration constants, Gemini
#     model identifiers (primary + fallback), file system paths, retry/backoff
#     parameters, default user profile settings, Google OAuth minimal scopes,
#     and secure loading of environment variables from .env.
#
# Security & Design Notes:
#     - All model names and tunable parameters live strictly in this module.
#     - Secrets (GEMINI_API_KEY, APP_SESSION_SECRET) are read from .env and are
#       NEVER hardcoded, printed, returned to clients, or written to
#       logs/gemini_calls.jsonl.
#     - Only public client identifiers (Firebase Web config & OAuth Client ID)
#       are exposed via get_public_client_config() for /api/config.
# ==============================================================================

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
from typing import Any

PROJECT_ROOT: Path = Path(__file__).resolve().parent
ENV_FILE_PATH: Path = PROJECT_ROOT / ".env"
ENV_API_KEY_NAME: str = "GEMINI_API_KEY"

LOG_DIR: Path = PROJECT_ROOT / "logs"
LOG_FILE_PATH: Path = LOG_DIR / "gemini_calls.jsonl"

DATA_DIR: Path = PROJECT_ROOT / "data"
DEMO_DATA_DIR: Path = DATA_DIR / "demo"
USERS_DATA_DIR: Path = DATA_DIR / "users"

STATIC_DIR: Path = PROJECT_ROOT / "static"

APP_TITLE: str = "WorkPilot — AI Command Center"
APP_VERSION: str = "1.0.0"
APP_HOST: str = "127.0.0.1"
APP_PORT: int = 8000

# Primary Gemini model and automatic fallback model on repeated errors.
MODEL_NAME: str = "gemini-4-neon"
FALLBACK_MODEL: str = "gemini-2.5-flash"

# Default generation settings passed to google-genai generate_content calls.
DEFAULT_GENERATION_CONFIG: dict[str, Any] = {
    "temperature": 0.2,
}

# Structured JSON generation settings for Gemini agents.
JSON_GENERATION_CONFIG: dict[str, Any] = {
    "temperature": 0.2,
    "response_mime_type": "application/json",
}

# Exponential backoff settings for HTTP 503 retries on Gemini API calls.
RETRYABLE_STATUS_CODE: int = 503
MAX_RETRIES: int = 3
INITIAL_BACKOFF_SECONDS: float = 1.0
BACKOFF_MULTIPLIER: float = 2.0

# Prompt used by smoke_test.py to verify end-to-end model connectivity.
SMOKE_TEST_PROMPT: str = 'Reply with the single word "ok" and nothing else.'

# Default per-user settings (Phase 2).
DEFAULT_TIMEZONE: str = "Asia/Kolkata"
DEFAULT_WORK_START: str = "09:00"
DEFAULT_WORK_END: str = "18:00"
DEFAULT_FOCUS_BLOCK_MINUTES: int = 60
DEFAULT_BREAK_MINUTES: int = 15
DEFAULT_MAX_FOCUS_HOURS: float = 5.0
DEFAULT_TASK_PRIORITY: str = "medium"
DEFAULT_OVERLOAD_ALERT: bool = True
DEFAULT_THEME: str = "light"
LUNCH_START_TIME: str = "12:30"
LUNCH_END_TIME: str = "13:15"

# Minimal Google OAuth 2.0 scopes requested incrementally per source (Phase 5).
GOOGLE_SCOPE_CALENDAR_READONLY: str = "https://www.googleapis.com/auth/calendar.readonly"
GOOGLE_SCOPE_GMAIL_READONLY: str = "https://www.googleapis.com/auth/gmail.readonly"
GOOGLE_SCOPE_TASKS: str = "https://www.googleapis.com/auth/tasks"

_EPHEMERAL_SESSION_SECRET: str = secrets.token_hex(32)


def _append_config_log(
    function_name: str,
    arguments: dict[str, Any],
    output: Any = None,
    error: str | None = None,
) -> None:
    """Append a sanitized function-call log entry to logs/gemini_calls.jsonl.

    Args:
        function_name: Fully qualified name of the function invoked.
        arguments: Non-sensitive input arguments passed to the function.
        output: Sanitized representation of the return value (never a secret).
        error: Optional error description if the function raised an exception.
    """
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    record: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": "function_call",
        "function": function_name,
        "arguments": arguments,
        "output": output,
    }
    if error is not None:
        record["error"] = error
    with LOG_FILE_PATH.open("a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(record, ensure_ascii=False) + "\n")


def _parse_dotenv_lines(raw_text: str) -> dict[str, str]:
    """Parse key-value assignments from raw .env file contents without logging values.

    Args:
        raw_text: Full text content read from a .env file.

    Returns:
        Dictionary mapping environment variable names to parsed string values.
    """
    parsed: dict[str, str] = {}
    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key:
            parsed[key] = value
    _append_config_log(
        function_name="config._parse_dotenv_lines",
        arguments={"line_count": len(raw_text.splitlines())},
        output={"keys_found": sorted(parsed.keys())},
    )
    return parsed


def _load_dotenv_map(dotenv_path: Path = ENV_FILE_PATH) -> dict[str, str]:
    """Read all key-value pairs from .env merged with process environment.

    Values are never logged.

    Args:
        dotenv_path: Path to the .env file.

    Returns:
        Mapping of environment variable names to string values.
    """
    values: dict[str, str] = {}
    if dotenv_path.is_file():
        try:
            from dotenv import dotenv_values  # type: ignore[import-not-found]

            raw_values = dotenv_values(dotenv_path)
            values = {k: (v or "").strip() for k, v in raw_values.items() if k}
        except ImportError:
            values = _parse_dotenv_lines(dotenv_path.read_text(encoding="utf-8"))
    for key, env_val in os.environ.items():
        if key not in values or not values[key]:
            values[key] = env_val.strip()
    return values


def get_env_var(
    name: str,
    default: str = "",
    *,
    is_secret: bool = True,
    dotenv_path: Path = ENV_FILE_PATH,
) -> str:
    """Retrieve a single environment variable from .env or os.environ safely.

    Args:
        name: Environment variable name.
        default: Default value when unset or empty.
        is_secret: When True, redacts the returned value in logs.
        dotenv_path: Path to the .env file.

    Returns:
        Trimmed string value or default.
    """
    values = _load_dotenv_map(dotenv_path)
    value = values.get(name, "").strip() or default
    _append_config_log(
        function_name="config.get_env_var",
        arguments={"name": name, "is_secret": is_secret},
        output="[REDACTED]" if is_secret else (bool(value)),
    )
    return value


def load_api_key(dotenv_path: Path = ENV_FILE_PATH) -> str:
    """Load GEMINI_API_KEY from .env without ever exposing its value.

    Args:
        dotenv_path: Path to the .env file containing GEMINI_API_KEY.

    Returns:
        The non-empty Gemini API key string.

    Raises:
        FileNotFoundError: If the .env file does not exist and env var is unset.
        ValueError: If GEMINI_API_KEY is missing or empty.
    """
    safe_args = {"dotenv_path": str(dotenv_path)}
    values = _load_dotenv_map(dotenv_path)
    api_key = (values.get(ENV_API_KEY_NAME) or "").strip()

    if not api_key:
        if not dotenv_path.is_file():
            err_msg = f"Missing .env file at {dotenv_path}"
            _append_config_log(
                function_name="config.load_api_key",
                arguments=safe_args,
                error=err_msg,
            )
            raise FileNotFoundError(err_msg)
        err_msg = f"{ENV_API_KEY_NAME} is missing or empty in {dotenv_path}"
        _append_config_log(
            function_name="config.load_api_key",
            arguments=safe_args,
            error=err_msg,
        )
        raise ValueError(err_msg)

    _append_config_log(
        function_name="config.load_api_key",
        arguments=safe_args,
        output="[REDACTED]",
    )
    return api_key


def get_session_secret() -> str:
    """Return the HMAC secret used to sign local profile session tokens.

    Reads APP_SESSION_SECRET from .env when set, otherwise falls back to a
    process-scoped cryptographically random key. Never logs the secret.

    Returns:
        Non-empty secret string for signing local tokens.
    """
    return get_env_var(
        "APP_SESSION_SECRET",
        default=_EPHEMERAL_SESSION_SECRET,
        is_secret=True,
    )


def get_public_client_config() -> dict[str, Any]:
    """Build the non-secret frontend configuration served by /api/config.

    Exposes only public Firebase Web App config and the public Google OAuth
    Web Client ID (never GEMINI_API_KEY or APP_SESSION_SECRET).

    Returns:
        Dictionary with firebase_configured, firebase config object,
        google_oauth_client_id, and minimal Google API scopes.
    """
    firebase_cfg = {
        "apiKey": get_env_var("FIREBASE_API_KEY", is_secret=True),
        "authDomain": get_env_var("FIREBASE_AUTH_DOMAIN", is_secret=False),
        "projectId": get_env_var("FIREBASE_PROJECT_ID", is_secret=False),
        "storageBucket": get_env_var("FIREBASE_STORAGE_BUCKET", is_secret=False),
        "messagingSenderId": get_env_var("FIREBASE_MESSAGING_SENDER_ID", is_secret=False),
        "appId": get_env_var("FIREBASE_APP_ID", is_secret=False),
    }
    firebase_configured = bool(
        firebase_cfg["apiKey"]
        and firebase_cfg["authDomain"]
        and firebase_cfg["projectId"]
    )
    oauth_client_id = get_env_var("GOOGLE_OAUTH_CLIENT_ID", is_secret=False)
    result = {
        "firebase_configured": firebase_configured,
        "firebase": firebase_cfg if firebase_configured else None,
        "google_oauth_client_id": oauth_client_id or None,
        "google_scopes": {
            "calendar": GOOGLE_SCOPE_CALENDAR_READONLY,
            "gmail": GOOGLE_SCOPE_GMAIL_READONLY,
            "tasks": GOOGLE_SCOPE_TASKS,
        },
        "default_timezone": DEFAULT_TIMEZONE,
    }
    _append_config_log(
        function_name="config.get_public_client_config",
        arguments={},
        output={
            "firebase_configured": firebase_configured,
            "has_oauth_client_id": bool(oauth_client_id),
        },
    )
    return result
