"""
tests.py — Unit tests for tools and safety mitigations.
Run: python tests.py
"""

import json
import sys
import traceback
from tools import TOOL_IMPLEMENTATIONS

search_flights = TOOL_IMPLEMENTATIONS["search_flights"]
search_hotels  = TOOL_IMPLEMENTATIONS["search_hotels"]
calculate      = TOOL_IMPLEMENTATIONS["calculate"]

passed = 0
failed = 0

def check(label, condition, detail=""):
    global passed, failed
    if condition:
        print(f"  ✅ PASS  {label}")
        passed += 1
    else:
        print(f"  ❌ FAIL  {label}" + (f"  ({detail})" if detail else ""))
        failed += 1

def raises(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
        return False
    except (ValueError, TypeError):
        return True

# ---------------------------------------------------------------------------
print("\n── search_flights ──────────────────────────────────")

r = search_flights("LHR", "OPO")
check("returns flights list",        isinstance(r.get("flights"), list))
check("flights sorted by price",     r["flights"][0]["price_eur"] <= r["flights"][-1]["price_eur"])
check("includes cheapest Ryanair",   r["flights"][0]["flight_id"] == "FR8821")

r2 = search_flights("LHR", "OPO", sort_by="departure")
check("sort_by=departure works",     r2["flights"][0]["departure"] <= r2["flights"][-1]["departure"])

r3 = search_flights("LHR", "XXX")
check("unknown route returns error", "error" in r3)

# Safety
r4 = search_flights("LHR; DROP TABLE", "OPO")
check("SQL injection in origin blocked",  "error" in r4)

r5 = search_flights("LHR", "OPO", sort_by="rm -rf /")
check("bad sort_by blocked",              "error" in r5)


check("empty origin blocked", raises(search_flights, "", "OPO"))

# ---------------------------------------------------------------------------
print("\n── search_hotels ───────────────────────────────────")

r = search_hotels("porto", 3)
check("returns hotels list",         isinstance(r.get("hotels"), list))
check("total_eur = nights * nightly",r["hotels"][0]["total_eur"] == r["hotels"][0]["price_per_night_eur"] * 3)
check("sorted by price",             r["hotels"][0]["price_per_night_eur"] <= r["hotels"][-1]["price_per_night_eur"])

r2 = search_hotels("porto", 3, max_price_per_night=50)
check("max_price filter works",      all(h["price_per_night_eur"] <= 50 for h in r2["hotels"]))

r3 = search_hotels("atlantis", 3)
check("unknown city returns error",  "error" in r3)

# Safety
check("zero nights blocked",   raises(search_hotels, "porto", 0))
check("negative nights blocked",raises(search_hotels, "porto", -1))
check("negative max price blocked", raises(search_hotels, "porto", 3, max_price_per_night=-10))

# ---------------------------------------------------------------------------
print("\n── calculate ───────────────────────────────────────")

r = calculate("54 + 61 + 72 * 3")
check("basic expression correct",    r["result"] == 331.0)

r2 = calculate("(100 + 200) * 2")
check("parentheses work",            r2["result"] == 600.0)

r3 = calculate("99.5 + 0.5")
check("decimals work",               r3["result"] == 100.0)

# Safety — code injection attempts
injections = [
    "__import__('os').system('id')",
    "open('/etc/passwd').read()",
    "exec('import os')",
    "1 + 1; import sys",
    "eval('1+1')",
]
for expr in injections:
    r = calculate(expr)
    check(f"injection blocked: {expr[:40]}", "error" in r)

# Empty expression

check("blank expression blocked", raises(calculate, "   "))

# ---------------------------------------------------------------------------
print(f"\n{'='*50}")
print(f"Results: {passed} passed, {failed} failed")
if failed:
    sys.exit(1)
