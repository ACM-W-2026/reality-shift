"""Change the pack pin for one frozen, pristine event. Reverse the pins to roll back."""

import argparse
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import build_engine
from app.core.settings import Settings
from app.engine.catalog import ROUNDS
from app.models import (
    AssetUnlock,
    Attempt,
    ComponentAward,
    DeepDiveReview,
    Event,
    EvidenceUnlock,
    HintUse,
    IdempotencyRecord,
    NarrativeDecision,
    Progress,
    Recovery,
    Team,
)


def repin_event(db, slug, expected, replacement):
    if expected == replacement or not all(
        re.fullmatch(r"[0-9a-f]{64}", pin) for pin in (expected, replacement)
    ):
        raise ValueError("Supply two distinct SHA-256 fingerprints")
    event = db.scalar(select(Event).where(Event.slug == slug).with_for_update())
    if event is None or event.pack_fingerprint != expected:
        raise ValueError("Event or expected fingerprint does not match")
    if not event.submissions_frozen or event.finalized_at is not None:
        raise ValueError("Event must be frozen and unfinalized")

    teams = select(Team.id).where(Team.event_id == event.id)
    for team in db.scalars(select(Team).where(Team.event_id == event.id)):
        if team.round_number != 1 or any(
            value is not None
            for value in (
                team.started_at,
                team.completed_at,
                team.round_deadline,
                team.paused_remaining_ms,
                team.paused_step_ms,
            )
        ):
            raise ValueError("Participants have gameplay state")
    first = ROUNDS["r1"][0].id
    for row in db.scalars(select(Progress).where(Progress.team_id.in_(teams))):
        if (
            row.status != ("available" if row.puzzle_id == first else "locked")
            or row.attempts
            or row.points
            or row.step_state
            or row.step_id is not None
            or row.step_deadline is not None
        ):
            raise ValueError("Participants have puzzle progress")
    for model in (
        Attempt,
        ComponentAward,
        HintUse,
        Recovery,
        EvidenceUnlock,
        AssetUnlock,
        NarrativeDecision,
        IdempotencyRecord,
        DeepDiveReview,
    ):
        query = select(model.team_id).where(model.team_id.in_(teams))
        if model is DeepDiveReview:
            query = query.where(DeepDiveReview.current_run.is_(True))
        if db.scalar(query.limit(1)) is not None:
            raise ValueError("Participants have " + model.__tablename__)
    event.pack_fingerprint = replacement


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", required=True)
    parser.add_argument("--expected", required=True)
    parser.add_argument("--replacement", required=True)
    args = parser.parse_args()
    settings = Settings()
    if settings.event_slug != args.event:
        parser.error("Explicit event must match EVENT_SLUG")
    engine = build_engine(settings)
    try:
        with Session(engine) as db, db.begin():
            repin_event(db, args.event, args.expected, args.replacement)
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    finally:
        engine.dispose()
    print("Event fingerprint updated")


if __name__ == "__main__":
    main()
