"""
Study Planner Agent — Tool Definitions
Tools: list_topics, estimate_effort, calculate_plan
"""

import json
import os
from typing import Optional

# ── Safety: allowed difficulty values ──────────────────────────────────────────
VALID_DIFFICULTIES = {"easy", "medium", "hard"}
HOURS_BY_DIFFICULTY = {"easy": 2, "medium": 4, "hard": 7}
MAX_DAYS = 365
MIN_HOURS_PER_DAY = 1
MAX_HOURS_PER_DAY = 12

DATA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "topics.json")


# ── Tool 1: list_topics ────────────────────────────────────────────────────────
def list_topics(filter_difficulty: Optional[str] = None) -> dict:
    """
    Returns the list of ML exam topics from the local data file.

    Args:
        filter_difficulty: Optional filter — 'easy', 'medium', or 'hard'.
                           If omitted, all topics are returned.

    Returns:
        dict with 'exam' name and 'topics' list, or 'error' key on failure.
    """
    # Safety: validate argument before touching the file
    if filter_difficulty is not None:
        filter_difficulty = str(filter_difficulty).strip().lower()
        if filter_difficulty not in VALID_DIFFICULTIES:
            return {
                "error": (
                    f"Invalid difficulty '{filter_difficulty}'. "
                    f"Must be one of: {sorted(VALID_DIFFICULTIES)}"
                )
            }

    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {"error": f"Data file not found at {DATA_PATH}"}
    except json.JSONDecodeError as exc:
        return {"error": f"Data file is corrupted: {exc}"}

    topics = data.get("topics", [])
    if filter_difficulty:
        topics = [t for t in topics if t.get("difficulty") == filter_difficulty]

    return {"exam": data.get("exam", "Unknown"), "topics": topics}


# ── Tool 2: estimate_effort ────────────────────────────────────────────────────
def estimate_effort(topic_ids: list[str]) -> dict:
    """
    Estimates study hours for each requested topic.

    Args:
        topic_ids: List of topic id strings (e.g. ['ml_basics', 'neural_nets']).

    Returns:
        dict mapping each topic_id to hours and difficulty, or 'error' on failure.
    """
    # Safety: must be a non-empty list of strings
    if not isinstance(topic_ids, list) or len(topic_ids) == 0:
        return {"error": "topic_ids must be a non-empty list of strings."}

    sanitized_ids = []
    for tid in topic_ids:
        if not isinstance(tid, str):
            return {"error": f"Each topic_id must be a string, got: {type(tid).__name__}"}
        tid = tid.strip()
        if not tid:
            return {"error": "topic_ids must not contain empty strings."}
        sanitized_ids.append(tid)

    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        return {"error": str(exc)}

    topic_map = {t["id"]: t for t in data.get("topics", [])}

    estimates = {}
    unknown = []
    for tid in sanitized_ids:
        if tid not in topic_map:
            unknown.append(tid)
            continue
        topic = topic_map[tid]
        difficulty = topic.get("difficulty", "medium")
        hours = HOURS_BY_DIFFICULTY.get(difficulty, 4)
        estimates[tid] = {
            "name": topic["name"],
            "difficulty": difficulty,
            "estimated_hours": hours,
        }

    result = {"estimates": estimates}
    if unknown:
        result["warnings"] = [f"Unknown topic id(s): {unknown}"]
    return result


# ── Tool 3: calculate_plan ─────────────────────────────────────────────────────
def calculate_plan(
    effort_estimates: dict,
    available_days: int,
    hours_per_day: float,
) -> dict:
    """
    Builds a structured study plan from effort estimates.

    Args:
        effort_estimates: Output of estimate_effort (the 'estimates' dict).
        available_days:   How many days the student has until the exam (1–365).
        hours_per_day:    How many hours per day the student can study (1–12).

    Returns:
        A structured JSON plan with per-day assignments and a cost breakdown.
    """
    # Safety: validate numeric inputs
    try:
        available_days = int(available_days)
        hours_per_day = float(hours_per_day)
    except (ValueError, TypeError):
        return {"error": "available_days must be an integer and hours_per_day a number."}

    if not (1 <= available_days <= MAX_DAYS):
        return {"error": f"available_days must be between 1 and {MAX_DAYS}."}
    if not (MIN_HOURS_PER_DAY <= hours_per_day <= MAX_HOURS_PER_DAY):
        return {
            "error": (
                f"hours_per_day must be between {MIN_HOURS_PER_DAY} "
                f"and {MAX_HOURS_PER_DAY}."
            )
        }
    if not isinstance(effort_estimates, dict) or not effort_estimates:
        return {"error": "effort_estimates must be a non-empty dict."}

    total_hours_needed = sum(
        v.get("estimated_hours", 0) for v in effort_estimates.values()
    )
    total_hours_available = available_days * hours_per_day
    feasible = total_hours_needed <= total_hours_available

    # Distribute topics across days
    schedule = []
    current_day = 1
    day_hours_used = 0.0

    for topic_id, info in effort_estimates.items():
        needed = info.get("estimated_hours", 0)
        remaining = needed
        while remaining > 0:
            space = hours_per_day - day_hours_used
            if space <= 0:
                current_day += 1
                day_hours_used = 0.0
                space = hours_per_day
            chunk = min(remaining, space)
            schedule.append(
                {
                    "day": current_day,
                    "topic_id": topic_id,
                    "topic_name": info.get("name", topic_id),
                    "hours": chunk,
                }
            )
            day_hours_used += chunk
            remaining -= chunk

    return {
        "exam": "Machine Learning Fundamentals",
        "available_days": available_days,
        "hours_per_day": hours_per_day,
        "total_hours_available": total_hours_available,
        "total_hours_needed": round(total_hours_needed, 1),
        "feasible": feasible,
        "warning": (
            None
            if feasible
            else (
                f"Not enough time! You need {total_hours_needed}h "
                f"but only have {total_hours_available}h."
            )
        ),
        "schedule": schedule,
        "summary": {
            "total_topics": len(effort_estimates),
            "total_study_hours": round(total_hours_needed, 1),
            "days_needed": current_day,
            "days_available": available_days,
        },
    }
