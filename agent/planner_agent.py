"""LLM adapter for the Study Planner agent."""

from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv
from google import genai

from agent.prompts import SYSTEM_PROMPT


MODEL_NAME = "models/gemma-4-26b-a4b-it"


class PlannerAgent:
    """Small wrapper around the Google GenAI model used by the agent loop."""

    def __init__(self, model_name: str = MODEL_NAME) -> None:
        load_dotenv()
        self.model_name = model_name
        self.client = genai.Client(api_key=os.getenv("GOOGLE_API_KEY"))

    def next_action(self, user_prompt: str, scratchpad: list[dict[str, Any]]) -> dict[str, Any]:
        prompt = self._build_prompt(user_prompt, scratchpad)
        response = self.client.models.generate_content(
            model=self.model_name,
            contents=prompt,
        )
        text = response.text or ""
        return _parse_json_object(text)

    def _build_prompt(self, user_prompt: str, scratchpad: list[dict[str, Any]]) -> str:
        return (
            f"{SYSTEM_PROMPT}\n\n"
            f"User request:\n{user_prompt}\n\n"
            f"Previous tool calls and observations:\n{json.dumps(scratchpad, indent=2)}\n\n"
            "Choose the next action now."
        )


def _parse_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    fence = chr(96) * 3
    if cleaned.startswith(fence):
        cleaned = cleaned.strip(chr(96)).strip()
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
    return json.loads(cleaned)
