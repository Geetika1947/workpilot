# ==============================================================================
# File: gemini_client.py
# Project: WorkPilot (AI Work Planner)
# Purpose:
#     Wrapper around the official google-genai SDK responsible for:
#       1. Constructing authenticated genai.Client instances using config.py.
#       2. Sending plain-text and schema-constrained JSON prompts to Gemini.
#       3. Retrying transient HTTP 503 errors with exponential backoff.
#       4. Automatically falling back from config.MODEL_NAME to
#          config.FALLBACK_MODEL on repeated errors so agents stay resilient.
#       5. Logging every function call and every Gemini API interaction
#          (model, prompt, config, output) to logs/gemini_calls.jsonl while
#          guaranteeing GEMINI_API_KEY is never logged or printed.
# ==============================================================================

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
import functools
import inspect
import json
import time
from typing import Any, TypeVar

from google import genai
from google.genai import errors, types

import config

T = TypeVar("T")


def _serialize_for_log(value: Any) -> Any:
    """Convert arbitrary Python objects into JSON-serializable structures.

    Args:
        value: Value to serialize safely for JSONL logging.

    Returns:
        A JSON-serializable primitive, list, or dictionary representation.
    """
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        return [_serialize_for_log(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _serialize_for_log(v) for k, v in value.items()}
    return repr(value)


def _write_jsonl_record(record: dict[str, Any]) -> None:
    """Write a single JSON object as a line in logs/gemini_calls.jsonl.

    Args:
        record: Dictionary payload to append to the JSONL log file.
    """
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    with config.LOG_FILE_PATH.open("a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(record, ensure_ascii=False) + "\n")


def log_function_call(
    function_name: str,
    arguments: dict[str, Any] | None = None,
    output: Any = None,
    error: str | None = None,
) -> None:
    """Record a function invocation entry in logs/gemini_calls.jsonl.

    Args:
        function_name: Qualified name of the invoked function.
        arguments: Sanitized mapping of parameter names to values.
        output: Sanitized return value of the function.
        error: Optional error summary if an exception occurred.
    """
    record: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": "function_call",
        "function": function_name,
        "arguments": _serialize_for_log(arguments or {}),
        "output": _serialize_for_log(output),
    }
    if error is not None:
        record["error"] = error
    _write_jsonl_record(record)


def log_gemini_call(
    model: str,
    prompt: Any,
    generation_config: dict[str, Any] | None,
    output: Any,
    attempt: int = 1,
    error: str | None = None,
) -> None:
    """Record a Gemini API call entry in logs/gemini_calls.jsonl.

    Captures model, prompt, config, and output for every Gemini SDK request,
    never including credentials or client authentication state.

    Args:
        model: Gemini model identifier (or endpoint label such as models.list).
        prompt: Input prompt or contents sent to Gemini.
        generation_config: Configuration dictionary passed to the model call.
        output: Extracted model response text or structured summary.
        attempt: 1-based attempt number for retry tracking.
        error: Optional error message when an attempt fails.
    """
    record: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": "gemini_call",
        "model": model,
        "prompt": _serialize_for_log(prompt),
        "config": _serialize_for_log(generation_config),
        "output": _serialize_for_log(output),
        "attempt": attempt,
    }
    if error is not None:
        record["error"] = error
    _write_jsonl_record(record)


