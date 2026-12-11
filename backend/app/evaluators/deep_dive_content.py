"""Validation for the proposed private Deep Dive release, without projections."""

from collections import Counter
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.evaluators.deep_dive_rules import RARITY_POINTS, normalize_answer

Nonempty = Annotated[str, Field(min_length=1, max_length=500)]


class PublicQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_id: Nonempty
    title: Nonempty
    prompt: Nonempty
    scope: Nonempty
    eligibility_cutoff: date | None
    cutoff_rule: str | None
    response_window_seconds: Literal[20, 60]
    response_limit: Literal[1]


class CanonicalAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    canonical_id: Nonempty
    canonical_name: Nonempty
    raw_tier: Literal[1, 3, 6, 10, 15]
    aliases: list[Nonempty]
    normalization_notes: str | None = None


class PrivateQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_id: Nonempty
    canonical_answers: list[CanonicalAnswer] = Field(min_length=25, max_length=25)

    @model_validator(mode="after")
    def validate_bank(self):
        if Counter(
            answer.raw_tier for answer in self.canonical_answers
        ) != dict.fromkeys(RARITY_POINTS, 5):
            raise ValueError("Each rarity tier requires five canonical answers")
        if len({answer.canonical_id for answer in self.canonical_answers}) != 25:
            raise ValueError("Canonical IDs must be unique within a question")
        if any(
            not normalize_answer(answer.canonical_name)
            for answer in self.canonical_answers
        ):
            raise ValueError("Canonical names must contain meaningful characters")
        return self


class PublicBank(BaseModel):
    model_config = ConfigDict(extra="ignore")
    questions: list[PublicQuestion] = Field(min_length=4, max_length=4)


class PrivateBank(BaseModel):
    model_config = ConfigDict(extra="ignore")
    questions: list[PrivateQuestion] = Field(min_length=4, max_length=4)


def validate_banks(public: dict, private: dict, set_id: str) -> None:
    """Check exact set IDs and alignment; no private values are returned."""
    if set_id not in {"A", "B", "C"}:
        raise ValueError("Unknown set")
    pub = PublicBank.model_validate(public)
    priv = PrivateBank.model_validate(private)
    expected = [f"{set_id}{index}" for index in range(1, 5)]
    if [item.question_id for item in pub.questions] != expected:
        raise ValueError("Public questions must appear in set order")
    if [item.question_id for item in priv.questions] != expected:
        raise ValueError("Private questions must match public question order")
