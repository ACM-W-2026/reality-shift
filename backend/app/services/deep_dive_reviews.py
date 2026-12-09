"""Transaction-local adapter from evaluator referrals to the review queue."""

import re
from uuid import uuid4

from sqlalchemy import func, select

from app.models import DeepDiveReview
from app.schemas.operations import Tier


def reviewed_depth(db, team_id):
    return db.scalar(
        select(func.coalesce(func.sum(DeepDiveReview.depth_delta), 0)).where(
            DeepDiveReview.team_id == team_id, DeepDiveReview.current_run.is_(True)
        )
    )


def record_referral(investigation, row, body, evaluator, result):
    referral = result.review
    if referral is None:
        return
    if (
        row.puzzle_id != "deep-dive"
        or not re.fullmatch(r"review:[A-Za-z0-9_-]{1,73}", referral.component_id)
        or not 1 <= len(referral.tiers) <= 12
        or any(not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", key) for key in referral.tiers)
        or not (result.next_step or result.solved)
        or referral.component_id in result.components
    ):
        raise ValueError("Invalid review referral")
    projection = evaluator.project(investigation.context(row), row.step_id)
    investigation.db.add(
        DeepDiveReview(
            id=uuid4(),
            event_id=investigation.event.id,
            team_id=investigation.team.id,
            step_id=row.step_id,
            component_id=referral.component_id,
            question={
                "instructions": projection.instructions,
                "payload": projection.payload,
            },
            answer=body.answer,
            tiers={
                key: Tier.model_validate(value).model_dump()
                for key, value in referral.tiers.items()
            },
            submitted_at=investigation.now,
        )
    )