def logged_call(
    *,
    redact_output: bool = False,
    redact_args: frozenset[str] = frozenset(),
) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Create a decorator that logs every call to a function in JSONL format.

    Args:
        redact_output: When True, replaces the logged return value with
            '[REDACTED]' (useful for client objects or sensitive values).
        redact_args: Parameter names whose values must be replaced with
            '[REDACTED]' before writing to the log.

    Returns:
        A decorator preserving the wrapped function's signature and docstring.
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        """Wrap the target callable so inputs and outputs are logged.

        Args:
            func: Callable to instrument with JSONL logging.

        Returns:
            Wrapped callable that writes a function_call log entry on exit.
        """
        signature = inspect.signature(func)
        qualified_name = f"{func.__module__}.{func.__qualname__}"

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> T:
            """Execute the wrapped function and log its sanitized arguments and result."""
            bound = signature.bind_partial(*args, **kwargs)
            bound.apply_defaults()
            safe_args = {
                name: ("[REDACTED]" if name in redact_args else val)
                for name, val in bound.arguments.items()
            }
            try:
                result = func(*args, **kwargs)
            except Exception as exc:
                log_function_call(
                    function_name=qualified_name,
                    arguments=safe_args,
                    error=f"{type(exc).__name__}: {exc}",
                )
                raise
            logged_result: Any = "[REDACTED]" if redact_output else result
            log_function_call(
                function_name=qualified_name,
                arguments=safe_args,
                output=logged_result,
            )
            return result

        return wrapper

    return decorator


@logged_call()
def is_retryable_503(exc: Exception) -> bool:
    """Determine whether an exception represents an HTTP 503 Gemini error.

    Args:
        exc: Exception raised during a google-genai SDK request.

    Returns:
        True if the error corresponds to HTTP status 503, otherwise False.
    """
    if isinstance(exc, errors.APIError):
        return getattr(exc, "code", None) == config.RETRYABLE_STATUS_CODE
    return False


@logged_call(redact_output=True)
def create_client() -> genai.Client:
    """Instantiate a google-genai Client authenticated with GEMINI_API_KEY.

    Loads the API key from .env via config.load_api_key() and redacts the
    returned client instance in logs so credentials cannot leak.

    Returns:
        Configured google.genai.Client ready to issue Gemini requests.
    """
    api_key = config.load_api_key()
    return genai.Client(api_key=api_key)


@logged_call(redact_args=frozenset({"operation"}))
def call_with_503_retry(
    operation: Callable[[], T],
    *,
    model: str,
    prompt: Any,
    generation_config: dict[str, Any] | None,
    extract_output: Callable[[T], Any] | None = None,
) -> T:
    """Execute a Gemini SDK operation with exponential backoff on HTTP 503.

    Logs each Gemini attempt (both failures and final output) to
    logs/gemini_calls.jsonl using log_gemini_call.

    Args:
        operation: Zero-argument callable performing the google-genai call.
        model: Model name or API operation identifier for logging.
        prompt: Prompt payload sent to Gemini (or None for non-prompt calls).
        generation_config: Configuration dictionary associated with the call.
        extract_output: Optional transformer converting the raw SDK result into
            the output value recorded in logs/gemini_calls.jsonl.

    Returns:
        The raw return value produced by operation().

    Raises:
        Exception: Re-raises non-503 errors immediately, or the final 503 error
            once config.MAX_RETRIES retries are exhausted.
    """
    backoff_seconds = config.INITIAL_BACKOFF_SECONDS
    max_attempts = config.MAX_RETRIES + 1

    for attempt in range(1, max_attempts + 1):
        try:
            result = operation()
            logged_output = extract_output(result) if extract_output else result
            log_gemini_call(
                model=model,
                prompt=prompt,
                generation_config=generation_config,
                output=logged_output,
                attempt=attempt,
            )
            return result
        except Exception as exc:
            log_gemini_call(
                model=model,
                prompt=prompt,
                generation_config=generation_config,
                output=None,
                attempt=attempt,
                error=f"{type(exc).__name__} (code={getattr(exc, 'code', None)})",
            )
            if not is_retryable_503(exc) or attempt >= max_attempts:
                raise
            time.sleep(backoff_seconds)
            backoff_seconds *= config.BACKOFF_MULTIPLIER

    raise RuntimeError("Unreachable retry loop exit in call_with_503_retry.")


