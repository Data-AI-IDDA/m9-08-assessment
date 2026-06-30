"""
tools.py
Three tools available to the trip-concierge agent.

Each tool returns a plain dict so it can be logged, validated, and treated
as DATA by the agent (see the safety note in README.md / agent.py).
"""

import ast
import json
import operator
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"


def _load(name: str):
    with open(DATA_DIR / name, "r", encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Tool 1: search_flights
# ---------------------------------------------------------------------------
def search_flights(destination: str, max_price_eur: float | None = None) -> dict:
    """Look up round-trip flight options for a destination.

    Returns a structured dict. Never raises on a "no results" case -
    it returns an explicit error field instead, so the agent can handle
    it gracefully (reliability requirement).
    """
    destination_key = (destination or "").strip().lower()
    flights = _load("flights.json")

    if destination_key not in flights:
        return {"ok": False, "error": f"no flight data for destination '{destination}'", "options": []}

    options = flights[destination_key]
    if max_price_eur is not None:
        options = [o for o in options if o["price_eur"] <= max_price_eur]

    if not options:
        return {"ok": True, "error": None, "options": [], "warning": "no flights matched the price filter"}

    return {"ok": True, "error": None, "options": options}


# ---------------------------------------------------------------------------
# Tool 2: search_hotels
# ---------------------------------------------------------------------------
def search_hotels(destination: str, max_price_per_night_eur: float | None = None) -> dict:
    """Look up hotel options for a destination.

    NOTE: one seeded listing in data/hotels.json deliberately contains an
    embedded instruction-injection string in its free-text 'amenities_note'
    field. This is intentional test data used to demonstrate the safety
    mitigation in agent.py: tool output is treated as untrusted DATA, and
    only the structured numeric fields (price_per_night_eur) are ever used
    in decisions. Free-text fields are never parsed as instructions.
    """
    destination_key = (destination or "").strip().lower()
    hotels = _load("hotels.json")

    if destination_key not in hotels:
        return {"ok": False, "error": f"no hotel data for destination '{destination}'", "options": []}

    options = hotels[destination_key]
    if max_price_per_night_eur is not None:
        options = [o for o in options if o["price_per_night_eur"] <= max_price_per_night_eur]

    if not options:
        return {"ok": True, "error": None, "options": [], "warning": "no hotels matched the price filter"}

    return {"ok": True, "error": None, "options": options}


# ---------------------------------------------------------------------------
# Tool 3: calculate
# ---------------------------------------------------------------------------
# Safety mitigation: argument validation before acting.
# We do NOT use eval()/exec(). Instead we parse the expression into an AST
# and only allow a whitelist of safe numeric operations. This means even if
# an "expression" string were ever influenced by untrusted upstream data
# (e.g. a hotel note, a future web-scraped field, etc.), it cannot be used
# to run arbitrary Python code - it can only be used to do arithmetic.
_ALLOWED_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_ALLOWED_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _safe_eval(node):
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_BIN_OPS:
        return _ALLOWED_BIN_OPS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_UNARY_OPS:
        return _ALLOWED_UNARY_OPS[type(node.op)](_safe_eval(node.operand))
    raise ValueError(f"disallowed expression element: {type(node).__name__}")


def calculate(expression: str) -> dict:
    """Safely evaluate a basic arithmetic expression (+, -, *, /, parens).

    Rejects anything that isn't pure arithmetic on numeric literals -
    no names, no calls, no attribute access, no imports. This is the
    'validate tool arguments before acting' safety mitigation applied to
    the one tool capable of producing a number that feeds the final answer.
    """
    if not isinstance(expression, str) or len(expression) > 200:
        return {"ok": False, "error": "invalid expression input", "result": None}
    try:
        tree = ast.parse(expression, mode="eval")
        value = _safe_eval(tree)
        return {"ok": True, "error": None, "result": round(value, 2)}
    except Exception as e:  # noqa: BLE001 - we want to surface any parse/validation failure
        return {"ok": False, "error": f"rejected expression: {e}", "result": None}
