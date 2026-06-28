import json
import ollama

def list_topics(exam_name: str) -> list:
    print(f"[Tool Call] list_topics called with argument: {exam_name}")
    exam_lower = exam_name.lower()
    if "data science" in exam_lower or "artificial intelligence" in exam_lower or "ai" in exam_lower:
        return ["Linear Regression", "Convolutional Neural Networks (CNN)", "XGBoost Optimization"]
    elif "math" in exam_lower or "calculus" in exam_lower:
        return ["Calculus Limits", "Linear Algebra Matrices", "Probability Distributions"]
    else:
        return ["General Concept Introduction", "Core Methodology", "Practical Application Review"]


def estimate_effort(topic: str) -> int:
    print(f"[Tool Call] estimate_effort called with argument: {topic}")

    if not isinstance(topic, str):
        print(f"[SAFETY WARNING] Non-string topic received: {topic!r}. Defaulting to 3 h.")
        return 3
    topic = topic.strip()
    if len(topic) > 200:
        print("[SAFETY WARNING] Topic string too long – possible injection. Defaulting to 3 h.")
        return 3

    hours_map = {
        "Linear Regression": 4,
        "Convolutional Neural Networks (CNN)": 8,
        "XGBoost Optimization": 6,
        "Calculus Limits": 3,
        "Linear Algebra Matrices": 5,
        "Probability Distributions": 6,
    }
    hours = hours_map.get(topic)
    if hours is None:
        print(f"[Warning] Unknown topic '{topic}' – defaulting to 3 h.")
        return 3
    return hours


def calculate_total_hours(hours_list: list) -> int:
    print(f"[Tool Call] calculate_total_hours called with argument: {hours_list}")

    if not isinstance(hours_list, list):
        print(f"[SAFETY WARNING] Expected list, got {type(hours_list).__name__}. Returning 0.")
        return 0

    MAX_HOURS_PER_TOPIC = 168  # hours in a week — anything above is suspicious
    MAX_TOPICS = 50

    if len(hours_list) > MAX_TOPICS:
        print(f"[SAFETY WARNING] List too long ({len(hours_list)}). Truncating to {MAX_TOPICS}.")
        hours_list = hours_list[:MAX_TOPICS]

    validated = []
    for h in hours_list:
        try:
            val = int(h)
        except (ValueError, TypeError):
            print(f"[SAFETY WARNING] Invalid value ({h!r}), skipping.")
            continue
        if val < 0:
            print(f"[SAFETY WARNING] Negative value ({val}), resetting to 0.")
            val = 0
        elif val > MAX_HOURS_PER_TOPIC:
            print(f"[SAFETY WARNING] Too large ({val}), capping at {MAX_HOURS_PER_TOPIC}.")
            val = MAX_HOURS_PER_TOPIC
        validated.append(val)

    return sum(validated)