@logged_call()
def _invoke_model_once(
    prompt: str,
    model: str,
    effective_config: dict[str, Any],
    response_schema: Any | None = None,
) -> str:
    """Run a single model target with 503 retry and optional response schema.

    Args:
        prompt: Text prompt sent to Gemini.
        model: Target Gemini model ID.
        effective_config: Dict of GenerateContentConfig scalar parameters.
        response_schema: Optional Pydantic model class for structured output.

    Returns:
        Plain or JSON text returned by Gemini.
    """
    client = create_client()
    sdk_kwargs: dict[str, Any] = dict(effective_config)
    log_cfg: dict[str, Any] = dict(effective_config)
    if response_schema is not None:
        sdk_kwargs["response_mime_type"] = "application/json"
        sdk_kwargs["response_schema"] = response_schema
        log_cfg["response_mime_type"] = "application/json"
        log_cfg["response_schema"] = getattr(response_schema, "__name__", str(response_schema))

    sdk_config = types.GenerateContentConfig(**sdk_kwargs)

    def _invoke() -> types.GenerateContentResponse:
        """Perform a single generate_content call via google-genai."""
        return client.models.generate_content(
            model=model,
            contents=prompt,
            config=sdk_config,
        )

    def _extract_text(response: types.GenerateContentResponse) -> str:
        """Extract plain text from a GenerateContentResponse object."""
        return response.text or ""

    response = call_with_503_retry(
        _invoke,
        model=model,
        prompt=prompt,
        generation_config=log_cfg,
        extract_output=_extract_text,
    )
    return response.text or ""


@logged_call()
def send_prompt(
    prompt: str,
    model: str = config.MODEL_NAME,
    generation_config: dict[str, Any] | None = None,
    allow_fallback: bool = True,
) -> str:
    """Send a text prompt to Gemini, retrying on 503 with fallback model support.

    Args:
        prompt: Text prompt to send to the Gemini model.
        model: Gemini model identifier (defaults to config.MODEL_NAME).
        generation_config: Optional dictionary of GenerateContentConfig fields.
        allow_fallback: When True and model != config.FALLBACK_MODEL, falls back
            to config.FALLBACK_MODEL if the primary model fails.

    Returns:
        Text response returned by the Gemini model.
    """
    if model == "MODEL_ID_HERE" or not model.strip():
        raise ValueError(
            "MODEL_NAME in config.py is not set. Run list_models.py and update config.py."
        )
    effective_config = dict(
        config.DEFAULT_GENERATION_CONFIG
        if generation_config is None
        else generation_config
    )
    try:
        return _invoke_model_once(prompt=prompt, model=model, effective_config=effective_config)
    except Exception:
        if allow_fallback and config.FALLBACK_MODEL and model != config.FALLBACK_MODEL:
            return _invoke_model_once(
                prompt=prompt,
                model=config.FALLBACK_MODEL,
                effective_config=effective_config,
            )
        raise


@logged_call()
def send_structured_prompt(
    prompt: str,
    response_schema: Any,
    model: str = config.MODEL_NAME,
    generation_config: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Send a schema-constrained JSON prompt to Gemini with fallback model support.

    Attempts config.MODEL_NAME first (with 503 exponential backoff), then
    automatically falls back to config.FALLBACK_MODEL on repeated errors.

    Args:
        prompt: Structured instruction prompt.
        response_schema: Pydantic BaseModel class defining the JSON schema.
        model: Primary Gemini model identifier (defaults to config.MODEL_NAME).
        generation_config: Optional override dict for generation config.

    Returns:
        Tuple of (json_text, model_used).
    """
    effective_config = dict(
        config.JSON_GENERATION_CONFIG
        if generation_config is None
        else generation_config
    )
    try:
        text = _invoke_model_once(
            prompt=prompt,
            model=model,
            effective_config=effective_config,
            response_schema=response_schema,
        )
        return text, model
    except Exception:
        if config.FALLBACK_MODEL and model != config.FALLBACK_MODEL:
            text = _invoke_model_once(
                prompt=prompt,
                model=config.FALLBACK_MODEL,
                effective_config=effective_config,
                response_schema=response_schema,
            )
            return text, config.FALLBACK_MODEL
        raise
