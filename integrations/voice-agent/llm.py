"""The conversation model: Claude through the Anthropic SDK.

    pip install anthropic
    ant auth login            # or set ANTHROPIC_API_KEY

Each turn is one short request. The instructions are a stable, cached system
prompt; structured outputs guarantee the reply is valid JSON for the turn
schema, so there is no parsing guesswork on a live call.
"""

from __future__ import annotations

import os

from agent import TURN_SCHEMA

# The default model. For lower latency on live calls, set VOICE_AGENT_MODEL to a faster model.
MODEL = os.environ.get("VOICE_AGENT_MODEL", "claude-opus-5-5")


class ClaudeLLM:
    def __init__(self) -> None:
        import anthropic

        self._anthropic = anthropic
        # Short timeout and one retry: a caller is waiting on the line.
        self._client = anthropic.Anthropic(timeout=20.0, max_retries=1)

    def complete(self, system: str, messages: list[dict[str, str]]) -> str:
        response = self._client.beta.messages.create(
            model=MODEL,
            max_tokens=1024,  # a spoken turn is one or two sentences
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=messages,
            # Low effort keeps the pause before speaking short; thinking stays adaptive (the default).
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": TURN_SCHEMA}},
            # If a safety classifier declines the request, the API retries on a fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason == "refusal":
            raise RuntimeError("the model declined this turn")
        if response.stop_reason == "max_tokens":
            raise RuntimeError("the reply was cut off")
        return next(block.text for block in response.content if block.type == "text")
