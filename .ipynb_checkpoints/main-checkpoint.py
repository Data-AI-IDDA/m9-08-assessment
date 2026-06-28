"""Command-line entry point for the Study Planner agent."""

from __future__ import annotations

import json
import sys

from agent.agent_loop import run_agent


DEFAULT_PROMPT = "Create a study plan for my Data Structures exam in 10 days."


def main() -> None:
    user_prompt = " ".join(sys.argv[1:]).strip() or DEFAULT_PROMPT
    result = run_agent(user_prompt)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
