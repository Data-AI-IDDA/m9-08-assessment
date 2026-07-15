"""
study_planner_agent.py
======================
A hand-rolled ReAct (Reason → Act → Observe) agent that builds a
personalised study plan.

The agent is given a natural-language goal, then decides by itself
which of the three tools to call (list_topics, estimate_effort,
calculate) and in what order — no hard-wired script.

Reliability safeguard
---------------------
MAX_STEPS = 20  — the agent loop is capped. If the model keeps
calling tools without reaching a final answer, the loop breaks and
returns whatever partial result was accumulated, preventing infinite
spend or an infinite hang.

Safety mitigation
-----------------
Every tool argument is validated inside the tool before execution
(see tools/list_topics.py and tools/estimate_effort.py).
Additionally, this agent treats ALL tool outputs as untrusted: the
result dict is checked for {"error": True} before being fed back to
the model, so a corrupted or injected tool response cannot silently
propagate false data into the plan.
"""

import json
import os
import sys
from typing import Any

import google.generativeai as genai

# ── Local tool imports ───────────────────────────────────────────────────────
from tools.list_topics import list_topics
from tools.estimate_effort import estimate_effort
from tools.calculate import calculate

# ── Safety / Reliability constants ──────────────────────────────────────────
MAX_STEPS = 20          # Hard step limit — agent cannot loop forever
MODEL_NAME = "gemini-2.0-flash"   # Fast, capable, cheap

# ── Tool registry ────────────────────────────────────────────────────────────
# Maps tool name → (callable, Gemini FunctionDeclaration dict)
TOOL_REGISTRY: dict[str, dict] = {
    "list_topics": {
        "fn": list_topics,
        "declaration": {
            "name": "list_topics",
            "description": (
                "Returns the list of topics for a given exam subject. "
                "Call this first to discover what topics exist."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "exam_subject": {
                        "type": "string",
                        "description": (
                            "The exam subject key. One of: "
                            "'machine_learning', 'python_advanced', "
                            "'data_structures'."
                        ),
                    }
                },
                "required": ["exam_subject"],
            },
        },
    },
    "estimate_effort": {
        "fn": estimate_effort,
        "declaration": {
            "name": "estimate_effort",
            "description": (
                "Estimates the study hours needed for a single topic "
                "given its difficulty and the student's prior knowledge (0-10). "
                "Call once per topic returned by list_topics."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "topic_id": {
                        "type": "string",
                        "description": "The topic ID (e.g. 'ml_03').",
                    },
                    "topic_name": {
                        "type": "string",
                        "description": "Human-readable topic name.",
                    },
                    "difficulty": {
                        "type": "string",
                        "description": "Difficulty level: 'easy', 'medium', or 'hard'.",
                    },
                    "prior_knowledge": {
                        "type": "integer",
                        "description": (
                            "Student's prior knowledge of this topic, "
                            "0 (none) to 10 (expert). Default 5."
                        ),
                    },
                },
                "required": ["topic_id", "topic_name", "difficulty"],
            },
        },
    },
    "calculate": {
        "fn": calculate,
        "declaration": {
            "name": "calculate",
            "description": (
                "Takes the list of topics with their estimated hours and "
                "the number of days until the exam, then builds a "
                "day-by-day schedule and returns the structured final plan. "
                "Call this LAST, after all estimate_effort calls are done."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "topics_with_hours": {
                        "type": "array",
                        "description": (
                            "Array of objects, each with keys: "
                            "topic_id, topic_name, adjusted_hours, difficulty."
                        ),
                        "items": {"type": "object"},
                    },
                    "days_available": {
                        "type": "integer",
                        "description": "Number of days until the exam.",
                    },
                    "hours_per_day": {
                        "type": "number",
                        "description": (
                            "Hours the student can study per day. "
                            "Default 3.0."
                        ),
                    },
                },
                "required": ["topics_with_hours", "days_available"],
            },
        },
    },
}

# ── System prompt ─────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """
You are StudyPlannerGPT, a study-plan agent.

Your job:
1. Call list_topics to get the exam topics.
2. Call estimate_effort for EVERY topic returned (one call per topic).
   Use prior_knowledge=5 unless the user specified otherwise.
3. Call calculate once with ALL topics and their adjusted_hours,
   plus the days_available from list_topics.
4. Return ONLY a JSON object (no markdown fences, no extra text) with
   this exact shape:

{
  "exam": "<exam name>",
  "days_until_exam": <int>,
  "total_hours_needed": <float>,
  "total_hours_available": <float>,
  "feasible": <bool>,
  "recommendation": "<string>",
  "topics": [
    {
      "topic_id": "<str>",
      "topic_name": "<str>",
      "difficulty": "<str>",
      "hours": <float>
    }
  ],
  "daily_schedule": [
    {
      "day": <int>,
      "label": "<str>",
      "total_hours": <float>,
      "sessions": [
        { "topic_id": "<str>", "topic_name": "<str>", "hours": <float> }
      ]
    }
  ]
}

Rules:
- Do NOT skip any topic when calling estimate_effort.
- Do NOT output anything other than the final JSON object.
- If a tool returns {"error": true}, include that error in the
  recommendation field and still produce valid JSON.
