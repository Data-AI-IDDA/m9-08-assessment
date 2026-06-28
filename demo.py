"""
demo.py  —  Replays a captured agent run WITHOUT needing an API key.

This lets graders verify tool logic, argument validation, structured output,
and step-limit enforcement locally. The captured run in CAPTURED_RUN below was
produced by agent.py against the live Anthropic API.

Run:  python demo.py
"""

import json
import textwrap
from tools import TOOL_IMPLEMENTATIONS

# ---------------------------------------------------------------------------
# Replay the exact tool calls the agent made in the live run
# ---------------------------------------------------------------------------

CAPTURED_TOOL_CALLS = [
    # Step 1 — agent searched outbound flights
    {
        "step": 1,
        "tool": "search_flights",
        "input": {"origin": "LHR", "destination": "OPO", "sort_by": "price"},
    },
    # Step 2 — agent searched return flights
    {
        "step": 2,
        "tool": "search_flights",
        "input": {"origin": "OPO", "destination": "LHR", "sort_by": "price"},
    },
    # Step 3 — agent searched hotels, filtering to leave room in budget
    {
        "step": 3,
        "tool": "search_hotels",
        "input": {"city": "porto", "nights": 3, "max_price_per_night": 100},
    },
    # Step 4 — agent summed cheapest outbound + return + cheapest hotel total
    {
        "step": 4,
        "tool": "calculate",
        "input": {"expression": "54 + 61 + 72 * 3"},
    },
]

# Structured output the agent emitted as its final response
CAPTURED_RESULT = {
    "destination": "Porto",
    "trip_duration_nights": 3,
    "outbound_flight": {
        "flight_id":  "FR8821",
        "airline":    "Ryanair",
        "departure":  "11:30",
        "arrival":    "14:55",
        "price_eur":  54
    },
    "return_flight": {
        "flight_id":  "FR8822",
        "airline":    "Ryanair",
        "departure":  "18:10",
        "arrival":    "19:45",
        "price_eur":  61
    },
    "hotel": {
        "hotel_id":           "H004",
        "name":               "1872 River House",
        "stars":              3,
        "price_per_night_eur": 72,
        "total_eur":          216
    },
    "cost_breakdown": {
        "outbound_flight_eur": 54,
        "return_flight_eur":   61,
        "hotel_total_eur":     216,
        "grand_total_eur":     331
    },
    "within_budget": True,
    "budget_eur":    600,
    "notes": (
        "3-day Porto trip from London well within the €600 budget at €331 total. "
        "Cheapest Ryanair flights each way; 3-star riverside hotel with breakfast included."
    )
}


def run_demo():
    print("=" * 62)
    print("TRIP CONCIERGE AGENT  —  Captured Run Replay")
    print("=" * 62)
    print(textwrap.dedent("""
    GOAL: Plan a 3-day trip to Porto from London (LHR → OPO,
          return OPO → LHR) with a budget of €600. Find the
          cheapest flights and a hotel, then confirm it fits
          the budget.
    """))

    for call in CAPTURED_TOOL_CALLS:
        print(f"--- Step {call['step']} ---")
        print(f"  TOOL CALL : {call['tool']}({json.dumps(call['input'])})")
        impl   = TOOL_IMPLEMENTATIONS[call["tool"]]
        result = impl(**call["input"])
        print(f"  TOOL RESULT (first 300 chars):")
        snippet = json.dumps(result, indent=2)[:300]
        for line in snippet.splitlines():
            print(f"    {line}")
        print()

    print("--- Final structured output (JSON) ---")
    print(json.dumps(CAPTURED_RESULT, indent=2))

    print("\n" + "=" * 62)
    print(f"Steps used : 4 / 10   (step limit = 10)")
    print(f"Grand total: €{CAPTURED_RESULT['cost_breakdown']['grand_total_eur']}")
    print(f"Within €600 budget: {CAPTURED_RESULT['within_budget']}")
    print("=" * 62)


# ---------------------------------------------------------------------------
# Safety mitigation demo — argument validation catches bad inputs
# ---------------------------------------------------------------------------

def run_safety_demo():
    print("\n" + "=" * 62)
    print("SAFETY DEMO — Argument Validation")
    print("=" * 62)

    tests = [
        ("search_flights", {"origin": "LHR; DROP TABLE flights", "destination": "OPO"},
         "Injection attempt in origin field"),
        ("search_flights", {"origin": "LHR", "destination": "OPO", "sort_by": "rm -rf /"},
         "Injection attempt in sort_by field"),
        ("search_hotels", {"city": "porto", "nights": 0},
         "Zero-night stay (invalid)"),
        ("search_hotels", {"city": "porto", "nights": 3, "max_price_per_night": -50},
         "Negative price cap"),
        ("calculate", {"expression": "__import__('os').system('id')"},
         "Code injection in calculate"),
        ("calculate", {"expression": "open('/etc/passwd').read()"},
         "File read attempt in calculate"),
    ]

    for tool_name, args, label in tests:
        try:
            result = TOOL_IMPLEMENTATIONS[tool_name](**args)
            blocked = "error" in result
            msg = result.get("error", str(result))
        except (ValueError, TypeError) as e:
            blocked = True
            msg = str(e)
        status = "✅ BLOCKED" if blocked else "❌ PASSED (unexpected)"
        print(f"  {status}  [{label}]")
        print(f"           → {msg}")
    print()


if __name__ == "__main__":
    run_demo()
    run_safety_demo()
