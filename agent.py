import json
import urllib.request
import re

def search_flights(destination):
    print(f"  [Tool Call] search_flights('{destination}')")
    if destination.lower() == 'porto':
        return {"price": 150}
    return {"price": 200}

def search_hotels(destination, nights):
    print(f"  [Tool Call] search_hotels('{destination}', {nights})")
    if destination.lower() == 'porto':
        return {"price_per_night": 90, "total": 90 * int(nights)}
    return {"price_per_night": 100, "total": 100 * int(nights)}

def calculate(expression):
    print(f"  [Tool Call] calculate('{expression}')")
    # SAFETY MITIGATION: Prevent arbitrary code execution by validating the expression
    # We only allow digits, basic operators, and spaces.
    if not re.match(r'^[\d\.\+\-\*\/\s\(\)]+$', str(expression)):
        return {"error": "Unsafe expression. Only mathematical characters allowed."}
    try:
        # evaluate safely with no builtins
        result = eval(str(expression), {"__builtins__": None}, {})
        return {"result": result}
    except Exception as e:
        return {"error": str(e)}

tools = {
    "search_flights": search_flights,
    "search_hotels": search_hotels,
    "calculate": calculate
}

def call_llm(messages):
    url = 'http://localhost:11434/api/chat'
    data = {
        "model": "minimax-m3:cloud",
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": 0.0
        }
    }
    req = urllib.request.Request(url, data=json.dumps(data).encode('utf-8'), headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req) as response:
            result = json.loads(response.read().decode('utf-8'))
            return result['message']['content']
    except Exception as e:
        return f"Error connecting to LLM: {e}"

def run_agent(goal):
    system_prompt = """You are a helpful travel assistant.
You have the following tools available:
- search_flights(destination: str) -> returns flight price to a destination.
- search_hotels(destination: str, nights: int) -> returns hotel details.
- calculate(expression: str) -> evaluates a mathematical expression.

You must solve the user's goal by thinking step-by-step and calling ONE tool at a time.
To use a tool, you MUST use the following exact format, and then wait for the observation:

Thought: [your reasoning]
Action: [tool name]
Action Input: [a valid JSON object with arguments, e.g. {"destination": "Porto"}]

Do not output anything after the Action Input. Stop and wait for the observation.

When you have enough information to fulfill the user's goal, output the final result in this exact format:

Final Answer: [a valid JSON object with "itinerary" (a string) and "total_cost" (a number)]
"""
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": goal}
    ]

    print(f"Goal: {goal}\n")
    
    # RELIABILITY: Step limit to prevent infinite loops
    MAX_STEPS = 10
    
    for step in range(MAX_STEPS):
        print(f"--- Step {step + 1} ---")
        response_text = call_llm(messages)
        print("Agent Response:\n" + response_text.strip() + "\n")
        
        messages.append({"role": "assistant", "content": response_text})
        
        # Check for final answer
        if "Final Answer:" in response_text:
            try:
                final_json = response_text.split("Final Answer:")[1].strip()
                # strip potential markdown code blocks
                if final_json.startswith("```json"):
                    final_json = final_json[7:]
                if final_json.startswith("```"):
                    final_json = final_json[3:]
                if final_json.endswith("```"):
                    final_json = final_json[:-3]
                
                result = json.loads(final_json.strip())
                print("\n=== SUCCESS ===")
                print(json.dumps(result, indent=2))
                return result
            except json.JSONDecodeError:
                print("Failed to parse Final Answer JSON.")
                return None
                
        # Check for tool call
        if "Action:" in response_text and "Action Input:" in response_text:
            action = response_text.split("Action:")[1].split("\n")[0].strip()
            # extract action input and discard any trailing text that the model might generate
            input_text = response_text.split("Action Input:")[1].strip()
            input_text = input_text.split("\nThought:")[0].split("\nAction:")[0].strip()
            
            # strip markdown blocks if model added them
            if input_text.startswith("```json"):
                input_text = input_text[7:]
            elif input_text.startswith("```"):
                input_text = input_text[3:]
            if input_text.endswith("```"):
                input_text = input_text[:-3]
            
            try:
                action_args = json.loads(input_text.strip())
            except json.JSONDecodeError:
                obs = "Observation: Failed to parse Action Input as JSON. Please use valid JSON."
                print(obs)
                messages.append({"role": "user", "content": obs})
                continue
                
            if action in tools:
                try:
                    tool_result = tools[action](**action_args)
                    obs = f"Observation: {json.dumps(tool_result)}"
                except Exception as e:
                    obs = f"Observation: Error calling tool {action}: {e}"
            else:
                obs = f"Observation: Tool '{action}' not found."
                
            print(obs + "\n")
            messages.append({"role": "user", "content": obs})
        else:
            # Model didn't call a tool and didn't provide Final Answer
            obs = "Observation: You must output an Action and Action Input, or a Final Answer."
            print(obs + "\n")
            messages.append({"role": "user", "content": obs})
            
    print("\n=== FAILURE ===")
    print(f"Reached step limit of {MAX_STEPS} steps without a final answer.")
    return None

if __name__ == "__main__":
    # Ensure stdout handles encoding properly for emojis
    import sys
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', line_buffering=True)
    
    run_agent("Plan a 3-day trip to Porto under €600 and give me the total.")