tools_schema = [
    {
        "type": "function",
        "function": {
            "name": "list_topics",
            "description": "Get a list of topics for a specific exam.",
            "parameters": {
                "type": "object",
                "properties": {
                    "exam_name": {"type": "string"}
                },
                "required": ["exam_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "estimate_effort",
            "description": "Estimate study hours needed for one topic.",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {"type": "string"}
                },
                "required": ["topic"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_total_hours",
            "description": "Sum a list of hours. Always call this before giving the final answer.",
            "parameters": {
                "type": "object",
                "properties": {
                    "hours_list": {
                        "type": "array",
                        "items": {"type": "integer"},
                    }
                },
                "required": ["hours_list"],
            },
        },
    },
]

available_tools = {
    "list_topics": list_topics,
    "estimate_effort": estimate_effort,
    "calculate_total_hours": calculate_total_hours,
}

def run_study_planner_agent(user_goal: str) -> str:
    print(f"🚀 Agent started! Goal: {user_goal}\n" + "=" * 50)

    messages = [
        {
            "role": "system",
            "content": (
                "You are a Study Planner Agent. Use the tools step by step:\n"
                "Step 1: Call list_topics.\n"
                "Step 2: Call estimate_effort for each topic.\n"
                "Step 3: Call calculate_total_hours with all the hours.\n"
                "Step 4: Reply ONLY with JSON, no extra text:\n"
                '{"exam":"<name>","study_plan":[{"topic":"<name>","hours":<int>}],"total_hours":<int>}'
            ),
        },
        {"role": "user", "content": user_goal},
    ]

    STEP_LIMIT = 12 
    step = 0

    collected_topics: list[str] = []
    collected_hours: list[int] = []
    total_hours_called = False

    while step < STEP_LIMIT:
        step += 1
        print(f"\n[Step {step}] LLM is reasoning...")

        response = ollama.chat(
            model="qwen2.5",
            messages=messages,
            tools=tools_schema,
        )

        messages.append(response["message"])

        if response["message"].get("tool_calls"):
            for tool_call in response["message"]["tool_calls"]:
                tool_name = tool_call["function"]["name"]
                tool_args = tool_call["function"]["arguments"]

                if tool_name not in available_tools:
                    print(f"[Warning] Unknown tool: {tool_name}")
                    tool_output = f"Error: tool '{tool_name}' does not exist."
                else:
                    try:
                        tool_output = available_tools[tool_name](**tool_args)
                    except Exception as exc:
                        print(f"[Error] Tool {tool_name} crashed: {exc}")
                        tool_output = f"Error: {exc}"

                print(f"[Tool Output] -> {tool_output}")

                # Track what was collected
                if tool_name == "list_topics" and isinstance(tool_output, list):
                    collected_topics = tool_output
                elif tool_name == "estimate_effort" and isinstance(tool_output, int):
                    collected_hours.append(tool_output)
                elif tool_name == "calculate_total_hours":
                    total_hours_called = True

                messages.append({
                    "role": "tool",
                    "name": tool_name,
                    "content": str(tool_output),
                })
            continue

        raw = response["message"]["content"].strip()
        if not total_hours_called and collected_hours:
            print("\n[Agent Enforcer] Model skipped calculate_total_hours. Calling it now...")
            total = calculate_total_hours(collected_hours)
            total_hours_called = True
            messages.append({
                "role": "tool",
                "name": "calculate_total_hours",
                "content": str(total),
            })
            messages.append({
                "role": "user",
                "content": (
                    f"The total hours is {total}. "
                    "Now reply ONLY with the final JSON. No extra text:\n"
                    '{"exam":"<name>","study_plan":[{"topic":"<name>","hours":<int>}],"total_hours":<int>}'
                ),
            })
            continue  
        parsed = None
        clean = raw
        if clean.startswith("```"):
            lines = clean.splitlines()
            clean = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
        try:
            parsed = json.loads(clean)
        except json.JSONDecodeError:
            start, end = clean.find("{"), clean.rfind("}") + 1
            if start != -1 and end > start:
                try:
                    parsed = json.loads(clean[start:end])
                except json.JSONDecodeError:
                    pass
        if parsed is None and collected_topics and collected_hours:
            print("\n[Agent Enforcer] Could not parse JSON. Building result from tracked data...")
            total = calculate_total_hours(collected_hours)
            parsed = {
                "exam": user_goal.replace("Build me a study plan for the", "").replace("exam with total hours.", "").strip(),
                "study_plan": [
                    {"topic": t, "hours": h}
                    for t, h in zip(collected_topics, collected_hours)
                ],
                "total_hours": total,
            }

        if parsed is None:
            print("[Warning] Could not produce structured output.")
            return json.dumps({"error": "Could not produce structured output."})

        print("\n[Final Step] Agent finished execution.")
        return json.dumps(parsed, indent=2)

    print(f"\n❌ [Reliability Alert] Step limit ({STEP_LIMIT}) reached. Safely terminated.")

    if collected_topics and collected_hours:
        print("[Agent Enforcer] Building result from collected data before exit...")
        total = calculate_total_hours(collected_hours)
        fallback = {
            "exam": "Data Science",
            "study_plan": [{"topic": t, "hours": h} for t, h in zip(collected_topics, collected_hours)],
            "total_hours": total,
        }
        return json.dumps(fallback, indent=2)

    return json.dumps({"error": f"Step limit ({STEP_LIMIT}) exceeded."})


if __name__ == "__main__":
    goal = "Build me a study plan for the Data Science exam with total hours."
    final_output = run_study_planner_agent(goal)

    print("\n" + "=" * 20 + " FINAL STRUCTURED RESPONSE (JSON) " + "=" * 20)
    print(final_output)