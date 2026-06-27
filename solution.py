"""
Study Planner Agent
===================
Uses Google GenAI function-calling (hand-rolled loop) with three tools:
  1. list_topics      – returns topics for a given exam from topics.json
  2. estimate_effort  – estimates study hours per topic based on difficulty/weight
  3. calculate        – totals hours and distributes them across available days

Safety mitigation: Input validation before any tool call (argument sanitisation).
Reliability:       Step cap (MAX_STEPS) + graceful error handling throughout.
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types

# ── Config ─────────────────────────────────────────────────────────────────────
load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
if not API_KEY:
    sys.exit("ERROR: GEMINI_API_KEY not set. Copy .env.example → .env and add your key.")

MODEL = "gemini-3.1-flash-lite"
MAX_STEPS = 6          # reliability safeguard – agent can never loop more than this
TOPICS_FILE = Path(__file__).parent / "topics.json"
BASE_HOURS_PER_DIFFICULTY = 1.5   # hours baseline per difficulty point

# ── Load mock data ──────────────────────────────────────────────────────────────
with TOPICS_FILE.open() as f:
    TOPICS_DB: dict[str, Any] = json.load(f)

VALID_EXAMS = list(TOPICS_DB.keys())

# ══════════════════════════════════════════════════════════════════════════════
#  SAFETY MITIGATION – Input Validation
#  Defends against: malformed/malicious inputs that could produce nonsensical
#  study plans (e.g. negative days, absurdly large numbers, unknown exam names,
#  prompt-injection strings smuggled in as topic names, etc.).
#  Every tool validates its arguments before doing any work.
# ══════════════════════════════════════════════════════════════════════════════

_SAFE_NAME_RE = re.compile(r"^[a-zA-Z0-9_\- ]{1,80}$")

def _validate_exam_name(exam: str) -> str:
    """Normalise and validate the exam name."""
    exam = str(exam).strip().lower().replace(" ", "_")
    if not _SAFE_NAME_RE.match(exam):
        raise ValueError(f"Exam name contains invalid characters: {exam!r}")
    if exam not in TOPICS_DB:
        raise ValueError(
            f"Unknown exam {exam!r}. Available: {VALID_EXAMS}"
        )
    return exam


def _validate_days(days: Any) -> int:
    """Ensure days is a positive integer within a sensible range."""
    try:
        days = int(days)
    except (TypeError, ValueError):
        raise ValueError(f"'days_available' must be an integer, got {days!r}")
    if days <= 0:
        raise ValueError(f"'days_available' must be positive, got {days}")
    if days > 365:
        raise ValueError(f"'days_available' > 365 is unrealistic, got {days}")
    return days


def _sanitise_topic_list(raw: list[dict]) -> list[dict]:
    """
    Sanitise topics returned from storage.
    Strips any unexpected keys and clamps numeric fields to safe ranges.
    Defends against a poisoned topics.json injecting arbitrary data into
    the LLM's context (supply-chain / prompt-injection via tool output).
    """
    clean = []
    for t in raw:
        name = str(t.get("name", ""))[:120]           # cap length
        name = re.sub(r"[^\w\s\-&/()+]", "", name)   # strip special chars
        difficulty = max(1, min(10, int(t.get("difficulty", 3))))
        weight = max(0.1, min(10.0, float(t.get("weight", 1.0))))
        clean.append({"name": name, "difficulty": difficulty, "weight": weight})
    return clean


# ══════════════════════════════════════════════════════════════════════════════
#  TOOL IMPLEMENTATIONS
# ══════════════════════════════════════════════════════════════════════════════

def list_topics(exam_name: str) -> dict:
    """Return the list of topics for the requested exam."""
    try:
        exam = _validate_exam_name(exam_name)
        raw_topics = TOPICS_DB[exam]["topics"]
        topics = _sanitise_topic_list(raw_topics)        # sanitise before use
        return {"status": "ok", "exam": exam, "topics": topics}
    except ValueError as e:
        return {"status": "error", "message": str(e)}


def estimate_effort(exam_name: str) -> dict:
    """Estimate study hours per topic for the given exam."""
    try:
        exam = _validate_exam_name(exam_name)
        raw_topics = TOPICS_DB[exam]["topics"]
        topics = _sanitise_topic_list(raw_topics)
        estimates = []
        for t in topics:
            hours = round(t["difficulty"] * t["weight"] * BASE_HOURS_PER_DIFFICULTY, 1)
            estimates.append({"topic": t["name"], "hours": hours})
        return {"status": "ok", "exam": exam, "effort_estimates": estimates}
    except ValueError as e:
        return {"status": "error", "message": str(e)}


def calculate(topic_hours: list[dict], days_available: int) -> dict:
    """
    Total up the hours and distribute them across the available days.
    topic_hours: list of {"topic": str, "hours": float}
    days_available: positive int
    """
    try:
        days_available = _validate_days(days_available)
    except ValueError as e:
        return {"status": "error", "message": str(e)}

    # Validate / sanitise the incoming topic_hours list
    try:
        sanitised = []
        for item in topic_hours:
            topic = str(item.get("topic", "Unknown"))[:120]
            hours = float(item.get("hours", 0))
            if hours < 0 or hours > 100:
                hours = max(0.0, min(100.0, hours))
            sanitised.append({"topic": topic, "hours": round(hours, 1)})
    except Exception as e:
        return {"status": "error", "message": f"Bad topic_hours data: {e}"}

    total_hours = round(sum(i["hours"] for i in sanitised), 1)
    hours_per_day = round(total_hours / days_available, 1)

    warnings = []
    if hours_per_day > 12:
        warnings.append(
            f"Plan requires {hours_per_day}h/day which is unrealistic. "
            "Consider more days or dropping lower-priority topics."
        )

    # Build a simple day-by-day schedule (greedy bin-fill)
    schedule: list[dict] = []
    day_num = 1
    bucket: list[str] = []
    bucket_hours = 0.0
    target = hours_per_day

    for item in sanitised:
        remaining = item["hours"]
        while remaining > 0:
            space = round(target - bucket_hours, 1)
            take = round(min(remaining, space), 1)
            if take > 0:
                bucket.append(f"{item['topic']} ({take}h)")
                bucket_hours = round(bucket_hours + take, 1)
                remaining = round(remaining - take, 1)
            if math.isclose(bucket_hours, target, abs_tol=0.05) or remaining == 0 and bucket_hours >= target - 0.05:
                if bucket:
                    schedule.append({"day": day_num, "tasks": list(bucket), "hours": round(bucket_hours, 1)})
                    day_num += 1
                    bucket = []
                    bucket_hours = 0.0

    if bucket:  # flush remainder
        schedule.append({"day": day_num, "tasks": list(bucket), "hours": round(bucket_hours, 1)})

    return {
        "status": "ok",
        "total_hours": total_hours,
        "days_available": days_available,
        "hours_per_day": hours_per_day,
        "topic_breakdown": sanitised,
        "schedule": schedule,
        "warnings": warnings,
    }


# ══════════════════════════════════════════════════════════════════════════════
#  TOOL REGISTRY  (maps name → function and GenAI declaration)
# ══════════════════════════════════════════════════════════════════════════════

TOOL_FUNCTIONS = {
    "list_topics": list_topics,
    "estimate_effort": estimate_effort,
    "calculate": calculate,
}

TOOL_DECLARATIONS = types.Tool(function_declarations=[
    types.FunctionDeclaration(
        name="list_topics",
        description="Return the topics for a given exam/subject from the course database.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "exam_name": types.Schema(
                    type=types.Type.STRING,
                    description="The exam or subject name (e.g. 'algorithms', 'databases')."
                )
            },
            required=["exam_name"],
        ),
    ),
    types.FunctionDeclaration(
        name="estimate_effort",
        description="Estimate the number of study hours needed per topic for a given exam.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "exam_name": types.Schema(
                    type=types.Type.STRING,
                    description="The exam or subject name."
                )
            },
            required=["exam_name"],
        ),
    ),
    types.FunctionDeclaration(
        name="calculate",
        description=(
            "Total study hours and distribute them across available days, "
            "returning a day-by-day schedule."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "topic_hours": types.Schema(
                    type=types.Type.ARRAY,
                    description="List of {topic, hours} objects from estimate_effort.",
                    items=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "topic": types.Schema(type=types.Type.STRING),
                            "hours": types.Schema(type=types.Type.NUMBER),
                        },
                        required=["topic", "hours"],
                    ),
                ),
                "days_available": types.Schema(
                    type=types.Type.INTEGER,
                    description="Number of days the student has to study.",
                ),
            },
            required=["topic_hours", "days_available"],
        ),
    ),
])


# ══════════════════════════════════════════════════════════════════════════════
#  AGENT ORCHESTRATION LOOP
# ══════════════════════════════════════════════════════════════════════════════

def dispatch_tool(name: str, args: dict) -> Any:
    """Call the named tool with the given args and return its result dict."""
    fn = TOOL_FUNCTIONS.get(name)
    if fn is None:
        return {"status": "error", "message": f"Unknown tool: {name}"}
    return fn(**args)


def run_agent(goal: str) -> dict:
    """
    Run the study-planner agent for the given goal string.
    Returns a structured dict with the plan (or an error description).
    """
    client = genai.Client(api_key=API_KEY)

    system_prompt = (
        "You are a study-planner agent. "
        "Given a student's goal, call the available tools in whatever order you choose "
        "to build a complete study plan. "
        "Available exams: " + ", ".join(VALID_EXAMS) + ". "
        "Once you have all the information you need, respond with ONLY a JSON object "
        "(no markdown fences) with key 'final_plan' containing the complete structured plan. "
        "Do not include any other text outside the JSON."
    )

    messages: list[types.ContentDict] = [
        {"role": "user", "parts": [{"text": goal}]}
    ]

    steps = 0
    tool_call_log: list[dict] = []

    print(f"\n{'='*60}")
    print(f"GOAL: {goal}")
    print(f"{'='*60}")

    while steps < MAX_STEPS:
        steps += 1
        print(f"\n[Step {steps}/{MAX_STEPS}] Calling model…")

        response = client.models.generate_content(
            model=MODEL,
            contents=messages,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                tools=[TOOL_DECLARATIONS],
                temperature=0,
            ),
        )

        candidate = response.candidates[0]
        content = candidate.content

        # Collect all parts
        text_parts = []
        function_calls = []
        for part in content.parts:
            if part.text:
                text_parts.append(part.text)
            if part.function_call:
                function_calls.append(part.function_call)

        # Append assistant turn to history
        messages.append({"role": "model", "parts": content.parts})

        # ── If no tool calls, the model is done ────────────────────────────
        if not function_calls:
            raw_text = " ".join(text_parts).strip()
            print(f"\n[Agent final response]\n{raw_text}\n")
            try:
                # Strip accidental markdown fences
                cleaned = re.sub(r"^```[a-z]*\n?", "", raw_text)
                cleaned = re.sub(r"\n?```$", "", cleaned).strip()
                parsed = json.loads(cleaned)
                final_plan = parsed.get("final_plan", parsed)
            except json.JSONDecodeError:
                final_plan = {"raw_response": raw_text}

            return _build_output(goal, final_plan, tool_call_log, steps, warning=None)

        # ── Execute every tool call the model requested ────────────────────
        tool_result_parts = []
        for fc in function_calls:
            tool_name = fc.name
            tool_args = dict(fc.args) if fc.args else {}

            print(f"  → Tool call: {tool_name}({json.dumps(tool_args)})")
            result = dispatch_tool(tool_name, tool_args)
            print(f"  ← Result:    {json.dumps(result)[:200]}…" if len(json.dumps(result)) > 200 else f"  ← Result:    {json.dumps(result)}")

            tool_call_log.append({
                "step": steps,
                "tool": tool_name,
                "args": tool_args,
                "result_status": result.get("status", "unknown"),
            })

            tool_result_parts.append(
                types.Part(function_response=types.FunctionResponse(
                    name=tool_name,
                    response=result,
                ))
            )

        # Append tool results as a user turn
        messages.append({"role": "user", "parts": tool_result_parts})

    # ── Step limit reached ─────────────────────────────────────────────────
    print(f"\n[WARNING] Step limit ({MAX_STEPS}) reached without a final answer.")
    return _build_output(
        goal, None, tool_call_log, steps,
        warning=f"Agent hit the step limit ({MAX_STEPS} steps) without completing the plan."
    )


def _build_output(
    goal: str,
    plan: Any,
    tool_log: list[dict],
    steps_used: int,
    warning: str | None,
) -> dict:
    """Wrap the final plan (or error) in a consistent envelope."""
    return {
        "status": "ok" if plan and not warning else "incomplete",
        "goal": goal,
        "steps_used": steps_used,
        "tool_call_log": tool_log,
        "warning": warning,
        "study_plan": plan,
    }


# ══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    goal = (
        "Build me a study plan for the algorithms exam. "
        "I have 7 days available. "
        "Tell me the total hours, hours per day, and a day-by-day schedule."
    )

    result = run_agent(goal)

    print("\n" + "="*60)
    print("FINAL STRUCTURED OUTPUT")
    print("="*60)
    print(json.dumps(result, indent=2))
