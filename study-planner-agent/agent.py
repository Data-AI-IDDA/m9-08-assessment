"""
Study Planner Agent — Real Google ADK implementation
Model: gemini-2.0-flash-lite
Tools: list_topics, estimate_effort, calculate_plan
"""

import asyncio
import json
import sys

from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from tools import list_topics, estimate_effort, calculate_plan

# ── Constants ──────────────────────────────────────────────────────────────────
MAX_STEPS  = 10
APP_NAME   = "study_planner"
USER_ID    = "student_1"
SESSION_ID = "session_1"
MODEL      = "gemini-3.1-flash-lite"

# ── System instruction ─────────────────────────────────────────────────────────
INSTRUCTION = """You are a Study Planner Agent for a Machine Learning exam.

To answer the user's request you MUST call all three tools in this order:
  1. list_topics       — get all topic IDs from the data file
  2. estimate_effort   — get study hours for all topic IDs
  3. calculate_plan    — build the final day-by-day schedule

After all three tool calls, return ONLY a valid JSON object with no markdown:
{
  "exam": "...",
  "feasible": true/false,
  "total_hours_needed": ...,
  "total_hours_available": ...,
  "days_needed": ...,
  "days_available": ...,
  "warning": null,
  "schedule": [...],
  "summary": {...}
}"""

# ── Build agent ────────────────────────────────────────────────────────────────
root_agent = Agent(
    name="study_planner_agent",
    model=MODEL,
    description="Builds a personalised ML study schedule given time constraints.",
    instruction=INSTRUCTION,
    tools=[list_topics, estimate_effort, calculate_plan],
)

# ── Async runner ───────────────────────────────────────────────────────────────
async def run_agent(user_goal: str) -> dict:
    session_service = InMemorySessionService()

    # Session must be awaited
    await session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
        session_id=SESSION_ID,
    )

    runner = Runner(
        agent=root_agent,
        app_name=APP_NAME,
        session_service=session_service,
    )

    user_message = types.Content(
        role="user",
        parts=[types.Part(text=user_goal)],
    )

    steps    = 0
    tool_log = []
    final_text = ""

    print("\n" + "═" * 60)
    print("  STUDY PLANNER AGENT — Starting run")
    print("═" * 60)
    print(f"  Goal  : {user_goal}")
    print(f"  Model : {MODEL}")
    print("─" * 60)

    # ── Event loop ─────────────────────────────────────────────────────────────
    async for event in runner.run_async(
        user_id=USER_ID,
        session_id=SESSION_ID,
        new_message=user_message,
    ):
        steps += 1

        # Reliability: hard step cap
        if steps > MAX_STEPS:
            print(f"\n⚠️  Step limit ({MAX_STEPS}) reached — stopping early.")
            break

        # Tool calls requested by the model
        function_calls = event.get_function_calls()
        if function_calls:
            for call in function_calls:
                print(f"\n  [Step {steps}] 🔧 Tool call : {call.name}")
                print(f"               Args : {json.dumps(call.args, indent=16)}")
                tool_log.append({"step": steps, "tool": call.name, "args": call.args})

        # Tool results returned by ADK
        function_responses = event.get_function_responses()
        if function_responses:
            for resp in function_responses:
                preview = str(resp.response)[:120]
                print(f"               ✅ Result : {preview}{'…' if len(str(resp.response)) > 120 else ''}")

        # Final response
        if event.is_final_response():
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if hasattr(part, "text") and part.text:
                        final_text = part.text.strip()

    print(f"\n  Total steps : {steps} / {MAX_STEPS}")
    print("─" * 60)

    return {
        "tool_log": tool_log,
        "steps_used": steps,
        "structured_result": _parse_result(final_text),
    }


def _parse_result(raw: str) -> dict:
    if not raw:
        return {"error": "Agent returned no response."}
    cleaned = (
        raw.strip()
        .removeprefix("```json")
        .removeprefix("```")
        .removesuffix("```")
        .strip()
    )
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return {"error": "Response was not valid JSON.", "raw": raw}


# ── Entry point ────────────────────────────────────────────────────────────────
def main():
    goal = (
        " ".join(sys.argv[1:])
        if len(sys.argv) > 1
        else (
            "I have 7 days before my ML exam and can study 3 hours per day. "
            "Build me a complete study plan with total hours."
        )
    )

    output = asyncio.run(run_agent(goal))

    print("\n" + "═" * 60)
    print("  STRUCTURED OUTPUT (JSON)")
    print("═" * 60)
    print(json.dumps(output["structured_result"], indent=2))
    print("═" * 60 + "\n")

    with open("last_run.json", "w") as f:
        json.dump(output, f, indent=2)
    print("  Full run saved → last_run.json\n")


if __name__ == "__main__":
    main()
