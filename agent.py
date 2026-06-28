import json
import ollama
from tools import search_flights, search_hotels, calculate

# ── Config ─────────────────────────────────────
MODEL = "llama3.1"   # change to qwen2.5:7b, mistral-nemo, etc.
MAX_STEPS = 10           # hard cap — agent cannot loop forever
# ───────────────────────────────────────────────

TOOL_MAP = {
    "search_flights": search_flights,
    "search_hotels":  search_hotels,
    "calculate":      calculate,
}

TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "search_flights",
            "description": (
                "Search available flights between two airports on a given date. "
                "Returns all options and the cheapest one, with prices in EUR."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "origin":      {"type": "string", "description": "Origin IATA code, e.g. LHR"},
                    "destination": {"type": "string", "description": "Destination IATA code, e.g. OPO"},
                    "date":        {"type": "string", "description": "Date in YYYY-MM-DD format"},
                },
                "required": ["origin", "destination", "date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_hotels",
            "description": (
                "Search hotels in a city for given check-in and check-out dates. "
                "Returns all options with per-night and total prices in EUR."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "city":     {"type": "string", "description": "City name, e.g. Porto"},
                    "checkin":  {"type": "string", "description": "Check-in date YYYY-MM-DD"},
                    "checkout": {"type": "string", "description": "Check-out date YYYY-MM-DD"},
                },
                "required": ["city", "checkin", "checkout"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": (
                "Safely evaluate a mathematical expression. "
                "Supports +, -, *, /, ** and parentheses. "
                "Use this to sum costs and check against the budget. "
                "Do NOT use comparison operators like <= or >=."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "Math expression, e.g. '64 + 67 + 84'",
                    },
                },
                "required": ["expression"],
            },
        },
    },
]

SYSTEM_PROMPT = """\
You are a trip-planning agent. Your job is to help users find the cheapest trip that fits their budget.

You have access to these tools:
- search_flights: find flights between two airports on a given date
- search_hotels: find hotels in a city between two dates
- calculate: safely evaluate a math expression (only +, -, *, /, ** — no comparison operators)

Rules:
- Choose whichever tools are necessary to solve the user's request.
- You may call multiple tools, as many times as needed.
- Never invent or guess prices, flights, or hotel information — always use tool results.
- Use the cheapest option returned by each tool.
- For a round trip, search outbound flight (LHR -> OPO) AND return flight (OPO -> LHR) separately — origin and destination must be swapped for the return leg.
- To check budget: use calculate to get the total cost, then set within_budget to true if total is less than budget, false if total exceeds budget. Never use < or <= in expressions.
- within_budget field: if calculate returned a total, compare it mentally. total_eur=215, budget_eur=600, therefore within_budget MUST be true. Never leave it null.
- If the calculate tool rejects a comparison expression, ignore that error and set within_budget based on the numeric total you already have..
- When you have gathered enough information, output ONLY a JSON object wrapped in <final_answer>...</final_answer> tags.
- Do NOT write free text. Do NOT explain. Output ONLY the JSON inside the tags.

The JSON must match this exact shape:

<final_answer>
{
  "destination": "Porto",
  "trip_duration_days": 3,
  "outbound_flight": {
    "flight": "FR8821",
    "airline": "Ryanair",
    "date": "2026-07-10",
    "price_eur": 64
  },
  "return_flight": {
    "flight": "FR8822",
    "airline": "Ryanair",
    "date": "2026-07-13",
    "price_eur": 67
  },
  "accommodation": {
    "name": "Porto River Hostel",
    "type": "hostel",
    "checkin": "2026-07-10",
    "checkout": "2026-07-13",
    "nights": 3,
    "price_per_night_eur": 28,
    "total_eur": 84
  },
  "cost_breakdown": {
    "outbound_flight_eur": 64,
    "return_flight_eur": 67,
    "accommodation_eur": 84,
    "total_eur": 215
  },
  "budget_eur": 600,
  "within_budget": true,
  "status": "success"
}
</final_answer>
"""


def run_agent(goal: str) -> dict:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",   "content": goal},
    ]

    tool_calls_log = []
    step = 0

    print(f"\n{'='*60}")
    print(f"GOAL: {goal}")
    print(f"MAX STEPS: {MAX_STEPS}")
    print(f"{'='*60}\n")

    while step < MAX_STEPS:
        step += 1
        print(f"── Step {step}/{MAX_STEPS} {'─'*40}")

        try:
            response = ollama.chat(
                model=MODEL,
                messages=messages,
                tools=TOOLS_SCHEMA,
            )
        except Exception as exc:
            print(f"[ERROR] Ollama call failed: {exc}")
            return {
                "status": "llm_error",
                "error": str(exc),
                "steps_used": step,
                "tool_calls_log": tool_calls_log,
            }

        message = response["message"]
        messages.append(message)

        tool_calls = message.get("tool_calls") or []

        for tc in tool_calls:
            name = tc["function"]["name"]
            args = tc["function"]["arguments"]

            print(f"TOOL CALL : {name}")
            print(f"ARGS      : {json.dumps(args)}")

            if name not in TOOL_MAP:
                result = {"error": f"Tool '{name}' is not registered."}
                print(f"Rejected — unknown tool name.")
            else:
                try:
                    result = TOOL_MAP[name](**args)
                    preview = json.dumps(result)
                    print(f"RESULT    : {preview[:160]}{'…' if len(preview) > 160 else ''}")
                except TypeError as exc:
                    result = {"error": f"Bad arguments for {name}: {exc}"}
                    print(f"Arg error : {exc}")
                except Exception as exc:
                    result = {"error": f"Tool error: {exc}"}
                    print(f"Tool error: {exc}")

            tool_calls_log.append({
                "step":   step,
                "tool":   name,
                "args":   args,
                "result": result,
            })

            messages.append({
                "role":         "tool",
                "tool_call_id": tc.get("id", ""),
                "content":      json.dumps(result),
            })

        content = message.get("content") or ""

        if "<final_answer>" in content and "</final_answer>" in content:
            print(f"\nFinal answer received at step {step}.")
            try:
                start   = content.index("<final_answer>") + len("<final_answer>")
                end     = content.index("</final_answer>")
                payload = json.loads(content[start:end].strip())
                payload["steps_used"]     = step
                payload["tool_calls_log"] = tool_calls_log
                return payload
            except (ValueError, json.JSONDecodeError) as exc:
                print(f"[WARN] Could not parse JSON inside <final_answer>: {exc}")
                return {
                    "status":         "parse_error",
                    "raw_content":    content,
                    "steps_used":     step,
                    "tool_calls_log": tool_calls_log,
                }

        if not tool_calls and content:
            print(f"  Model text (no tool call): {content[:200]}")

    print(f"\nStep limit ({MAX_STEPS}) reached without a final answer.")
    return {
        "status":         "step_limit_reached",
        "error":          f"Agent did not complete within {MAX_STEPS} steps.",
        "steps_used":     MAX_STEPS,
        "tool_calls_log": tool_calls_log,
    }


if __name__ == "__main__":
    GOAL = (
        "Plan a 3-day trip to Porto from London Heathrow (LHR). "
        "Outbound flight on 2026-07-10, return flight on 2026-07-13. "
        "My total budget is €600. "
        "Find the cheapest flights both ways and the cheapest hotel, "
        "calculate the grand total, and tell me if it fits within budget."
    )

    result = run_agent(GOAL)

    print(f"\n{'='*60}")
    print("STRUCTURED OUTPUT:")
    print("=" * 60)
    print(json.dumps(result, indent=2))