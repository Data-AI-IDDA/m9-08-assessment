# Study Planner Agent 🎓

A **Google ADK** agent that builds a personalised Machine Learning exam study plan.  
The agent decides its own tool-call sequence — no hardwired script.

---

## Scenario & Tools

**Scenario:** Study Planner  
**Goal:** *"I have N days before my ML exam and can study X hours per day. Build me a complete study plan."*

| Tool | What it does |
|---|---|
| `list_topics` | Reads `data/topics.json` — returns all ML exam topics |
| `estimate_effort` | Maps each topic ID → study hours based on difficulty (easy=2h, medium=4h, hard=7h) |
| `calculate_plan` | Takes estimates + user constraints → builds a day-by-day schedule |

**Why these three?**  
They form a natural pipeline: *discover → estimate → plan*. No single tool can answer the goal alone — the agent must chain all three in sequence, which demonstrates genuine multi-step reasoning.

---

## Setup

```bash
# 1. Clone the repo
git clone <your-repo-url>
cd study-planner-agent

# 2. Virtual environment
python -m venv venv
source venv/bin/activate   # Windows PowerShell: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set your Gemini API key (never committed to repo)
# Mac/Linux:
export GOOGLE_API_KEY="your_key_here"
# Windows PowerShell:
$env:GOOGLE_API_KEY = "your_key_here"

# 5. Run
python agent.py
# Custom goal:
python agent.py "I have 5 days and 4 hours per day, plan my ML exam"
```

---

## How it works (Real ADK)

```python
# ADK Agent — plain Python functions, ADK wraps them automatically as FunctionTools
root_agent = Agent(
    name="study_planner_agent",
    model="gemini-3.1-flash-lite",
    instruction=INSTRUCTION,
    tools=[list_topics, estimate_effort, calculate_plan],
)

# Runner + async session
session_service = InMemorySessionService()
await session_service.create_session(app_name=..., user_id=..., session_id=...)
runner = Runner(agent=root_agent, app_name=..., session_service=session_service)

# Event loop — ADK handles all tool dispatching internally
async for event in runner.run_async(user_id=..., session_id=..., new_message=...):
    if event.get_function_calls(): ...   # log tool calls
    if event.is_final_response(): ...   # capture final answer
```

ADK automatically:
- Wraps Python functions as `FunctionTool` objects
- Dispatches tool calls to the right function
- Feeds results back to the model
- Manages conversation history in the session

---

## Reliability Note

**Step limit (`MAX_STEPS = 10`):**  
The event loop counter stops the agent if it exceeds 10 steps. A correct run uses ~6–7 events (as seen in the real run below); 10 gives comfortable headroom while preventing runaway loops caused by model hallucinations or tool errors.

**Graceful failure:**  
Every tool returns an `"error"` key instead of raising exceptions. `_parse_result()` strips markdown fences and catches `JSONDecodeError` so a bad response never crashes the program. The agent also correctly handles an infeasible plan — it still returns a full schedule and explains why time is insufficient.

---

## Safety Note

**Input validation before acting (`tools.py`):**

| Tool | Validation | Attack defended |
|---|---|---|
| `list_topics` | `filter_difficulty` must be `easy/medium/hard` | Prompt injection via malicious difficulty string |
| `estimate_effort` | `topic_ids` must be non-empty list of non-empty strings | Type confusion (None, int, nested objects) |
| `calculate_plan` | `available_days` ∈ [1,365], `hours_per_day` ∈ [1,12] | DoS via huge numbers generating millions of schedule rows |

Tool results are treated as **untrusted data** — never passed to `eval()`, always parsed with `json.loads()` inside a try/catch.

---

## Real Captured Run

