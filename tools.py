"""
Tool implementations for the trip concierge agent.

Each tool validates its inputs before acting (safety mitigation: argument
validation guards against prompt-injection-crafted malicious inputs that try
to trigger lookups for nonsensical routes, negative budgets, or zero-night
stays — the agent can be manipulated by a hostile tool result to call another
tool with bad args, so we validate at the boundary).
"""

import re
from data import FLIGHTS, HOTELS

# ---------------------------------------------------------------------------
# Input validation helpers (safety mitigation)
# ---------------------------------------------------------------------------

_ROUTE_RE = re.compile(r"^[A-Z]{3}-[A-Z]{3}$")

def _require_str(val, name: str) -> str:
    if not isinstance(val, str) or not val.strip():
        raise ValueError(f"'{name}' must be a non-empty string, got {val!r}")
    return val.strip()

def _require_positive_int(val, name: str) -> int:
    if not isinstance(val, int) or isinstance(val, bool) or val < 1:
        raise ValueError(f"'{name}' must be a positive integer, got {val!r}")
    return val

def _require_positive_number(val, name: str):
    if not isinstance(val, (int, float)) or isinstance(val, bool) or val <= 0:
        raise ValueError(f"'{name}' must be a positive number, got {val!r}")
    return float(val)

# ---------------------------------------------------------------------------
# Tool 1: search_flights
# ---------------------------------------------------------------------------

def search_flights(origin: str, destination: str, sort_by: str = "price") -> dict:
    """
    Search for available flights between two airports.

    Args:
        origin:      3-letter IATA code for departure airport  (e.g. "LHR")
        destination: 3-letter IATA code for arrival airport    (e.g. "OPO")
        sort_by:     "price" | "departure"  (default "price")

    Returns:
        {"flights": [...], "route": "...", "currency": "EUR"}
    """
    # --- validate inputs (safety) ---
    origin      = _require_str(origin,      "origin").upper()
    destination = _require_str(destination, "destination").upper()
    route       = f"{origin}-{destination}"

    if not _ROUTE_RE.match(route):
        return {"error": f"Invalid route format: '{route}'. Expected 'AAA-BBB'."}

    allowed_sorts = {"price", "departure"}
    if sort_by not in allowed_sorts:
        return {"error": f"'sort_by' must be one of {allowed_sorts}, got '{sort_by}'."}

    # --- look up data ---
    flights = FLIGHTS.get(route)
    if not flights:
        return {"error": f"No flights found for route {route}."}

    key_fn = (lambda f: f["price_eur"]) if sort_by == "price" else (lambda f: f["departure"])
    sorted_flights = sorted(flights, key=key_fn)

    return {"route": route, "currency": "EUR", "flights": sorted_flights}


# ---------------------------------------------------------------------------
# Tool 2: search_hotels
# ---------------------------------------------------------------------------

def search_hotels(city: str, nights: int, max_price_per_night: float | None = None) -> dict:
    """
    Search for hotels in a city.

    Args:
        city:                 City name (e.g. "porto")
        nights:               Number of nights (must be ≥ 1)
        max_price_per_night:  Optional upper limit on nightly rate in EUR

    Returns:
        {"hotels": [...], "city": "...", "nights": N, "currency": "EUR"}
    """
    # --- validate inputs (safety) ---
    city   = _require_str(city, "city").lower()
    nights = _require_positive_int(nights, "nights")

    if max_price_per_night is not None:
        max_price_per_night = _require_positive_number(max_price_per_night, "max_price_per_night")

    # --- look up data ---
    hotels = HOTELS.get(city)
    if not hotels:
        return {"error": f"No hotel data for city '{city}'."}

    if max_price_per_night is not None:
        hotels = [h for h in hotels if h["price_per_night_eur"] <= max_price_per_night]

    enriched = []
    for h in hotels:
        enriched.append({
            **h,
            "total_eur": h["price_per_night_eur"] * nights,
            "nights":    nights,
        })

    enriched.sort(key=lambda h: h["price_per_night_eur"])
    return {"city": city, "nights": nights, "currency": "EUR", "hotels": enriched}


# ---------------------------------------------------------------------------
# Tool 3: calculate
# ---------------------------------------------------------------------------

def calculate(expression: str) -> dict:
    """
    Evaluate a simple arithmetic expression and return the result.

    Args:
        expression: A string like "89 + 61 + 72 * 3"  (only + - * / ( ) and numbers)

    Returns:
        {"expression": "...", "result": <number>}
    """
    # --- validate inputs (safety) ---
    expr = _require_str(expression, "expression")

    # Allow only digits, spaces, and basic arithmetic operators/parentheses.
    # This prevents code injection through the expression field.
    if not re.match(r"^[\d\s\+\-\*\/\.\(\)]+$", expr):
        return {"error": f"Expression contains disallowed characters: '{expr}'. "
                         "Only digits and + - * / . ( ) are permitted."}

    if len(expr) > 200:
        return {"error": "Expression is too long (max 200 characters)."}

    try:
        result = eval(expr, {"__builtins__": {}}, {})  # no builtins — safe eval
        return {"expression": expr, "result": round(float(result), 2)}
    except Exception as e:
        return {"error": f"Could not evaluate '{expr}': {e}"}


# ---------------------------------------------------------------------------
# Registry consumed by the agent loop
# ---------------------------------------------------------------------------

TOOL_IMPLEMENTATIONS = {
    "search_flights": search_flights,
    "search_hotels":  search_hotels,
    "calculate":      calculate,
}

TOOL_SCHEMAS = [
    {
        "name":        "search_flights",
        "description": (
            "Search for available flights on a route sorted by price or departure time. "
            "Returns a list of flights with airline, times, and price in EUR."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "origin":      {"type": "string", "description": "3-letter IATA departure airport code, e.g. LHR"},
                "destination": {"type": "string", "description": "3-letter IATA arrival airport code, e.g. OPO"},
                "sort_by":     {"type": "string", "description": "Sort order: 'price' or 'departure'", "enum": ["price", "departure"]},
            },
            "required": ["origin", "destination"],
        },
    },
    {
        "name":        "search_hotels",
        "description": (
            "Search for hotels in a city for a given number of nights. "
            "Returns a list of hotels with nightly rate and total cost in EUR. "
            "Optionally filter by max price per night."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "city":                 {"type": "string",  "description": "City name, e.g. 'porto'"},
                "nights":               {"type": "integer", "description": "Number of nights (≥ 1)"},
                "max_price_per_night":  {"type": "number",  "description": "Optional max nightly rate in EUR"},
            },
            "required": ["city", "nights"],
        },
    },
    {
        "name":        "calculate",
        "description": (
            "Evaluate a simple arithmetic expression (+, -, *, /) and return the numeric result. "
            "Use this to sum up flight + hotel costs, compute per-person totals, etc."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "Arithmetic expression, e.g. '89 + 94 + 72 * 3'"},
            },
            "required": ["expression"],
        },
    },
]
