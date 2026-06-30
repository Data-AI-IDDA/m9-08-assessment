"""
Tool: calculate
---------------
Takes the list of topics with their estimated hours and the number of
days until the exam, then produces a day-by-day study schedule and
a structured cost/time breakdown.

This is a pure-Python calculation tool — no I/O, no network calls.
"""

from typing import Any


def calculate(
    topics_with_hours: list[dict[str, Any]],
    days_available: int,
    hours_per_day: float = 3.0,
) -> dict[str, Any]:
    """
    Build a daily study schedule.

    Args:
        topics_with_hours: List of dicts, each with at least:
                           { "topic_id", "topic_name", "adjusted_hours",
                             "difficulty" }
        days_available:    Number of days until the exam (must be >= 1).
        hours_per_day:     How many hours the student can study per day
                           (default 3.0).

    Returns:
        A structured dict with:
          - total_hours_needed
          - total_hours_available
          - feasible (bool): can it be done in time?
          - hours_per_day (used)
          - days_available (used)
          - daily_schedule: list of { day, date_label, sessions }
          - summary_by_difficulty
          - recommendation
        OR an error dict on bad inputs.
    """

    # ── INPUT VALIDATION ────────────────────────────────────────────────────
    if not isinstance(topics_with_hours, list) or len(topics_with_hours) == 0:
        return {"error": True, "message": "topics_with_hours must be a non-empty list."}

    try:
        days_available = int(days_available)
    except (TypeError, ValueError):
        return {"error": True, "message": "days_available must be an integer."}

    if days_available < 1:
        return {"error": True, "message": "days_available must be at least 1."}

    try:
        hours_per_day = float(hours_per_day)
    except (TypeError, ValueError):
        hours_per_day = 3.0

    hours_per_day = max(0.5, min(12.0, hours_per_day))  # clamp to sane range

    # ── CORE CALCULATION ────────────────────────────────────────────────────
    total_hours_needed = sum(
        float(t.get("adjusted_hours", 0)) for t in topics_with_hours
    )
    total_hours_available = round(days_available * hours_per_day, 1)
    feasible = total_hours_needed <= total_hours_available

    # Sort topics: prerequisites first (easy → medium → hard as a proxy)
    difficulty_order = {"easy": 0, "medium": 1, "hard": 2}
    sorted_topics = sorted(
        topics_with_hours,
        key=lambda t: difficulty_order.get(t.get("difficulty", "medium"), 1),
    )

    # Build day-by-day schedule by filling each day up to hours_per_day
    daily_schedule = []
    day_num = 1
    current_day_hours = 0.0
    current_day_sessions: list[dict] = []

    for topic in sorted_topics:
        hours_left = float(topic.get("adjusted_hours", 0))
        topic_name = topic.get("topic_name", "Unknown")
        topic_id = topic.get("topic_id", "?")

        while hours_left > 0:
            space_today = round(hours_per_day - current_day_hours, 1)
            if space_today <= 0:
                # Current day is full — save it and start a new one
                daily_schedule.append(
                    {
                        "day": day_num,
                        "label": f"Day {day_num}",
                        "total_hours": round(current_day_hours, 1),
                        "sessions": current_day_sessions,
                    }
                )
                day_num += 1
                current_day_hours = 0.0
                current_day_sessions = []
                space_today = hours_per_day

            session_hours = round(min(hours_left, space_today), 1)
            current_day_sessions.append(
                {
                    "topic_id": topic_id,
                    "topic_name": topic_name,
                    "hours": session_hours,
                }
            )
            current_day_hours = round(current_day_hours + session_hours, 1)
            hours_left = round(hours_left - session_hours, 1)

    # Flush the last partial day
    if current_day_sessions:
        daily_schedule.append(
            {
                "day": day_num,
                "label": f"Day {day_num}",
                "total_hours": round(current_day_hours, 1),
                "sessions": current_day_sessions,
            }
        )

    # Summary by difficulty
    summary: dict[str, dict] = {}
    for t in topics_with_hours:
        diff = t.get("difficulty", "unknown")
        summary.setdefault(diff, {"count": 0, "total_hours": 0.0})
        summary[diff]["count"] += 1
        summary[diff]["total_hours"] = round(
            summary[diff]["total_hours"] + float(t.get("adjusted_hours", 0)), 1
        )

    # Recommendation message
    if feasible:
        slack = round(total_hours_available - total_hours_needed, 1)
        recommendation = (
            f"✅ Feasible! You need {total_hours_needed}h and have "
            f"{total_hours_available}h available — {slack}h buffer. "
            f"Stick to {hours_per_day}h/day and you'll finish in "
            f"{len(daily_schedule)} day(s)."
        )
    else:
        shortfall = round(total_hours_needed - total_hours_available, 1)
        recommendation = (
            f"⚠️  Tight! You need {total_hours_needed}h but only have "
            f"{total_hours_available}h ({days_available}d × {hours_per_day}h). "
            f"Shortfall: {shortfall}h. Consider increasing daily hours or "
            f"focusing on high-difficulty topics first."
        )

    return {
        "error": False,
        "total_hours_needed": round(total_hours_needed, 1),
        "total_hours_available": total_hours_available,
        "feasible": feasible,
        "hours_per_day": hours_per_day,
        "days_available": days_available,
        "days_scheduled": len(daily_schedule),
        "daily_schedule": daily_schedule,
        "summary_by_difficulty": summary,
        "recommendation": recommendation,
    }
