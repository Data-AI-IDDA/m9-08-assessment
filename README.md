![logo_ironhack_blue 7](https://user-images.githubusercontent.com/23629340/40541063-a07a0a8a-601a-11e8-91b5-2f13e4e6b441.png)

# Assessment | Ship a Multi-Tool Agent

## Overview

This is your chance to put the second half of the unit together. You'll build a small but genuinely useful **agent** that uses **three tools** to accomplish a real, multi-step goal — deciding its own steps, the way an agent should — and returns a **structured result**. Then you'll show you understand the grown-up parts: one reliability safeguard and one safety mitigation.

No RAG is required here. This is about **agents and tool use**: an agent that reasons, calls tools, and acts.

## What You'll Build

An agent (use **Google ADK**, or a hand-rolled loop if you prefer — your choice) that:

- has **three tools** it can call,
- is given a **multi-step goal** it can't satisfy with a single tool call,
- **decides for itself** which tools to use and in what order,
- returns a **structured final result** (e.g. a small JSON object or a clearly formatted report), and
- is **bounded** (a step limit) and **guarded** (one safety mitigation you implement and explain).

### Pick a scenario (or invent your own)

Choose one that interests you — these are starting points, not requirements:

- **Trip concierge** — tools: `search_flights`, `search_hotels`, `calculate`. Goal: "Plan a 3-day trip to Porto under €600 and give me the total." Output: a structured itinerary with a cost breakdown.
- **Order assistant** — tools: `lookup_order`, `check_warranty`, `calculate`. Goal: "I want two more of my last order — total cost, and is it still under warranty?" Output: a structured summary.
- **Study planner** — tools: `list_topics`, `estimate_effort`, `calculate`. Goal: "Build me a study plan for the exam with total hours." Output: a structured plan.

Your tools can use small local data files (like the `orders.json` you've seen) or return mock data — the focus is the **agent's behaviour**, not a real backend.

## Requirements

Your submission must include:

1. **A working agent** with three tools that solves the multi-step goal by its own tool choices (not a script you hardwired).
2. **A structured output** — the final answer in a parseable, well-shaped form, not just free text.
3. **A step limit** so the agent cannot loop forever, with a sensible cap.
4. **One safety mitigation** that you implement and can justify — for example, treating tool results as untrusted data, validating a tool's arguments before acting, or requiring confirmation before a "destructive" tool runs.
5. **A README** in your repo covering:
   - which scenario and three tools you chose, and why,
   - one **reliability** note (how your step limit / failure handling protects the run),
   - one **safety** note (the mitigation you added and what attack it defends against),
   - a captured run showing the agent's tool calls and structured result.

## Submission

Work on a branch, commit your code and README, open a Pull Request, and paste its link into the submission box.

**Deadline:** Sunday 28 June 2026, 23:59 local time. Late submissions are scored at 70% maximum.

## Grading Rubric (100 pts)

| Area | What we look for | Points |
|---|---|---|
| **Agent works** | Three tools; the multi-step goal is solved by the agent's own tool choices | 30 |
| **Structured output** | Final result is well-shaped and parseable, not free text | 15 |
| **Reliability** | A working step limit; graceful handling when a tool fails or the goal can't be met | 20 |
| **Safety** | A real mitigation, correctly implemented and clearly justified | 20 |
| **README & run** | Clear tool choices, reliability + safety notes, and a captured run | 15 |

## Quality Bar

- The agent **decides its own steps** — reviewers should see tool calls it chose, not a fixed script
- The output is genuinely **structured** and could be consumed by another program
- Both the **step limit** and the **safety mitigation** actually run, and you can explain what each protects against
- No API key is committed to the repo

## My Submission

### Scenario and tools

**Order assistant**, hand-rolled with `google-genai` (no ADK). Three tools:

- `lookup_order(order_id)` — returns item, price, purchase date, and warranty length from `orders.json`.
- `check_warranty(order_id)` — computes today's date against the purchase date and warranty length, and returns whether the order is still covered plus the expiry date.
- `calculate(expression)` — evaluates simple arithmetic.

Splitting warranty logic into its own tool (rather than having the model reason about dates in free text) forces the date math to happen in real code, not in the model's head, and gives the agent a genuine third decision to make: whether it needs to check warranty at all for a given goal.

### Reliability

`run_agent` loops for at most `MAX_STEPS` (6) turns. If the model hasn't produced a final answer by then, the run stops and returns a structured `{"status": "error", "reason": "Step limit ..."}` instead of hanging forever. The same fallback shape is used when a tool reports an error (e.g. an unknown order) or when the model's final reply isn't valid JSON — every exit path, success or failure, still returns one parseable object.

### Safety

Both `lookup_order` and `check_warranty` validate `order_id` against a strict pattern (`^[A-Z]\d{4}$`) before touching the data file, and `calculate` parses expressions with Python's `ast` module and only evaluates a small allow-listed set of numeric operators (no `eval`). This defends against a model hallucinating or being steered (e.g. via injected text inside a tool result) into passing malformed identifiers or an arbitrary code-executing expression into a tool — the tool rejects it before it can do anything.

### Captured run

```
Goal: I want two more of order A1002 - what's the total cost, and is it still under warranty?
[step 1] lookup_order({'order_id': 'A1002'}) -> {'item': 'wireless mouse', 'price': 30, 'purchased': '2026-06-01', 'warranty_months': 6}
[step 2] calculate({'expression': '30 * 2'}) -> {'result': 60}
[step 3] check_warranty({'order_id': 'A1002'}) -> {'order_id': 'A1002', 'under_warranty': True, 'warranty_expires_on': '2026-12-01'}
[step 4] final response: {"status": "ok", "order_id": "A1002", "item": "wireless mouse", "unit_price": 30, "quantity": 2, "total_cost": 60, "under_warranty": true, "warranty_expires_on": "2026-12-01"}

Structured result:
{
  "status": "ok",
  "order_id": "A1002",
  "item": "wireless mouse",
  "unit_price": 30,
  "quantity": 2,
  "total_cost": 60,
  "under_warranty": true,
  "warranty_expires_on": "2026-12-01"
}

============================================================

Goal: What is the status of order A9999?
[step 1] lookup_order({'order_id': 'A9999'}) -> {'error': 'Order A9999 not found.'}
[step 2] final response: {"status": "error", "reason": "Order A9999 not found."}

Structured result:
{
  "status": "error",
  "reason": "Order A9999 not found."
}
```

### Running it

```bash
pip install -r requirements.txt
echo "GEMINI_API_KEY=your-key" > .env
python agent.py
```
