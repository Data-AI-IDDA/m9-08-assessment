# Study Planner Agent

## Scenario

This project implements a multi-tool Study Planner agent. Given a prompt such as:

```text
Create a study plan for my Data Structures exam in 10 days.
```

The model decides which tool to call next, gathers the exam topics, estimates effort, calculates total hours, and returns a structured JSON study plan.

The project uses a custom Python agent loop with Google GenAI and the required model:

```text
models/gemma-4-26b-a4b-it
```

No RAG, vector database, or embeddings are used.

## Tools

- `list_topics`: validates that the requested subject exists in `data/subjects.json`, then returns the topics for that subject.
- `estimate_effort`: validates that the topic came from the previous `list_topics` output, then returns the estimated hours.
- `calculate_hours`: validates a list of non-negative integer hours, then returns the total.

## Reliability

The loop defines `MAX_STEPS = 8` in `agent/agent_loop.py`. The limit caps tool calls so the agent cannot loop forever. After the eighth tool call, the agent may return one final validated JSON result; if it asks for another tool instead, the run stops with:

```json
{
  "error": "Maximum agent steps reached."
}
```

Tool and model failures are caught and returned as:

```json
{
  "error": "Tool failed."
}
```

Failures are also written to `logs/tool_calls.log`.

## Safety

The agent treats model tool requests as untrusted. Every tool call is validated before it runs:

- subjects must exist in `data/subjects.json`;
- topic names must come from `list_topics` output;
- hour lists must contain only non-negative integers;
- final output is validated with Pydantic;
- days must be between 1 and 60 in the final schema.

This protects against prompt injection and malicious tool calls. For example, if a user asks the model to estimate effort for `DELETE DATABASE`, `estimate_effort` refuses because that topic was not returned by `list_topics`.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Add your API key to `.env` or set `GOOGLE_API_KEY` in your shell. No API keys are committed.

## Run

```bash
python main.py "Create a study plan for my Data Structures exam in 10 days."
```

## Example Run

User prompt:

```text
Create a study plan for my Data Structures exam in 10 days.
```

Tool calls captured in `logs/tool_calls.log`:

```text
Step 1:
Tool: list_topics
Input: Data Structures

Step 2:
Tool: estimate_effort
Input: Arrays

Step 3:
Tool: estimate_effort
Input: Linked Lists

Step 4:
Tool: estimate_effort
Input: Stacks

Step 5:
Tool: estimate_effort
Input: Queues

Step 6:
Tool: estimate_effort
Input: Trees

Step 7:
Tool: estimate_effort
Input: Graphs

Step 8:
Tool: calculate_hours
Input: [3, 4, 3, 3, 6, 5]
```

Final JSON result:

```json
{
  "subject": "Data Structures",
  "days": 10,
  "total_hours": 24,
  "study_plan": [
    {"day": 1, "topic": "Arrays", "hours": 3},
    {"day": 2, "topic": "Linked Lists", "hours": 4},
    {"day": 3, "topic": "Stacks", "hours": 3},
    {"day": 4, "topic": "Queues", "hours": 3},
    {"day": 5, "topic": "Trees", "hours": 6},
    {"day": 7, "topic": "Graphs", "hours": 5}
  ]
}
```
