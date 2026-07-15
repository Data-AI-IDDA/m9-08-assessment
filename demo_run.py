"""
demo_run.py
===========
Demonstrates the full agent TOOL CALL CHAIN without needing a real
Gemini API key. It simulates the exact sequence the agent would follow,
calling the real tool functions, and prints the final structured JSON.

Run:
    python demo_run.py

This is the "captured run" referenced in the README.
"""

import json
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from tools.list_topics import list_topics
from tools.estimate_effort import estimate_effort
from tools.calculate import calculate


def run_demo():
    print("=" * 60)
    print("STUDY PLANNER AGENT — DEMO RUN (no API key needed)")
    print("=" * 60)

    goal = (
        "Build me a study plan for the machine_learning exam. "
        "I have average prior knowledge (5/10) on all topics. "
        "I can study 3 hours per day."
    )
    print(f"\nGOAL: {goal}\n")

    # ── Step 1: Agent calls list_topics ──────────────────────────────────────
    print("[Step 1] Tool call: list_topics(exam_subject='machine_learning')")
    topics_result = list_topics("machine_learning")
    assert not topics_result["error"], "list_topics failed!"

    print(
        f"  ✓ Exam: {topics_result['exam_name']} | "
        f"{topics_result['topic_count']} topics | "
        f"Exam in {topics_result['exam_date_days_away']} days\n"
    )

    # ── Step 2: Agent calls estimate_effort for EACH topic ────────────────────
    topics_with_hours = []
    for i, topic in enumerate(topics_result["topics"], start=2):
        print(
            f"[Step {i}] Tool call: estimate_effort("
            f"topic_id='{topic['id']}', "
            f"difficulty='{topic['difficulty']}', "
            f"prior_knowledge=5)"
        )
        effort_result = estimate_effort(
            topic_id=topic["id"],
            topic_name=topic["name"],
            difficulty=topic["difficulty"],
            prior_knowledge=5,
        )
        assert not effort_result["error"], f"estimate_effort failed for {topic['id']}"

        print(f"  ✓ {topic['name']} → {effort_result['adjusted_hours']}h")
        print(f"     ({effort_result['note']})\n")

        topics_with_hours.append(
            {
                "topic_id": effort_result["topic_id"],
                "topic_name": effort_result["topic_name"],
                "difficulty": effort_result["difficulty"],
                "adjusted_hours": effort_result["adjusted_hours"],
            }
        )

    # ── Step 3: Agent calls calculate ────────────────────────────────────────
    step_num = 2 + len(topics_result["topics"])
    print(
        f"[Step {step_num}] Tool call: calculate("
        f"topics_with_hours=[...{len(topics_with_hours)} topics...], "
        f"days_available={topics_result['exam_date_days_away']}, "
        f"hours_per_day=3.0)"
    )
    calc_result = calculate(
        topics_with_hours=topics_with_hours,
        days_available=topics_result["exam_date_days_away"],
        hours_per_day=3.0,
    )
    assert not calc_result["error"], "calculate failed!"

    print(f"  ✓ Schedule built: {calc_result['days_scheduled']} days")
    print(f"  ✓ {calc_result['recommendation']}\n")

    # ── Build structured output (what the agent returns as final JSON) ────────
    structured_plan = {
        "exam": topics_result["exam_name"],
        "days_until_exam": topics_result["exam_date_days_away"],
        "total_hours_needed": calc_result["total_hours_needed"],
        "total_hours_available": calc_result["total_hours_available"],
        "feasible": calc_result["feasible"],
        "recommendation": calc_result["recommendation"],
        "topics": [
            {
                "topic_id": t["topic_id"],
                "topic_name": t["topic_name"],
                "difficulty": t["difficulty"],
                "hours": t["adjusted_hours"],
            }
            for t in topics_with_hours
        ],
        "daily_schedule": calc_result["daily_schedule"],
    }

    # ── Print safety mitigation demo ──────────────────────────────────────────
    print("─" * 60)
    print("SAFETY MITIGATION DEMO: Invalid input validation")
    print("─" * 60)

    bad1 = list_topics("../../etc/passwd")
    print(f"list_topics('../../etc/passwd') → error: {bad1['message']}")

    bad2 = estimate_effort("injected_id", "Fake Topic", "super_easy", 5)
    print(f"estimate_effort(bad topic_id) → error: {bad2['message']}")

    bad3 = estimate_effort("ml_01", "Linear Regression", "hard", prior_knowledge=999)
    print(f"estimate_effort(pk=999, clamped) → {bad3['adjusted_hours']}h (pk clamped to 10)\n")

    # ── Final structured output ────────────────────────────────────────────────
    print("=" * 60)
    print("FINAL STRUCTURED OUTPUT (JSON)")
    print("=" * 60)
    print(json.dumps(structured_plan, indent=2))

    return structured_plan


if __name__ == "__main__":
    run_demo()
