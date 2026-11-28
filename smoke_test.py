# ==============================================================================
# File: smoke_test.py
# Project: WorkPilot (AI Work Planner)
# Purpose:
#     Minimal end-to-end connectivity check for WorkPilot. Sends the smoke-test
#     prompt defined in config.py to the configured Gemini model via
#     gemini_client.send_prompt(), asks the model to reply "ok", and prints
#     the model's response to stdout.
#
# Observability & Safety:
#     - Relies entirely on config.py for model name and prompt configuration.
#     - Logs all function calls and the Gemini request/response to
#       logs/gemini_calls.jsonl without ever exposing GEMINI_API_KEY.
# ==============================================================================

from __future__ import annotations

import config
import gemini_client


@gemini_client.logged_call()
def run_smoke_test() -> str:
    """Send the smoke-test prompt asking Gemini to reply 'ok'.

    Returns:
        Stripped text response returned by the configured Gemini model.
    """
    reply = gemini_client.send_prompt(prompt=config.SMOKE_TEST_PROMPT)
    return reply.strip()


@gemini_client.logged_call()
def main() -> None:
    """Execute the smoke test and print the model's reply."""
    print(run_smoke_test())


if __name__ == "__main__":
    main()
