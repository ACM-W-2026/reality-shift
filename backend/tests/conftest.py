import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import build_engine
from app.core.settings import Settings
from app.engine.policies import REHEARSAL_POLICY
from app.engine.provision import provision_organiser, provision_team, start_event
from app.main import create_app
from app.models import Event
from app.services.content import load_pack


@pytest.fixture(scope="session")
def database():
    url = os.environ.get("TEST_DATABASE_URL") or dotenv_values(".env.test").get(
        "TEST_DATABASE_URL"
    )
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a dedicated PostgreSQL test database")
    settings = Settings(_env_file=None, database_url=url)
    if not settings.sqlalchemy_url.database.endswith("_test"):
        pytest.fail("The dedicated test database name must end in _test")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", url)
        command.upgrade(Config("alembic.ini"), "head")
    engine = build_engine(settings)
    yield url, engine
    engine.dispose()


@pytest.fixture
def event_factory(database):
    url, engine = database

    def create(policy=REHEARSAL_POLICY, *, opened=True, **options):
        settings = Settings(
            _env_file=None,
            database_url=url,
            app_env="test",
            event_slug=f"test-{uuid4().hex}",
            enable_synthetic=True,
            **options,
        )
        pack = load_pack(Path("private"), synthetic=True)
        with Session(engine) as db, db.begin():
            event = start_event(db, settings.event_slug, policy, pack)
            if opened:
                event.opened_at = event.started_at
        return settings, engine

    return create


@pytest.fixture
def game_event(event_factory):
    return event_factory()


@pytest.fixture
def provision(game_event):
    settings, engine = game_event

    def create(set_id="A", role="team"):
        with Session(engine) as db, db.begin():
            event = db.scalar(select(Event).where(Event.slug == settings.event_slug))
            if role == "team":
                actor, code = provision_team(
                    db, event, "Test " + uuid4().hex[:6], set_id
                )
                return str(actor.id), {"code": code}
            actor, password = provision_organiser(
                db, event, "ops-" + uuid4().hex[:6], role
            )
            return str(actor.id), {"username": actor.username, "password": password}

    return create


@pytest.fixture
def client(game_event):
    with TestClient(create_app(game_event[0])) as test_client:
        yield test_client


@pytest.fixture
def login(client):
    def authenticate(data, role="team"):
        result = client.post(f"/api/v1/auth/{role}", json=data)
        assert result.status_code == 200, result.text
        assert result.headers["cache-control"] == "private, no-store"
        return {"Authorization": "Bearer " + result.json()["access_token"]}

    return authenticate


@pytest.fixture
def command_body():
    def build(revision, **fields):
        return {"request_id": str(uuid4()), "expected_revision": revision, **fields}

    return build
