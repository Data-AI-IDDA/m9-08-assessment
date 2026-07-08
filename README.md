# Assessment | Ship a Multi-Tool Agent

## Scenario & Tools

**Scenario:** Order Assistant

**Three tools:**

| Tool | Purpose |
|------|---------|
| `lookup_order(order_id)` | Retrieves item, price, purchase date, warranty months from `orders.json` |
| `check_warranty(purchased, warranty_months)` | Computes warranty expiry date and returns whether it is still active |
| `calculate(expression)` | Evaluates arithmetic expressions — agent uses this for all math |

**Why this scenario:** The order assistant requires all three tools in sequence
for a single goal — lookup → calculate → check_warranty — with no fixed script.
The agent must decide the order and arguments itself. The tools also pair
naturally with the two safety mitigations implemented (format validation on
order_id, expression sanitization before eval).

---

## Multi-Step Goal

> *"I want to buy two more of order A1003. What would the total cost be,
> and is the original still under warranty? Give me a structured summary."*

This goal cannot be answered with a single tool call. The agent must:
1. Call `lookup_order(A1003)` to get price and purchase details
2. Call `calculate(250 * 2)` to compute the total cost for two units
3. Call `check_warranty(2025-11-15, 24)` to determine warranty status
4. Assemble a structured final answer

---

## Structured Output

The agent returns a JSON object after completing all tool calls:

```json
{
  "goal": "I want to buy two more of order A1003...",
  "order": "A1003",
  "quantity": 2,
  "unit_price": 250,
  "total_cost": 500,
  "warranty": {
    "active": true,
    "expiry_date": "2027-11-15"
  },
  "agent_summary": "...",
  "tool_calls_made": 3
}
```

---

## Reliability Note — Step Limit & Graceful Failure

The agent loop has a hard cap of **8 steps**. If the agent has not produced
a final answer within 8 iterations, the loop exits cleanly and the structured
output includes `agent_summary: "Agent could not complete the goal within the
step limit."` rather than hanging indefinitely.

Two additional failure modes are handled:
- **Empty response** (model returns no content and no tool call) → loop
  appends a nudge message and continues
- **Early stop** (model announces intent but stops before calling a required
  tool) → loop detects the missing tool call and re-prompts

This means the agent never silently returns an incomplete answer and never
runs without bound.

---

## Safety Note — Argument Validation Before Tool Execution

Every tool validates its arguments before acting, providing defence-in-depth
against prompt injection attacks that hijack the agent into passing malicious
arguments:

**`lookup_order` — format validation**
- Validates `order_id` against regex `A\d{4}` before touching the orders dict
- Defends against: path traversal (`../../etc/passwd`), injection strings,
  or any value that doesn't match the expected format
- If validation fails → returns `{"error": "Invalid order_id format"}` without
  touching any data

**`calculate` — expression sanitization**
- Validates the expression against `[\d\s\.\+\-\*\/\(\)]+` before calling `eval()`
- Defends against: arbitrary code execution via `eval()` —
  e.g. `__import__('os').system('rm -rf /')` is rejected before execution
- If validation fails → returns `{"error": "Unsafe expression rejected"}` without
  evaluating anything

Even if the LLM is fully hijacked by a prompt injection, the tools refuse to
act on malicious arguments. The validation happens in Python, outside the
model's control.

---

## Captured Run

```
Goal: 'I want to buy two more of order A1003. What would the total cost be,
and is the original still under warranty? Give me a structured summary.'
============================================================

--- Step 1 ---
  [finish_reason=tool_calls]
  [TOOL CALL] lookup_order({'order_id': 'A1003'})
  [TOOL RESULT] {'order_id': 'A1003', 'item': 'monitor', 'price': 250,
                 'purchased': '2025-11-15', 'warranty_months': 24}

--- Step 2 ---
  [finish_reason=tool_calls]
  [TOOL CALL] calculate({'expression': '250 * 2'})
  [TOOL RESULT] {'result': 500}

--- Step 3 ---
  [NUDGE] check_warranty not yet called — nudging...

--- Step 4 ---
  [finish_reason=tool_calls]
  [TOOL CALL] check_warranty({'purchased': '2025-11-15', 'warranty_months': 24})
  [TOOL RESULT] {'purchase_date': '2025-11-15', 'warranty_months': 24,
                 'expiry_date': '2027-11-15', 'today': '2026-07-06',
                 'warranty_active': True}

--- Step 5 ---
  [finish_reason=stop]
  [FINAL ANSWER] The monitor from order A1003 costs $250 per unit.
  Two additional monitors would cost $500 in total. The original order
  is still under warranty until November 15, 2027.

============================================================
STRUCTURED OUTPUT:
{
  "goal": "I want to buy two more of order A1003...",
  "order": "A1003",
  "quantity": 2,
  "unit_price": 250,
  "total_cost": 500,
  "warranty": {
    "active": true,
    "expiry_date": "2027-11-15"
  },
  "agent_summary": "The monitor from order A1003 costs $250...",
  "tool_calls_made": 3
}
```

---

## Stack

- **Model:** `qwen2.5:3b` via Ollama (local, no API key)
- **Loop:** Hand-rolled Python tool-use loop (no agent framework)
- **Data:** `orders.json` (local file)
- **No API key committed**
