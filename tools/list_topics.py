"""Tool for listing exam topics by subject."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


SUBJECTS_PATH = Path("data/subjects.json")


def list_topics(arguments: dict[str, Any], context: dict[str, Any]) -> list[str]:
    from agent.agent_loop import ToolArgumentError

    subject = arguments["subject"]
    data = json.loads(SUBJECTS_PATH.read_text(encoding="utf-8"))

    if subject not in data:
        raise ToolArgumentError("subject must exist in subjects.json.")

    topics = list(data[subject]["topics"].keys())
    context["subject"] = subject
    context["listed_topics"] = topics
    return topics
