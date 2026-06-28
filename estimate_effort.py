"""
Tool: estimate_effort
---------------------
Returns a realistic study-hours estimate for a single topic,
based on its difficulty level and an optional self-assessed
prior knowledge score (0–10).

The formula is intentionally simple so the agent can verify it:
    base_hours (by difficulty) × knowledge_factor
"""

from typing import Any

# Base study hours by difficulty label
_BASE_HOURS: dict[str, float] = {
    "easy": 2.0,
    "medium": 4.0,
    "hard": 7.0,
}

# Allowed difficulty values — used for input validation
_VALID_DIFFICULTIES = set(_BASE_HOURS.keys())

# Allowed topic IDs (prefix check) — rough guard against injected garbage
_VALID_ID_PREFIXES = ("ml_", "py_", "ds_")


def estimate_effort(
    topic_id: str,
    topic_name: str,
    difficulty: str,
    prior_knowledge: int = 5,
) -> dict[str, Any]:
    """
    Estimate study hours needed for one topic.

    Args:
        topic_id:        The topic's ID string (e.g. 'ml_03').
        topic_name:      Human-readable topic name (used in output only).
        difficulty:      'easy', 'medium', or 'hard'.
        prior_knowledge: Self-assessed familiarity 0 (none) – 10 (expert).
                         Defaults to 5 (average).

    Returns:
        A dict with:
          - topic_id, topic_name
          - difficulty
          - base_hours: raw hours before knowledge adjustment
          - adjusted_hours: final recommendation
          - note: short human-readable explanation
        OR an error dict on bad inputs.
    """

    # ── INPUT VALIDATION (Safety Mitigation) ───────────────────────────────
    # All three of these checks run BEFORE any computation.
    # They defend against a prompt-injection scenario where a compromised
    # tool result or a malicious user message passes bogus values that could
    # cause the agent to produce a wildly wrong plan (e.g. difficulty="easy"
    # for every topic, or a negative prior_knowledge crashing the formula).
    # ───────────────────────────────────────────────────────────────────────

    # 1. Validate topic_id prefix
    topic_id_clean = str(topic_id).strip()
    if not any(topic_id_clean.startswith(p) for p in _VALID_ID_PREFIXES):
        return {
            "error": True,
            "message": (
                f"Invalid topic_id '{topic_id}'. "
                f"Expected prefix in {_VALID_ID_PREFIXES}."
            ),
        }

    # 2. Validate difficulty
    difficulty_clean = str(difficulty).strip().lower()
    if difficulty_clean not in _VALID_DIFFICULTIES:
        return {
            "error": True,
            "message": (
                f"Invalid difficulty '{difficulty}'. "
                f"Must be one of: {sorted(_VALID_DIFFICULTIES)}."
            ),
        }

    # 3. Validate prior_knowledge range
    try:
        pk = int(prior_knowledge)
    except (TypeError, ValueError):
        pk = 5  # safe default if unparseable

    pk = max(0, min(10, pk))  # clamp to [0, 10] — never crash on bad input

    # ── CALCULATION ─────────────────────────────────────────────────────────
    base = _BASE_HOURS[difficulty_clean]

    # Knowledge factor: 1.0 at pk=0 (no prior knowledge, full hours needed),
    # down to 0.2 at pk=10 (expert, only 20% of base hours needed).
    knowledge_factor = 1.0 - (pk / 10) * 0.8

    adjusted = round(base * knowledge_factor, 1)

    note = (
        f"Base {base}h for {difficulty_clean} topic; "
        f"prior knowledge {pk}/10 → ×{round(knowledge_factor, 2)} factor."
    )

    return {
        "error": False,
        "topic_id": topic_id_clean,
        "topic_name": str(topic_name).strip(),
        "difficulty": difficulty_clean,
        "base_hours": base,
        "adjusted_hours": adjusted,
        "note": note,
    }
