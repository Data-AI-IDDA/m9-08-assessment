import re
import ast
import json
import operator
from pathlib import Path
from datetime import datetime

# ── Load data file once at import time ─────────────────────────
DATA_FILE = Path(__file__).parent / "data.json"

with DATA_FILE.open("r", encoding="utf-8") as _f:
    _DATA = json.load(_f)


# ──────────────────────────────────────────────────────────────
# SAFETY MITIGATION: AST-based safe calculator
# Never uses eval() — only allows +, -, *, /, **
# Defends against prompt-injection where a malicious tool result
# tries to pass code like __import__('os').system('rm -rf /')
# as an expression to be executed.
# ──────────────────────────────────────────────────────────────

_SAFE_OPS = {
    ast.Add:  operator.add,
    ast.Sub:  operator.sub,
    ast.Mult: operator.mul,
    ast.Div:  operator.truediv,
    ast.Pow:  operator.pow,
    ast.USub: operator.neg,
}

def _safe_eval_node(node):
    if isinstance(node, ast.Expression):
        return _safe_eval_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return float(node.value)
        raise ValueError(f"Non-numeric constant: {node.value!r}")
    if isinstance(node, ast.BinOp):
        op = type(node.op)
        if op not in _SAFE_OPS:
            raise ValueError(f"Operator not allowed: {op.__name__}")
        return _SAFE_OPS[op](_safe_eval_node(node.left), _safe_eval_node(node.right))
    if isinstance(node, ast.UnaryOp):
        op = type(node.op)
        if op not in _SAFE_OPS:
            raise ValueError(f"Unary operator not allowed: {op.__name__}")
        return _SAFE_OPS[op](_safe_eval_node(node.operand))
    raise ValueError(f"Disallowed AST node: {type(node).__name__}")


def calculate(expression: str) -> dict:
    """
    Safely evaluate a math expression.
    Allowed: numbers, +  -  *  /  **  parentheses.
    """
    expr = expression.strip()

    # Pre-parse whitelist: only digits, operators, spaces, dots, parens
    if not re.fullmatch(r"[\d\s\+\-\*\/\.\(\)]+", expr):
        return {
            "expression": expr,
            "result":     None,
            "error":      "Rejected: expression contains disallowed characters.",
        }

    try:
        tree   = ast.parse(expr, mode="eval")
        result = _safe_eval_node(tree)
        return {"expression": expr, "result": round(result, 2), "error": None}
    except ZeroDivisionError:
        return {"expression": expr, "result": None, "error": "Division by zero."}
    except Exception as e:
        return {"expression": expr, "result": None, "error": str(e)}


# ──────────────────────────────────────────────────────────────
# Flight search — reads from data.json
# ──────────────────────────────────────────────────────────────

def search_flights(origin: str, destination: str, date: str) -> dict:
    """
    Return flight options between two IATA codes on a given date.
    Data is loaded from data.json. Prices are in EUR.
    """
    origin      = origin.strip().upper()
    destination = destination.strip().upper()
    key         = f"{origin}_{destination}"

    flights = _DATA["flights"].get(key)

    if not flights:
        # Fallback: no route found in data.json
        return {
            "origin":            origin,
            "destination":       destination,
            "date":              date,
            "options":           [],
            "cheapest_flight":   None,
            "cheapest_price_eur": None,
            "error":             f"No flights found for route {key} in data.json.",
        }

    cheapest = min(flights, key=lambda f: f["price_eur"])

    return {
        "origin":             origin,
        "destination":        destination,
        "date":               date,
        "options":            flights,
        "cheapest_flight":    cheapest,
        "cheapest_price_eur": cheapest["price_eur"],
        "error":              None,
    }


# ──────────────────────────────────────────────────────────────
# Hotel search — reads from data.json
# ──────────────────────────────────────────────────────────────

def search_hotels(city: str, checkin: str, checkout: str) -> dict:
    """
    Return hotel options for a city between two dates.
    Data is loaded from data.json. Prices are EUR per night.
    """
    city_key = city.strip().lower()

    try:
        nights = (
            datetime.strptime(checkout, "%Y-%m-%d")
            - datetime.strptime(checkin,  "%Y-%m-%d")
        ).days
        if nights <= 0:
            nights = 3
    except ValueError:
        nights = 3

    hotels_raw = _DATA["hotels"].get(city_key)

    if not hotels_raw:
        return {
            "city":             city,
            "checkin":          checkin,
            "checkout":         checkout,
            "nights":           nights,
            "options":          [],
            "cheapest_hotel":   None,
            "cheapest_total_eur": None,
            "error":            f"No hotels found for '{city_key}' in data.json.",
        }

    options  = [
        {**h, "total_cost_eur": h["price_per_night_eur"] * nights}
        for h in hotels_raw
    ]
    cheapest = min(options, key=lambda h: h["price_per_night_eur"])

    return {
        "city":               city,
        "checkin":            checkin,
        "checkout":           checkout,
        "nights":             nights,
        "options":            options,
        "cheapest_hotel":     cheapest,
        "cheapest_total_eur": cheapest["total_cost_eur"],
        "error":              None,
    }