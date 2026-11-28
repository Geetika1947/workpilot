# ==============================================================================
# File: list_models.py
# Project: WorkPilot (AI Work Planner)
# Purpose:
#     Command-line utility that authenticates with the google-genai SDK using
#     the GEMINI_API_KEY in .env and prints every Gemini model identifier
#     available to that key. Use the output of this script to choose a model
#     and set MODEL_NAME in config.py.
#
# Observability & Safety:
#     - Uses gemini_client for client creation, 503 exponential backoff retry,
#       and JSONL logging to logs/gemini_calls.jsonl.
#     - Never prints or logs the API key.
# ==============================================================================

from __future__ import annotations

import gemini_client


@gemini_client.logged_call()
def list_available_models() -> list[str]:
    """Fetch all Gemini model names accessible with the configured API key.

    Retries automatically on HTTP 503 via gemini_client.call_with_503_retry
    and logs both the Gemini API request and function call to
    logs/gemini_calls.jsonl.

    Returns:
        Sorted list of non-empty model name strings reported by the API.
    """
    client = gemini_client.create_client()

    def _fetch_names() -> list[str]:
        """Iterate over client.models.list() and collect model names."""
        names: list[str] = []
        for model_info in client.models.list():
            name = getattr(model_info, "name", None)
            if name:
                names.append(name)
        return sorted(names)

    return gemini_client.call_with_503_retry(
        _fetch_names,
        model="models.list",
        prompt=None,
        generation_config=None,
    )


@gemini_client.logged_call()
def main() -> None:
    """Print every available model name on its own line."""
    for model_name in list_available_models():
        print(model_name)


if __name__ == "__main__":
    main()
