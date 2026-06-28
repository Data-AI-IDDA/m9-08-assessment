"""Tool for estimating study effort for a listed topic."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


SUBJECTS_PATH = Path("data/subjects.json")


def estimate_effort(arguments: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    from agent.agent_loop import ToolArgumentError

    topic = arguments["topic"]
    subject = context.get("subject")

    if not subject:
        raise ToolArgumentError("subject must be selected before estimating effort.")

    data = json.loads(SUBJECTS_PATH.read_text(encoding="utf-8"))
    hours = data[subject]["topics"].get(topic)

    if hours is None:
        raise ToolArgumentError("topic must come from list_topics output.")

    return {"topic": topic, "hours": hours}
