# Study Planner Agent

This is a multi-tool agent that builds a study plan for any exam.
The agent decides its own steps — it is not a fixed script.

---

## What It Does

The user gives a goal like:

> "Build me a study plan for the Data Science exam with total hours."

The agent calls three tools by itself, in the right order, and returns a JSON result.

---

## The Three Tools

| Tool | What it does |
|---|---|
| `list_topics` | Gets the list of topics for the exam |
| `estimate_effort` | Gives the study hours needed for one topic |
| `calculate_total_hours` | Adds all the hours together and returns the total |

I chose these three tools because the goal has three clear steps:
first find the topics, then estimate each one, then add them up.
Each step needs the result from the step before it — so the agent must reason and call tools in order.

> **Note on model choice:** I used [Ollama](https://ollama.com/) with the `qwen2.5` model running locally,
> instead of a cloud API. This is because I reached my free API limit on Google Gemini.
> Ollama runs the model on your own computer — no API key is needed and no key is committed to the repo.

---

## How to Run

**Step 1 — Install Ollama**

Go to [https://ollama.com](https://ollama.com) and install it.

**Step 2 — Pull the model**

```bash
ollama pull qwen2.5
```

**Step 3 — Install the Python library**

```bash
pip install ollama
```

**Step 4 — Run the agent**

```bash
python agent.py
```

---

## Reliability Note

**Two problems an agent can have:**
1. It loops forever.
2. A small model may skip a tool or return bad JSON.

**How I solved both:**

### 1. Step limit

```python
STEP_LIMIT = 12  # agent cannot run more than 12 steps

while step < STEP_LIMIT:
    step += 1
    ...

# if limit is reached, return error JSON
return json.dumps({"error": "Step limit exceeded."})
```

If the agent cannot finish in 12 steps, it stops safely.

### 2. Agent Enforcer (fallback logic)

The agent tracks what it collects during the run:

```python
collected_topics: list[str] = []
collected_hours:  list[int] = []
total_hours_called = False
```

If the model gives a text reply but **skipped** `calculate_total_hours`, the code calls it automatically:

```python
if not total_hours_called and collected_hours:
    print("[Agent Enforcer] Model skipped calculate_total_hours. Calling it now...")
    total = calculate_total_hours(collected_hours)
```

If the model returns broken JSON, the code **builds the result itself** from the tracked data:

```python
if parsed is None and collected_topics and collected_hours:
    print("[Agent Enforcer] Building result from tracked data...")
    parsed = {
        "exam": "...",
        "study_plan": [{"topic": t, "hours": h} for t, h in zip(collected_topics, collected_hours)],
        "total_hours": calculate_total_hours(collected_hours),
    }
```

This means the agent always returns a valid structured result — even when the model makes mistakes.

---

## Safety Note

**Problem:** Tool results come from outside the program. They could contain bad data —
for example, a negative number, a number that is too large, or a value that is not a number at all.

**Solution:** I treat all tool outputs as untrusted data and validate them inside `calculate_total_hours`.

```python
# 1. Wrong type → skip
try:
    val = int(h)
except (ValueError, TypeError):
    print(f"[SAFETY WARNING] Invalid value ({h!r}), skipping.")
    continue

# 2. Negative number → reset to 0
if val < 0:
    print(f"[SAFETY WARNING] Negative value ({val}), resetting to 0.")
    val = 0

# 3. Too large → cap at 168 (hours in one week)
elif val > 168:
    print(f"[SAFETY WARNING] Too large ({val}), capping at 168.")
    val = 168
```

I also validate the input in `estimate_effort`:

```python
# Not a string → return default
if not isinstance(topic, str):
    return 3

# String too long → possible injection → return default
if len(topic) > 200:
    return 3
```

**What attack does this defend against?**

If a tool returns bad data (by accident or by a malicious tool), the agent will not crash or produce a wrong total.
For example, if a tool returns `[-999, "hello", 9999]`, the code cleans it to `[0, 168]` and continues safely.

---

## Captured Run

This is a real run of the agent:

```
🚀 Agent started! Goal: Build me a study plan for the Data Science exam with total hours.
==================================================

[Step 1] LLM is reasoning...
[Tool Call] list_topics called with argument: Data Science
[Tool Output] -> ['Linear Regression', 'Convolutional Neural Networks (CNN)', 'XGBoost Optimization']

[Step 2] LLM is reasoning...
[Tool Call] estimate_effort called with argument: Linear Regression
[Tool Output] -> 4

[Step 3] LLM is reasoning...
[Tool Call] estimate_effort called with argument: Convolutional Neural Networks (CNN)
[Tool Output] -> 8

[Step 4] LLM is reasoning...
[Tool Call] estimate_effort called with argument: XGBoost Optimization
[Tool Output] -> 6

[Step 5] LLM is reasoning...
[Tool Call] calculate_total_hours called with argument: [4, 8, 6]
[Tool Output] -> 18

[Step 6] LLM is reasoning...

[Final Step] Agent finished execution.

==================== FINAL STRUCTURED RESPONSE (JSON) ====================
{
  "exam": "Data Science",
  "study_plan": [
    {
      "topic": "Linear Regression",
      "hours": 4
    },
    {
      "topic": "Convolutional Neural Networks (CNN)",
      "hours": 8
    },
    {
      "topic": "XGBoost Optimization",
      "hours": 6
    }
  ],
  "total_hours": 18
}
```

The agent called all three tools by itself, in the right order, without any hardcoded steps.

---

## Files

```
.
├── agent.py      # the agent code
└── README.md     # this file
```