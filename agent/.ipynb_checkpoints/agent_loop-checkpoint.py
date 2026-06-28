"""Model-driven tool loop for the Study Planner agent."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Protocol

from models.schemas import StudyPlan
from tools.calculate_hours import calculate_hours
from tools.estimate_effort import estimate_effort
from tools.list_topics import list_topics


MAX_STEPS = 8
LOG_PATH = Path("logs/tool_calls.log")

ToolFn = Callable[[dict[str, Any], dict[str, Any]], Any]


class AgentLike(Protocol):
    def next_action(self, user_prompt: str, scratchpad: list[dict[str, Any]]) -> dict[str, Any]:
        ...


TOOLS: dict[str, ToolFn] = {
    "list_topics": list_topics,
    "estimate_effort": estimate_effort,
    "calculate_hours": calculate_hours,
}


class ToolArgumentError(ValueError):
    """Raised when a model attempts an unsafe or invalid tool call."""


def run_agent(user_prompt: str, agent: AgentLike | None = None) -> dict[str, Any]:
    if agent is None:
        from agent.planner_agent import PlannerAgent

        active_agent: AgentLike = PlannerAgent()
    else:
        active_agent = agent

    try:
        requested_days = extract_days(user_prompt)
    except ToolArgumentError as exc:
        _reset_log()
        _log_failure(1, f"Invalid request: {exc}")
        return {"error": "Invalid tool arguments."}

    context: dict[str, Any] = {"listed_topics": [], "requested_days": requested_days}
    scratchpad: list[dict[str, Any]] = []
    _reset_log()

    tool_steps = 0

    while tool_steps < MAX_STEPS:
        step = tool_steps + 1
        action = _next_model_action(active_agent, user_prompt, scratchpad, step)
        if "error" in action:
            return action

        final_result = _maybe_return_final(action, context, step)
        if final_result is not None:
            return final_result

        if action.get("action") != "tool":
            _log_failure(step, f"Invalid action: {json.dumps(action)}")
            return {"error": "Invalid tool arguments."}

        tool_name = action.get("tool")
        arguments = action.get("arguments", {})

        if tool_name not in TOOLS or not isinstance(arguments, dict):
            _log_failure(step, f"Invalid tool request: {json.dumps(action)}")
            return {"error": "Invalid tool arguments."}

        try:
            _validate_tool_arguments(tool_name, arguments, context)
            _log_tool_call(step, tool_name, arguments)
            observation = TOOLS[tool_name](arguments, context)
            tool_steps += 1
        except ToolArgumentError as exc:
            _log_failure(step, f"Invalid arguments for {tool_name}: {exc}")
            return {"error": "Invalid tool arguments."}
        except Exception as exc:
            _log_failure(step, f"Tool {tool_name} failed: {exc}")
            return {"error": "Tool failed."}

        if tool_name == "estimate_effort":
            context.setdefault("estimated_hours", {})[observation["topic"]] = observation["hours"]
        if tool_name == "calculate_hours":
            context["total_hours"] = observation["total_hours"]

        scratchpad.append(
            {
                "step": step,
                "tool": tool_name,
                "arguments": arguments,
                "observation": observation,
            }
        )

    final_step = MAX_STEPS + 1
    action = _next_model_action(active_agent, user_prompt, scratchpad, final_step)
    if "error" in action:
        return action
    final_result = _maybe_return_final(action, context, final_step)
    if final_result is not None:
        return final_result

    _log_failure(MAX_STEPS, "Maximum agent steps reached.")
    return {"error": "Maximum agent steps reached."}


def _next_model_action(
    active_agent: AgentLike,
    user_prompt: str,
    scratchpad: list[dict[str, Any]],
    step: int,
) -> dict[str, Any]:
    try:
        return active_agent.next_action(user_prompt, scratchpad)
    except Exception as exc:
        _log_failure(step, f"Model failed: {exc}")
        return {"error": "Tool failed."}


def _maybe_return_final(action: dict[str, Any], context: dict[str, Any], step: int) -> dict[str, Any] | None:
    if action.get("action") != "final":
        return None
    try:
        plan = StudyPlan.model_validate(action["result"])
        _validate_final_plan(plan, context)
        return plan.model_dump()
    except Exception as exc:
        _log_failure(step, f"Final output validation failed: {exc}")
        return {"error": "Invalid tool arguments."}


def _validate_tool_arguments(tool_name: str, arguments: dict[str, Any], context: dict[str, Any]) -> None:
    if tool_name == "list_topics":
        if set(arguments) != {"subject"} or not isinstance(arguments["subject"], str):
            raise ToolArgumentError("list_topics requires a subject string.")
        return

    if tool_name == "estimate_effort":
        if set(arguments) != {"topic"} or not isinstance(arguments["topic"], str):
            raise ToolArgumentError("estimate_effort requires a topic string.")
        if arguments["topic"] not in context.get("listed_topics", []):
            raise ToolArgumentError("topic must come from list_topics output.")
        return

    if tool_name == "calculate_hours":
        if set(arguments) != {"hours"} or not isinstance(arguments["hours"], list):
            raise ToolArgumentError("calculate_hours requires an hours list.")
        if not arguments["hours"] or not all(isinstance(value, int) and value >= 0 for value in arguments["hours"]):
            raise ToolArgumentError("hours must be non-negative integers.")
        return


def _validate_final_plan(plan: StudyPlan, context: dict[str, Any]) -> None:
    if plan.days < 1 or plan.days > 60:
        raise ToolArgumentError("days must be between 1 and 60.")
    if context.get("requested_days") and plan.days != context["requested_days"]:
        raise ToolArgumentError("final days must match the user request.")
    if context.get("subject") and plan.subject != context["subject"]:
        raise ToolArgumentError("final subject must match the listed subject.")
    allowed_topics = set(context.get("listed_topics", []))
    returned_topics = {item.topic for item in plan.study_plan}
    

    if allowed_topics and returned_topics - allowed_topics:
        raise ToolArgumentError(
            f"Invalid topics: {returned_topics - allowed_topics}"
        )
    if any(item.day > plan.days for item in plan.study_plan):
        raise ToolArgumentError("scheduled day cannot exceed requested days.")
    estimated = context.get("estimated_hours", {})
    if estimated and any(estimated.get(item.topic) != item.hours for item in plan.study_plan):
        raise ToolArgumentError("final hours must match estimate_effort output.")
    if "total_hours" in context and plan.total_hours != context["total_hours"]:
        raise ToolArgumentError("final total must match calculate_hours output.")


def extract_days(user_prompt: str) -> int | None:
    match = re.search(r"\b(\d{1,2})\s+days?\b", user_prompt, re.IGNORECASE)
    if not match:
        return None
    days = int(match.group(1))
    if days < 1 or days > 60:
        raise ToolArgumentError("days must be between 1 and 60.")
    return days


def _reset_log() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    LOG_PATH.write_text("", encoding="utf-8")


def _log_tool_call(step: int, tool_name: str, arguments: dict[str, Any]) -> None:
    display_input = arguments.get("subject") or arguments.get("topic") or arguments.get("hours") or arguments
    with LOG_PATH.open("a", encoding="utf-8") as log_file:
        log_file.write(f"Step {step}:\n")
        log_file.write(f"Tool: {tool_name}\n")
        log_file.write(f"Input: {display_input}\n\n")


def _log_failure(step: int, message: str) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as log_file:
        log_file.write(f"Step {step} failure: {message}\n")
