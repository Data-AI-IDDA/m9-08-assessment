"""
Tool: list_topics
-----------------
Returns the list of topics for a given exam subject.
Reads from a local JSON data file — no real backend needed.

Safety note: topic IDs and names are validated against the known
data file before being passed to other tools.
"""

import json
import os
from typing import Any

# Path to the local topics data
DATA_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "topics.json")

# Allowed exam keys — input is validated against this whitelist
VALID_EXAM_KEYS = {"machine_learning", "python_advanced", "data_structures"}


def list_topics(exam_subject: str) -> dict[str, Any]:
    """
    List all topics for a given exam subject.

    Args:
        exam_subject: One of 'machine_learning', 'python_advanced',
                      or 'data_structures'.

    Returns:
        A dict with:
          - exam_name: human-readable exam title
          - exam_date_days_away: how many days until the exam
          - topics: list of topic dicts (id, name, difficulty, prerequisite)
          - topic_count: integer count
        OR an error dict if the subject is unknown.
    """

    # ── SAFETY MITIGATION ──────────────────────────────────────────────────
    # Validate the exam_subject argument against a strict whitelist BEFORE
    # touching the file system or returning any data.
    # This guards against prompt-injection attacks where a malicious payload
    # in a user message or a tool result tries to pass an unexpected value
    # (e.g. a path-traversal string like "../../etc/passwd" or an unknown key
    # that could cause the agent to hallucinate topics).
    # ───────────────────────────────────────────────────────────────────────
    exam_subject_clean = str(exam_subject).strip().lower()

    if exam_subject_clean not in VALID_EXAM_KEYS:
        return {
            "error": True,
            "message": (
                f"Unknown exam subject '{exam_subject}'. "
                f"Valid options are: {sorted(VALID_EXAM_KEYS)}"
            ),
            "topics": [],
        }

    # Load data from the local file
    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        return {
            "error": True,
            "message": f"Data file could not be read: {exc}",
            "topics": [],
        }

    exam_data = data["exams"][exam_subject_clean]

    return {
        "error": False,
        "exam_name": exam_data["name"],
        "exam_date_days_away": exam_data["exam_date_days_away"],
        "topics": exam_data["topics"],
        "topic_count": len(exam_data["topics"]),
    }
