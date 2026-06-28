"""Structured schemas for final agent output."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class StudyPlanItem(BaseModel):
    day: int = Field(ge=1, le=60)
    topic: str = Field(min_length=1)
    hours: int = Field(ge=0)


class StudyPlan(BaseModel):
    subject: str = Field(min_length=1)
    days: int = Field(ge=1, le=60)
    total_hours: int = Field(ge=0)
    study_plan: list[StudyPlanItem]

    @field_validator("study_plan")
    @classmethod
    def require_plan_items(cls, value: list[StudyPlanItem]) -> list[StudyPlanItem]:
        if not value:
            raise ValueError("study_plan must not be empty.")
        return value
