print("TOOLS FILE LOADED")

import json
from pathlib import Path

DATA_FILE = Path(__file__).parent / "data" / "topics.json"

# -----------------------------
# Reliability: Step limit
# -----------------------------

MAX_TOOL_CALLS = 10
tool_calls = 0


def check_step_limit():
    global tool_calls

    tool_calls += 1

    print(f"[STEP] Tool call {tool_calls}/{MAX_TOOL_CALLS}")

    if tool_calls > MAX_TOOL_CALLS:
        raise RuntimeError(
            f"Step limit exceeded ({MAX_TOOL_CALLS} tool calls)."
        )


def load_topics():
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def normalize(text: str):
    return text.strip().lower().replace("_", " ")


def resolve_subject(subject: str, data: dict):

    aliases = {
        "ml": "Machine Learning",
        "machine learning": "Machine Learning",
        "machine_learning": "Machine Learning",
        "python": "Python",
    }

    key = normalize(subject)

    if key in aliases:
        return aliases[key]

    for s in data:
        if normalize(s) == key:
            return s

    raise ValueError(
        f"Unknown subject: {subject}. "
        f"Available subjects: {list(data.keys())}"
    )


def list_topics(subject: str):

    check_step_limit()

    print(f"[TOOL] list_topics('{subject}')")

    data = load_topics()

    subject = resolve_subject(subject, data)

    return list(data[subject].keys())


def estimate_effort(subject: str, topic: str):

    check_step_limit()

    print(f"[TOOL] estimate_effort('{subject}', '{topic}')")

    data = load_topics()

    subject = resolve_subject(subject, data)

    if topic not in data[subject]:
        raise ValueError(
            f"Unknown topic: {topic}. "
            f"Available topics: {list(data[subject].keys())}"
        )

    return data[subject][topic]


def calculate_schedule(total_hours: int, days: int):

    check_step_limit()

    print(f"[TOOL] calculate_schedule({total_hours}, {days})")

    if total_hours <= 0:
        raise ValueError("Total hours must be greater than zero.")

    if days <= 0:
        raise ValueError("Days must be greater than zero.")

    if days > 365:
        raise ValueError("Days value is unrealistic.")

    return {
        "total_hours": total_hours,
        "days": days,
        "hours_per_day": round(total_hours / days, 2)
    }