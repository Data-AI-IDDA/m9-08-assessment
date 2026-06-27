# Study Planner Agent

## Scenario

This project implements an AI Study Planner Agent using Google ADK.

The agent helps students create a structured study plan before an exam.

The user provides:

- subject
- available days

The agent collects topic information from tools, calculates the total workload, and generates a structured JSON study plan.

---

# Tools

The agent uses three tools.

## 1. list_topics(subject)

Purpose:

Returns all available topics for a selected subject.

Reason:

The agent should only use topics stored in the knowledge base and avoid generating nonexistent topics.

---

## 2. estimate_effort(subject, topic)

Purpose:

Returns information about a specific topic:

- required hours
- priority
- description

Reason:

The agent uses this information to estimate the workload for each topic and build a realistic study plan.

---

## 3. calculate_schedule(total_hours, days)

Purpose:

Calculates the recommended daily study time.

Reason:

It converts the total workload into a daily study schedule based on the number of available days.

---

# Agent Workflow

The agent autonomously decides when to call tools.

Example:

User:

```text
I have 4 days before my Machine Learning exam. Create a study plan.
```

Workflow:

1. Calls `list_topics(subject)`
2. Calls `estimate_effort(subject, topic)` for each returned topic
3. Calculates the total required study hours
4. Calls `calculate_schedule(total_hours, days)`
5. Returns a structured JSON response

---

# Reliability

To prevent infinite execution loops, the agent enforces a maximum of **10 tool calls** during a single run.

If this limit is exceeded, execution stops and an error is returned instead of continuing indefinitely.

The tools also perform input validation and raise clear errors for invalid requests instead of generating unsupported information.

---

# Safety

A safety mitigation was implemented through input validation.

Before performing any action, the tools validate user-provided arguments.

Examples:

- Unknown subjects are rejected.
- Unknown topics are rejected.
- Invalid day values are rejected.
- Unrealistic schedule values are rejected.

This prevents malformed or unexpected inputs from producing incorrect study plans.

---

# Captured Run

## User Request

```text
I have 4 days before my Machine Learning exam. Create a study plan.
```

## Tool Calls

```text
[TOOL] list_topics('Machine Learning')

[TOOL] estimate_effort('Machine Learning', 'Linear Algebra')

[TOOL] estimate_effort('Machine Learning', 'Probability')

[TOOL] estimate_effort('Machine Learning', 'Regression')

[TOOL] estimate_effort('Machine Learning', 'Decision Trees')

[TOOL] estimate_effort('Machine Learning', 'Neural Networks')

[TOOL] calculate_schedule(24, 4)
```

## Final Structured Result

```json
{
  "subject": "Machine Learning",
  "days_available": 4,
  "topics": [
    {
      "topic": "Linear Algebra",
      "hours": 5,
      "priority": "High",
      "description": "Vectors, matrices, matrix multiplication, eigenvalues and eigenvectors."
    },
    {
      "topic": "Probability",
      "hours": 4,
      "priority": "Medium",
      "description": "Probability rules, conditional probability, Bayes theorem and distributions."
    },
    {
      "topic": "Regression",
      "hours": 6,
      "priority": "High",
      "description": "Linear regression, logistic regression and model evaluation."
    },
    {
      "topic": "Decision Trees",
      "hours": 3,
      "priority": "Medium",
      "description": "Tree-based models, information gain and random forests."
    },
    {
      "topic": "Neural Networks",
      "hours": 8,
      "priority": "High",
      "description": "Perceptrons, backpropagation and deep learning fundamentals."
    }
  ],
  "total_hours": 24,
  "hours_per_day": 6.0
}
```

---

# Technologies

- Python
- Google ADK
- LiteLLM
- Ollama
- Qwen 2.5 7B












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
