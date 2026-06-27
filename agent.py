"""
Meal Plan Agent – Google ADK implementation
============================================
Scenario : Smart 3-Day Healthy Meal Planner
Goal     : Build a 3-day meal plan under 2 000 kcal/day that is high in
           protein, then return a structured weekly nutrition summary.

Three tools
-----------
1. search_recipes        – filter the local recipe catalogue by meal type
                           and dietary tag.
2. get_nutrition_info    – retrieve per-serving macro-nutrient data for a
                           recipe by its ID.
3. calculate_meal_plan   – aggregate daily & weekly nutrition totals and
                           assemble the final structured result.

Reliability
-----------
* A hard step-limit (MAX_STEPS = 15) prevents the agent from looping
  forever.  When the limit is hit the agent returns whatever partial
  result it has built, together with an "incomplete" flag.

Safety
------
* Tool-argument validation: every tool validates its incoming arguments
  *before* touching any data.  Unknown meal_type values, out-of-range
  recipe IDs, or non-numeric numeric arguments are rejected with a
  descriptive error string that the agent can reason about.  This
  prevents prompt-injection attacks from forcing the agent to call
  tools with attacker-controlled, malformed inputs that could crash the
  application or leak unintended data.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import google.generativeai as genai
from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import FunctionTool

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
MODEL_ID   = "gemini-2.0-flash"
APP_NAME   = "meal_plan_agent"
MAX_STEPS  = 15  # reliability: hard cap on agent reasoning steps

DATA_DIR   = Path(__file__).parent / "data"

ALLOWED_MEAL_TYPES = {"breakfast", "lunch", "dinner"}
ALLOWED_TAGS       = {
    "high-protein", "low-carb", "high-fiber", "vegetarian",
    "vegan-option", "gluten-free", "omega-3", "quick",
}

# ---------------------------------------------------------------------------
# Local data loaders (read once, keep in memory)
# ---------------------------------------------------------------------------
with open(DATA_DIR / "recipes.json",   encoding="utf-8") as _f:
    _RECIPES_DB: list[dict] = json.load(_f)["recipes"]

with open(DATA_DIR / "nutrition.json", encoding="utf-8") as _f:
    _NUTRITION_DB: dict[str, dict] = json.load(_f)["nutrition"]

# ---------------------------------------------------------------------------
# Tool 1 – search_recipes
# ---------------------------------------------------------------------------
def search_recipes(meal_type: str, tag: str = "high-protein") -> str:
    """
    Search the recipe catalogue and return matching recipes as JSON.

    Args:
        meal_type: One of 'breakfast', 'lunch', or 'dinner'.
        tag:       Dietary tag to filter by (e.g. 'high-protein').
                   Defaults to 'high-protein'.

    Returns:
        JSON string with a list of matching recipes, or an error string.
    """
    # ── Safety: validate arguments before touching data ──────────────────
    meal_type = meal_type.strip().lower()
    tag       = tag.strip().lower()

    if meal_type not in ALLOWED_MEAL_TYPES:
        return (
            f"[TOOL ERROR] Unknown meal_type '{meal_type}'. "
            f"Allowed values: {sorted(ALLOWED_MEAL_TYPES)}"
        )
    if tag not in ALLOWED_TAGS:
        return (
            f"[TOOL ERROR] Unknown tag '{tag}'. "
            f"Allowed values: {sorted(ALLOWED_TAGS)}"
        )

    matches = [
        r for r in _RECIPES_DB
        if r["meal_type"] == meal_type and tag in r["tags"]
    ]
    return json.dumps({"meal_type": meal_type, "tag": tag, "recipes": matches})


# ---------------------------------------------------------------------------
# Tool 2 – get_nutrition_info
# ---------------------------------------------------------------------------
def get_nutrition_info(recipe_id: str) -> str:
    """
    Return per-serving macro-nutrient data for a recipe.

    Args:
        recipe_id: The recipe identifier (e.g. 'R001').

    Returns:
        JSON string with nutrition details, or an error string.
    """
    # ── Safety: validate format before lookup ────────────────────────────
    recipe_id = recipe_id.strip().upper()

    if not re.fullmatch(r"R\d{3}", recipe_id):
        return (
            f"[TOOL ERROR] Invalid recipe_id format '{recipe_id}'. "
            "Expected format: R followed by three digits (e.g. R007)."
        )
    if recipe_id not in _NUTRITION_DB:
        return (
            f"[TOOL ERROR] recipe_id '{recipe_id}' not found in nutrition "
            "database."
        )

    return json.dumps(_NUTRITION_DB[recipe_id])


# ---------------------------------------------------------------------------
# Tool 3 – calculate_meal_plan
# ---------------------------------------------------------------------------
def calculate_meal_plan(
    day1_breakfast_id: str,
    day1_lunch_id:     str,
    day1_dinner_id:    str,
    day2_breakfast_id: str,
    day2_lunch_id:     str,
    day2_dinner_id:    str,
    day3_breakfast_id: str,
    day3_lunch_id:     str,
    day3_dinner_id:    str,
    calorie_limit:     int = 2000,
) -> str:
    """
    Aggregate daily and weekly nutrition totals for a 3-day meal plan.

    Args:
        day1_breakfast_id … day3_dinner_id : Recipe IDs for each meal slot.
        calorie_limit                       : Daily calorie ceiling (default 2000).

    Returns:
        JSON string with per-day breakdowns and a 3-day summary,
        including a 'within_limit' flag per day.
    """
    # ── Safety: validate all IDs and the numeric limit ───────────────────
    all_ids = [
        day1_breakfast_id, day1_lunch_id, day1_dinner_id,
        day2_breakfast_id, day2_lunch_id, day2_dinner_id,
        day3_breakfast_id, day3_lunch_id, day3_dinner_id,
    ]
    for rid in all_ids:
        rid_clean = rid.strip().upper()
        if not re.fullmatch(r"R\d{3}", rid_clean):
            return (
                f"[TOOL ERROR] Invalid recipe_id '{rid}'. "
                "Each ID must follow the format R followed by three digits."
            )
        if rid_clean not in _NUTRITION_DB:
            return f"[TOOL ERROR] recipe_id '{rid_clean}' not found."

    if not isinstance(calorie_limit, int) or calorie_limit <= 0:
        return (
            f"[TOOL ERROR] calorie_limit must be a positive integer, "
            f"got '{calorie_limit}'."
        )

    # ── Aggregate ─────────────────────────────────────────────────────────
    def _get(rid: str) -> dict:
        return _NUTRITION_DB[rid.strip().upper()]

    days_raw = [
        {
            "breakfast": _get(day1_breakfast_id),
            "lunch":     _get(day1_lunch_id),
            "dinner":    _get(day1_dinner_id),
        },
        {
            "breakfast": _get(day2_breakfast_id),
            "lunch":     _get(day2_lunch_id),
            "dinner":    _get(day2_dinner_id),
        },
        {
            "breakfast": _get(day3_breakfast_id),
            "lunch":     _get(day3_lunch_id),
            "dinner":    _get(day3_dinner_id),
        },
    ]

    plan: dict[str, Any] = {
        "calorie_limit_per_day": calorie_limit,
        "days": [],
        "three_day_totals": {
            "calories": 0,
            "protein_g": 0,
            "carbs_g": 0,
            "fat_g": 0,
            "fiber_g": 0,
        },
        "within_daily_limit_all_days": True,
    }

    for i, day_meals in enumerate(days_raw, start=1):
        day_totals = {
            "calories": 0,
            "protein_g": 0,
            "carbs_g": 0,
            "fat_g": 0,
            "fiber_g": 0,
        }
        meals_out = {}
        for slot, nutr in day_meals.items():
            meals_out[slot] = {
                "name":       nutr["name"],
                "recipe_id":  nutr["recipe_id"],
                "calories":   nutr["calories"],
                "protein_g":  nutr["protein_g"],
            }
            for key in day_totals:
                day_totals[key] += nutr[key]

        within = day_totals["calories"] <= calorie_limit
        if not within:
            plan["within_daily_limit_all_days"] = False

        plan["days"].append({
            "day": i,
            "meals": meals_out,
            "daily_totals": day_totals,
            "within_limit": within,
        })
        for key in plan["three_day_totals"]:
            plan["three_day_totals"][key] += day_totals[key]

    plan["three_day_totals"]["avg_daily_calories"] = round(
        plan["three_day_totals"]["calories"] / 3, 1
    )

    return json.dumps({"meal_plan": plan}, indent=2)


# ---------------------------------------------------------------------------
# Build the ADK Agent
# ---------------------------------------------------------------------------
def build_agent() -> Agent:
    recipe_tool   = FunctionTool(search_recipes)
    nutrition_tool = FunctionTool(get_nutrition_info)
    calc_tool      = FunctionTool(calculate_meal_plan)

    agent = Agent(
        name=APP_NAME,
        model=MODEL_ID,
        description=(
            "A meal-planning assistant that searches recipes, retrieves "
            "nutrition info, and assembles a healthy 3-day meal plan."
        ),
        instruction=(
            "You are a professional nutrition coach. "
            "The user wants a 3-day meal plan that:\n"
            "  • stays under 2 000 kcal per day\n"
            "  • maximises protein (aim for ≥ 100 g/day)\n"
            "  • covers breakfast, lunch, and dinner each day\n\n"
            "ALWAYS follow these steps in order:\n"
            "1. Call search_recipes for each meal slot "
            "(breakfast, lunch, dinner) with tag='high-protein'.\n"
            "2. Call get_nutrition_info for the recipe IDs you want to "
            "select for the plan — pick the highest-protein options that "
            "keep the day under 2 000 kcal.\n"
            "3. Call calculate_meal_plan exactly once with the nine chosen "
            "recipe IDs and calorie_limit=2000 to build the structured "
            "result.\n"
            "4. Return the final structured meal plan JSON to the user "
            "with a short plain-language summary. "
            "Do not make up nutrition data — only use tool results."
        ),
        tools=[recipe_tool, nutrition_tool, calc_tool],
    )
    return agent


# ---------------------------------------------------------------------------
# Runner with step-limit (reliability safeguard)
# ---------------------------------------------------------------------------
def run_agent(user_goal: str) -> dict[str, Any]:
    """
    Run the meal-plan agent with a hard step cap.

    Returns a dict with keys:
        result   – the final agent text (may be partial if capped)
        steps    – number of reasoning steps consumed
        capped   – True if the step limit was reached
    """
    session_service = InMemorySessionService()
    runner = Runner(
        agent=build_agent(),
        app_name=APP_NAME,
        session_service=session_service,
    )

    session = session_service.create_session(
        app_name=APP_NAME,
        user_id="student_user",
    )

    from google.genai import types as genai_types

    content = genai_types.Content(
        role="user",
        parts=[genai_types.Part(text=user_goal)],
    )

    final_text = ""
    steps      = 0
    capped     = False

    for event in runner.run(
        user_id=session.user_id,
        session_id=session.id,
        new_message=content,
    ):
        steps += 1

        # Reliability: abort if the step cap is reached
        if steps > MAX_STEPS:
            capped = True
            print(
                f"\n[RELIABILITY] Step limit ({MAX_STEPS}) reached — "
                "stopping the agent to prevent runaway loops."
            )
            break

        # Collect the agent's final text response
        if event.is_final_response() and event.content and event.content.parts:
            for part in event.content.parts:
                if hasattr(part, "text") and part.text:
                    final_text += part.text

    return {"result": final_text, "steps": steps, "capped": capped}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    GOAL = (
        "Build me a 3-day healthy meal plan that stays under 2 000 calories "
        "per day and is high in protein. Give me a full structured nutrition "
        "summary at the end."
    )

    print("=" * 65)
    print("  Meal Plan Agent  –  Google ADK")
    print("=" * 65)
    print(f"Goal: {GOAL}\n")

    output = run_agent(GOAL)

    print("\n── Agent Result ──────────────────────────────────────────────")
    print(output["result"])
    print("──────────────────────────────────────────────────────────────")
    print(f"Steps used : {output['steps']} / {MAX_STEPS}")
    print(f"Capped     : {output['capped']}")