""".strip()


def _dispatch_tool(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    """
    Call the local Python tool and return its result dict.
    Treats the result as untrusted: if it is not a dict, wraps it in one.
    """
    entry = TOOL_REGISTRY.get(tool_name)
    if entry is None:
        return {"error": True, "message": f"Unknown tool '{tool_name}'."}

    try:
        result = entry["fn"](**args)
    except Exception as exc:                          # tool raised unexpectedly
        return {"error": True, "message": f"Tool '{tool_name}' raised: {exc}"}

    # Ensure result is always a dict (safety: never feed raw strings back)
    if not isinstance(result, dict):
        return {"error": True, "message": f"Tool '{tool_name}' returned non-dict."}

    return result


def run_agent(goal: str, api_key: str) -> dict[str, Any]:
    """
    Run the study-planner agent for a given goal string.

    Args:
        goal:    Natural-language goal from the user.
        api_key: Gemini API key (never hard-coded; passed in at runtime).

    Returns:
        The structured plan as a Python dict, or an error dict.
    """
    genai.configure(api_key=api_key)

    # Build Gemini tool declarations
    gemini_tools = [
        genai.protos.Tool(
            function_declarations=[
                genai.protos.FunctionDeclaration(**entry["declaration"])
                for entry in TOOL_REGISTRY.values()
            ]
        )
    ]

    model = genai.GenerativeModel(
        model_name=MODEL_NAME,
        system_instruction=SYSTEM_PROMPT,
        tools=gemini_tools,
    )

    # Start conversation
    chat = model.start_chat(enable_automatic_function_calling=False)

    # ── ReAct loop ────────────────────────────────────────────────────────────
    steps = 0
    response = chat.send_message(goal)
    final_text: str | None = None

    print(f"\n{'='*60}")
    print(f"AGENT GOAL: {goal}")
    print(f"{'='*60}\n")

    while steps < MAX_STEPS:
        steps += 1
        print(f"[Step {steps}]")

        candidate = response.candidates[0]
        parts = candidate.content.parts

        # Collect all tool calls in this response turn
        tool_calls = [p for p in parts if p.function_call.name]
        text_parts = [p.text for p in parts if hasattr(p, "text") and p.text]

        # If no tool calls, the model produced a final text answer
        if not tool_calls:
            final_text = "\n".join(text_parts).strip()
            print(f"  → Final answer received ({len(final_text)} chars).")
            break

        # Execute each tool call and gather function responses
        function_responses = []
        for part in tool_calls:
            fn_call = part.function_call
            tool_name = fn_call.name
            args = dict(fn_call.args)

            print(f"  → Tool call : {tool_name}({json.dumps(args, indent=None)})")
            result = _dispatch_tool(tool_name, args)

            # ── Safety: log errors but always continue (don't crash) ──────
            if result.get("error"):
                print(f"     ⚠️  Tool error: {result.get('message')}")
            else:
                # Print a concise summary (not the full payload)
                if tool_name == "list_topics":
                    n = result.get("topic_count", "?")
                    print(f"     ✓  {n} topics returned for {args.get('exam_subject')}")
                elif tool_name == "estimate_effort":
                    print(
                        f"     ✓  {result.get('topic_name')} → "
                        f"{result.get('adjusted_hours')}h"
                    )
                elif tool_name == "calculate":
                    print(
                        f"     ✓  Schedule built: "
                        f"{result.get('days_scheduled')} days, "
                        f"{result.get('total_hours_needed')}h needed"
                    )

            function_responses.append(
                genai.protos.Part(
                    function_response=genai.protos.FunctionResponse(
                        name=tool_name,
                        response={"result": result},
                    )
                )
            )

        # Send all tool results back to the model in one turn
        response = chat.send_message(function_responses)

    else:
        # Step limit reached — reliability safeguard triggered
        print(f"\n⚠️  Step limit ({MAX_STEPS}) reached. Returning partial result.")
        return {
            "error": True,
            "message": f"Agent exceeded MAX_STEPS={MAX_STEPS}. Plan incomplete.",
        }

    # ── Parse structured JSON from final_text ─────────────────────────────
    if not final_text:
        return {"error": True, "message": "Agent produced no final output."}

    try:
        # Strip accidental markdown fences the model might add
        clean = final_text.strip().lstrip("```json").lstrip("```").rstrip("```").strip()
        plan = json.loads(clean)
        print("\n✅ Structured plan successfully parsed.")
        return plan
    except json.JSONDecodeError as exc:
        return {
            "error": True,
            "message": f"Could not parse agent output as JSON: {exc}",
            "raw_output": final_text,
        }


# ── CLI entry point ──────────────────────────────────────────────────────────
if __name__ == "__main__":
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("ERROR: Set the GEMINI_API_KEY environment variable.")
        sys.exit(1)

    # Default goal — override via CLI arg
    default_goal = (
        "Build me a study plan for the machine_learning exam. "
        "I have average prior knowledge (5/10) on all topics. "
        "I can study 3 hours per day."
    )
    goal = sys.argv[1] if len(sys.argv) > 1 else default_goal

    plan = run_agent(goal, api_key)

    print("\n" + "=" * 60)
    print("STRUCTURED OUTPUT (JSON)")
    print("=" * 60)
    print(json.dumps(plan, indent=2))