```
PS> python agent.py "I have 5 days and 4 hours per day, plan my ML exam"

════════════════════════════════════════════════════════════
  STUDY PLANNER AGENT — Starting run
════════════════════════════════════════════════════════════
  Goal  : I have 5 days and 4 hours per day, plan my ML exam
  Model : gemini-2.0-flash-lite
────────────────────────────────────────────────────────────

  [Step 1] 🔧 Tool call : list_topics
               Args : {}
               ✅ Result : {'exam': 'Machine Learning Fundamentals', 'topics': [...7 topics...]}

  [Step 3] 🔧 Tool call : estimate_effort
               Args : {
                "topic_ids": [
                    "ml_basics", "linear_models", "decision_trees",
                    "neural_nets", "evaluation", "clustering", "feature_eng"
                ]
               }
               ✅ Result : {'estimates': {'ml_basics': {'difficulty': 'easy', 'estimated_hours': 2}, ...}}

  [Step 5] 🔧 Tool call : calculate_plan
               Args : {
                "available_days": 5,
                "hours_per_day": 4,
                "effort_estimates": { ...all 7 topics... }
               }
               ✅ Result : {'exam': 'Machine Learning Fundamentals', 'feasible': false, ...}

  Total steps : 7 / 10
────────────────────────────────────────────────────────────
```

**Structured JSON output:**

```json
{
  "exam": "Machine Learning Fundamentals",
  "feasible": false,
  "total_hours_needed": 32,
  "total_hours_available": 20,
  "days_needed": 8,
  "days_available": 5,
  "warning": "Not enough time! You need 32h but only have 20.0h.",
  "schedule": [
    {"day": 1, "hours": 4, "topic_id": "neural_nets",     "topic_name": "Neural Networks & Deep Learning"},
    {"day": 2, "hours": 3, "topic_id": "neural_nets",     "topic_name": "Neural Networks & Deep Learning"},
    {"day": 2, "hours": 1, "topic_id": "ml_basics",       "topic_name": "ML Basics & Types of Learning"},
    {"day": 3, "hours": 1, "topic_id": "ml_basics",       "topic_name": "ML Basics & Types of Learning"},
    {"day": 3, "hours": 3, "topic_id": "decision_trees",  "topic_name": "Decision Trees & Random Forests"},
    {"day": 4, "hours": 1, "topic_id": "decision_trees",  "topic_name": "Decision Trees & Random Forests"},
    {"day": 4, "hours": 3, "topic_id": "evaluation",      "topic_name": "Model Evaluation & Metrics"},
    {"day": 5, "hours": 1, "topic_id": "evaluation",      "topic_name": "Model Evaluation & Metrics"},
    {"day": 5, "hours": 3, "topic_id": "linear_models",   "topic_name": "Linear & Logistic Regression"},
    {"day": 6, "hours": 1, "topic_id": "linear_models",   "topic_name": "Linear & Logistic Regression"},
    {"day": 6, "hours": 3, "topic_id": "feature_eng",     "topic_name": "Feature Engineering & Selection"},
    {"day": 7, "hours": 4, "topic_id": "feature_eng",     "topic_name": "Feature Engineering & Selection"},
    {"day": 8, "hours": 4, "topic_id": "clustering",      "topic_name": "Clustering (K-Means, DBSCAN)"}
  ],
  "summary": {
    "days_available": 5,
    "days_needed": 8,
    "total_study_hours": 32,
    "total_topics": 7
  }
}
```

> **Note:** The agent correctly identified the plan as **not feasible** (32h needed vs 20h available) and still produced a complete 8-day schedule — showing exactly how many extra days are required. The agent made all 3 tool calls autonomously in the correct order without any hardwired scripting.

---

## Project Structure

```
study-planner-agent/
├── agent.py          # ADK Agent, Runner, async event loop, step-limit guard
├── tools.py          # list_topics, estimate_effort, calculate_plan (with validation)
├── data/
│   └── topics.json   # ML exam topic data (mock)
├── requirements.txt
```

---

## No API Keys in the Repo

`GOOGLE_API_KEY` is read from environment at runtime. Listed in `.gitignore`, never committed.
