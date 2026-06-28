# My Multi-Tool Agent Solution

made a custom python loop (`agent.py`) using `minimax-m3:cloud` on local ollama.

### tools & what they do
went with the **Trip Concierge** one.
my agent has 3 tools:
1. `search_flights(dest)` -> get flight price
2. `search_hotels(dest, nights)` -> get hotel cost
3. `calculate(expr)` -> do the math

goal: "Plan a 3-day trip to Porto under €600 and give me the total."

### reliabilty stuff
i added a max step limit (10 steps). basicly if it gets stuck in a loop or something breaks, it just stops at 10 and doesnt run forever melting my laptop.

### saftey
the `calculate` tool uses `eval()` which is super dangerous normaly. so i added a regex check before it runs to make sure only math stuff (like numbers, +, -, *, /) is alowed. if someone trys to pass weird code it blocks it right away. 

### captured run
here is the run where it worked!

```text
Goal: Plan a 3-day trip to Porto under €600 and give me the total.

--- Step 1 ---
Agent Response:
Thought: I need to plan a 3-day trip to Porto under €600. Let me start by searching for flights to Porto.
Action: search_flights
Action Input: {"destination": "Porto"}

  [Tool Call] search_flights('Porto')
Observation: {"price": 150}

--- Step 2 ---
Agent Response:
Thought: Flight is €150. Now let me search for hotels for 3 nights in Porto.
Action: search_hotels
Action Input: {"destination": "Porto", "nights": 3}

  [Tool Call] search_hotels('Porto', 3)
Observation: {"price_per_night": 90, "total": 270}

--- Step 3 ---
Agent Response:
Thought: Flight €150 + Hotel €270 = €420. That leaves €180 for food/activities over 3 days (€60/day), which is reasonable. Total is under €600.
Action: calculate
Action Input: {"expression": "150 + 270"}

  [Tool Call] calculate('150 + 270')
Observation: {"result": 420}

--- Step 4 ---
Agent Response:
Final Answer: {"itinerary": "3-day trip to Porto: Flight (€150) + 3 nights hotel (€270) + €180 budget for food, activities, and local transport (€60/day). Total: €420, well under the €600 budget. Enjoy exploring Porto!", "total_cost": 420}


=== SUCCESS ===
{
  "itinerary": "3-day trip to Porto: Flight (\u20ac150) + 3 nights hotel (\u20ac270) + \u20ac180 budget for food, activities, and local transport (\u20ac60/day). Total: \u20ac420, well under the \u20ac600 budget. Enjoy exploring Porto!",
  "total_cost": 420
}