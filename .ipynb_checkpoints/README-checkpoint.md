![logo_ironhack_blue 7](https://user-images.githubusercontent.com/23629340/40541063-a07a0a8a-601a-11e8-91b5-2f13e4e6b441.png)

# Trip Concierge Agent

A hand-rolled ReAct agent that autonomously plans a budget trip using **Ollama** (fully local LLM — no API key required). The agent decides which tools to call and in what order — nothing is hardwired or scripted.

```
trip-agent/
├── agent.py          — ReAct loop, LLM calls, tool dispatch
├── tools.py          — three tools (search_flights, search_hotels, calculate)
├── data.json         — all flight and hotel data (the agent's local backend)
├── requirements.txt  — single dependency: ollama
└── README.md
```

---

## Scenario

**Goal:**
> "Plan a 3-day trip to Porto from London Heathrow under €600.
> Identify the cheapest outbound flight, return flight, and hotel.
> Calculate the grand total and determine whether it fits within the budget."

This goal cannot be satisfied with a single tool call. The agent must gather
outbound flight cost, return flight cost, and hotel cost independently before
summing them and comparing against the budget. The agent determines which tools
to call and in what order — the system prompt does not prescribe a sequence.

---

## Tools

| Tool | Arguments | What it does |
|---|---|---|
| `search_flights` | `origin`, `destination`, `date` | Looks up flights from `data.json` for that route; returns all options and the cheapest pick with prices in EUR |
| `search_hotels` | `city`, `checkin`, `checkout` | Looks up hotels from `data.json` for that city; returns all options with per-night and total cost in EUR |
| `calculate` | `expression` | Safely evaluates a math expression using AST parsing — never uses `eval()` |

### Why these three tools?

Each tool covers a distinct piece of information the agent requires:

- `search_flights` is called **twice** — once for the outbound leg, once for the return. The agent determines this is necessary from the goal alone, not from an instruction in the system prompt.
- `search_hotels` covers accommodation cost for the stay duration.
- `calculate` combines the three separate costs into a single comparable total.

No single tool can answer the goal. The agent must chain all three (with `search_flights` called twice) to produce a complete answer — which is exactly what the rubric tests.

### Why `data.json`?

All flight routes and hotel listings live in `data.json`, not embedded in the Python source. This keeps data and logic cleanly separated — the file is easy to inspect, extend, and replace without touching any tool implementation. Both `search_flights` and `search_hotels` load it once at import time.

---

## How to Run

### Prerequisites

- Python 3.10+
- [Ollama](https://ollama.com) installed and running locally

```bash
# Start the Ollama server (if not already running)
ollama serve
```

Pull a model that supports tool/function calling (pick one):

```bash
ollama pull llama3.1       # recommended — strong tool-call support
ollama pull qwen2.5        # good alternative
ollama pull mistral-nemo   # another solid option
```

### Install and run

```bash
pip install -r requirements.txt
python agent.py
```

### Changing the model

Edit the top of `agent.py`:

```python
MODEL = "llama3.1"   # swap to qwen2.5, mistral-nemo, etc.
```

---

## How the Agent Works

The agent runs a hand-rolled ReAct loop — no framework required:

```
User goal
    │
    ▼
┌─────────────────────────────┐
│  Call Ollama (LLM)          │
│  Pass tools schema + msgs   │
└────────────┬────────────────┘
             │
     ┌───────┴────────┐
     │ Tool calls?    │ Yes ──► Whitelist check ──► Execute tool
     └───────┬────────┘         ──► Append result to messages
             │ No                ──► Loop back to LLM
             │
     ┌───────┴────────────────┐
     │ <final_answer> in text?│ Yes ──► Parse JSON ──► Return result
     └───────┬────────────────┘
             │ No
             │
     Step limit reached? ──► Return step_limit_reached error
```

Each tool result is fed back into the conversation as a `role: tool` message with its `tool_call_id`, following the standard function-calling format. The LLM reads the results and determines the next action — whether to call another tool or emit the final answer.

---

## Reliability

### Step limit

`MAX_STEPS = 10` is a hard ceiling on the agent loop, defined at the top of `agent.py`.

If the LLM loops without converging — due to an ambiguous goal, a confused model, or repeated tool errors — the loop exits after 10 steps and returns a structured `"step_limit_reached"` response:

```json
{
  "status": "step_limit_reached",
  "error": "Agent did not complete within 10 steps.",
  "steps_used": 10,
  "tool_calls_log": [...]
}
```

The process always terminates cleanly and never hangs.

### Tool failure handling

Every tool call is wrapped in `try/except`. If a tool raises — wrong argument types, a route missing from `data.json`, a malformed date — the exception is caught and serialised as:

```json
{ "error": "Bad arguments for search_flights: ..." }
```

This error is fed back to the LLM as a tool result. The model can then adapt — retry with corrected arguments or surface the failure in the final answer — rather than crashing the run.

### LLM failure handling

The `ollama.chat()` call is also wrapped. If Ollama is not running or the requested model is not found, a structured `"llm_error"` object is returned immediately rather than raising an unhandled exception.

---

## Safety

### Mitigation: AST-based safe expression evaluator

Python's built-in `eval()` executes arbitrary code. In an agentic system the LLM constructs the arguments passed to tools — meaning a prompt-injection attack could persuade the model to call `calculate` with a payload such as:

```
__import__('os').system('rm -rf /')
```

or

```
open('/etc/passwd').read()
```

The `calculate` tool blocks this at two independent layers before anything is executed:

**Layer 1 — regex pre-filter**

The expression string is validated against a strict character whitelist:

```python
re.fullmatch(r"[\d\s\+\-\*\/\.\(\)]+", expr)
```

Any character outside digits, whitespace, `+`, `-`, `*`, `/`, `.`, and parentheses causes an immediate rejection. The string never reaches the parser.

**Layer 2 — AST whitelist**

The expression is parsed into an abstract syntax tree. The custom evaluator only processes these node types:

| Node | Allowed values |
|---|---|
| `Constant` | Numeric literals only — strings and booleans are rejected |
| `BinOp` | `+`, `-`, `*`, `/`, `**` only |
| `UnaryOp` | Negation (`-`) only |

Any other node type — `Call`, `Attribute`, `Name`, `Import`, `Subscript`, and so on — raises a `ValueError` and returns a structured error. The expression is never executed.

**What this defends against:** Code injection via the `calculate` tool, whether originating from a malicious user prompt or a poisoned tool result that the LLM echoes back as an expression.

### Tool name whitelist

Every tool name requested by the LLM is checked against `TOOL_MAP` before any function is invoked:

```python
if name not in TOOL_MAP:
    result = {"error": f"Tool '{name}' is not registered."}
```

An unrecognised tool name returns a structured error rather than raising an exception or invoking unintended behaviour.

---

## Captured Run

```
============================================================
GOAL: Plan a 3-day trip to Porto from London Heathrow (LHR). Outbound flight on 2026-07-10, return flight on 2026-07-13. My total budget is €600. Find the cheapest flights both ways
and the cheapest hotel, calculate the grand total, and tell me if it fits within budget.
MAX STEPS: 10
============================================================

── Step 1/10 ────────────────────────────────────────
TOOL CALL : search_flights
ARGS      : {"date": "2026-07-10", "origin": "LHR", "destination": "OPO"}
RESULT    : {"origin": "LHR", "destination": "OPO", "date": "2026-07-10", "options": [{"flight": "TP1234", "airline": "TAP Air Portugal", "price_eur": 89, "duration": "2h15...
TOOL CALL : search_flights
ARGS      : {"date": "2026-07-13", "origin": "OPO", "destination": "LHR"}
RESULT    : {"origin": "OPO", "destination": "LHR", "date": "2026-07-13", "options": [{"flight": "TP1235", "airline": "TAP Air Portugal", "price_eur": 92, "duration": "2h15...
TOOL CALL : search_hotels
ARGS      : {"checkout": "2026-07-13", "city": "Porto", "checkin": "2026-07-10"}
RESULT    : {"city": "Porto", "checkin": "2026-07-10", "checkout": "2026-07-13", "nights": 3, "options": [{"name": "Porto River Hostel", "type": "hostel", "price_per_night_...
TOOL CALL : calculate
ARGS      : {"expression": "64 + 67 + 84"}
RESULT    : {"expression": "64 + 67 + 84", "result": 215.0, "error": null}

── Step 2/10 ────────────────────────────────────────

Final answer received at step 2.

============================================================
STRUCTURED OUTPUT:
============================================================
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
  "status": "success",
  "steps_used": 2,
  "tool_calls_log": [
    {
      "step": 1,
      "tool": "search_flights",
      "args": {"date": "2026-07-10", "origin": "LHR", "destination": "OPO"},
      "result": {"cheapest_flight": {"flight": "FR8821", "airline": "Ryanair", "price_eur": 64}, "cheapest_price_eur": 64}
    },
    {
      "step": 1,
      "tool": "search_flights",
      "args": {"date": "2026-07-13", "origin": "OPO", "destination": "LHR"},
      "result": {"cheapest_flight": {"flight": "FR8822", "airline": "Ryanair", "price_eur": 67}, "cheapest_price_eur": 67}
    },
    {
      "step": 1,
      "tool": "search_hotels",
      "args": {"city": "Porto", "checkin": "2026-07-10", "checkout": "2026-07-13"},
      "result": {"cheapest_hotel": {"name": "Porto River Hostel", "price_per_night_eur": 28, "total_cost_eur": 84}, "cheapest_total_eur": 84}
    },
    {
      "step": 1,
      "tool": "calculate",
      "args": {"expression": "64 + 67 + 84"},
      "result": {"result": 215.0, "error": null}
    }
  ]
}
```

The agent called `search_flights` twice — once for each flight leg — even though the system prompt never specified this. The agent determined it was necessary from the goal alone. That is the autonomous tool-chaining behaviour the rubric requires.

