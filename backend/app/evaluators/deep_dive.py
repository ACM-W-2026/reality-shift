"""Timed, assigned-set Deep Dive questions."""

from typing import Annotated

from pydantic import StringConstraints

from app.engine.evaluator import Evaluation, Projection, ReviewReferral, Step
from app.evaluators.deep_dive_content import PrivateBank, PublicBank, validate_banks
from app.evaluators.deep_dive_rules import (
    RARITY_POINTS,
    depth_label,
    match_answer,
    normalize_answer,
    round_score,
)
from app.schemas.game import Input
from app.schemas.operations import Tier

RARITIES = dict(
    zip(
        RARITY_POINTS,
        ("Common", "Uncommon", "Rare", "Deep Cut", "One in a krillion"),
        strict=True,
    )
)


class Response(Input):
    answer: Annotated[str, StringConstraints(strip_whitespace=True, max_length=250)]


class DeepDive:
    fixed_steps = True

    def validate_content(self, public, private):
        bank = PublicBank.model_validate(public)
        validate_banks(public, private, bank.questions[0].question_id[0])

    def start(self, context):
        question = PublicBank.model_validate(context.public).questions[0]
        if question.question_id != f"{context.set_id}1":
            raise ValueError("Deep Dive set mismatch")
        return Step(
            "question-1", {"depth": 0, "used": []}, question.response_window_seconds
        )

    def hint_unlocked(self, context, index):
        return False

    def project(self, context, step_id):
        index = int(step_id.rsplit("-", 1)[1])
        question = PublicBank.model_validate(context.public).questions[index - 1]
        depth = context.step_state.get("depth", 0) + context.review_depth
        return Projection(
            question.prompt,
            {
                **question.model_dump(mode="json"),
                "index": index,
                "depth": depth,
                "depth_label": depth_label(depth),
                "previous": context.step_state.get("previous"),
            },
        )

    def answer_model(self, step_id):
        return Response

    def on_step_timeout(self, context, step_id):
        return self.advance(context, step_id, "", skipped="Time expired")

    def evaluate(self, context, step_id, answer):
        return self.advance(context, step_id, answer.answer, skipped="Skipped")

    def advance(self, context, step_id, answer, *, skipped):
        index = int(step_id.rsplit("-", 1)[1])
        bank = PrivateBank.model_validate(context.private)
        entries = bank.questions[index - 1].canonical_answers
        key = match_answer(
            answer, {item.canonical_name: item.aliases for item in entries}
        )
        entry = next((item for item in entries if item.canonical_name == key), None)
        used = list(context.step_state["used"])
        credit = 0
        referral = None
        if not normalize_answer(answer):
            message = skipped
        elif (
            entry and entry.canonical_id in used
        ) or f"text:{normalize_answer(answer)}" in used:
            message = "Already counted"
        elif entry:
            credit = entry.raw_tier
            used.extend([entry.canonical_id, f"text:{normalize_answer(answer)}"])
            message = RARITIES[credit]
        else:
            credit = 2
            used.append(f"text:{normalize_answer(answer)}")
            message = "Unlisted · pending review"
            referral = ReviewReferral(
                f"review:{step_id}",
                {
                    str(raw): Tier(points=max(1, round_score(raw)), depth=raw)
                    for raw in RARITY_POINTS
                },
            )
        depth = context.step_state["depth"] + credit
        feedback = {"message": message, "raw_credit": credit}
        fixed_depth = context.step_state.get("fixed_depth", 0) + (
            credit if entry else 0
        )
        state = {
            "depth": depth,
            "fixed_depth": fixed_depth,
            "used": used,
            "previous": feedback,
        }
        if index == 4:
            return Evaluation(
                "pass", feedback, solved=True, state=state, review=referral
            )
        return Evaluation(
            "pass",
            feedback,
            next_step=Step(
                f"question-{index + 1}",
                state,
                PublicBank.model_validate(context.public)
                .questions[index]
                .response_window_seconds,
            ),
            review=referral,
        )

    def score_from_depth(self, depth, state, scoring):
        raw = (
            state.get("fixed_depth", 0)
            if scoring.unlisted == "exclude_from_score"
            else depth
        )
        if scoring.rounding == "half_up":
            return round_score(raw)
        quotient, remainder = divmod(9 * raw, 20)
        return min(
            18,
            quotient + int(remainder > 10 or (remainder == 10 and quotient % 2 == 1)),
        )

    def recover_state(self, context, handoff, *, timed_out):
        return {
            **handoff,
            "depth": context.step_state.get("depth", 0),
            "fixed_depth": context.step_state.get("fixed_depth", 0),
        }


evaluator = DeepDive()
