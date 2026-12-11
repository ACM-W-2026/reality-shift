from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine.repin_event import repin_event
from app.models import Event, Team


def test_repin_and_rollback(game_event, provision, client, login):
    settings, engine = game_event
    team_id, credentials = provision("B")
    login(credentials)
    new = "a" * 64

    def event_for(db):
        return db.scalar(select(Event).where(Event.slug == settings.event_slug))

    with Session(engine) as db, db.begin():
        event = event_for(db)
        old = event.pack_fingerprint
        team = db.get(Team, UUID(team_id))
        credential_hash = team.code_hash
        with pytest.raises(ValueError, match="frozen"):
            repin_event(db, event.slug, old, new)
        event.submissions_frozen = True
        team.started_at = event.started_at
        with pytest.raises(ValueError, match="gameplay"):
            repin_event(db, event.slug, old, new)
        team.started_at = None
        repin_event(db, event.slug, old, new)

    with Session(engine) as db, db.begin():
        event = event_for(db)
        assert event.pack_fingerprint == new
        team = db.get(Team, UUID(team_id))
        assert (team.code_hash, team.set_id) == (credential_hash, "B")
        with pytest.raises(ValueError, match="does not match"):
            repin_event(db, event.slug, old, new)
        repin_event(db, event.slug, new, old)

    with Session(engine) as db:
        assert event_for(db).pack_fingerprint == old
    login(credentials)
