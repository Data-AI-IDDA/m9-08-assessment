"""Calculation-only tool for totaling study hours."""

from __future__ import annotations

from typing import Any


def calculate_hours(arguments: dict[str, Any], context: dict[str, Any]) -> dict[str, int]:
    return {"total_hours": sum(arguments["hours"])}
