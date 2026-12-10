"""Provision an isolated synthetic database and credentials for browser QA."""

import json
import os
import sys
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from sqlalchemy import make_url
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.db import build_engine
from app.core.settings import Settings
from app.engine.provision import provision_organiser, provision_team, start_event
from app.schemas.policy import EventPolicy
from app.services.content import load_pack

DEFAULT_DB_URL = (
    "postgresql+psycopg://reality:local-only@127.0.0.1:55432/reality_browser_qa"
)


def ensure_clean_database(database_url: str) -> None:
    url = make_url(database_url)
    db_name = url.database
    if not db_name or not db_name.endswith("_qa"):
        raise ValueError(f"QA database name must end in '_qa', got {db_name!r}")
    admin_url = url.set(drivername="postgresql", database="postgres").render_as_string(
        hide_password=False
    )
    with psycopg.connect(admin_url, autocommit=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (db_name,)
        ).fetchone()
        if not exists:
            conn.execute(f'CREATE DATABASE "{db_name}"')
    target_url = url.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(target_url, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS public CASCADE")
        conn.execute("CREATE SCHEMA public")


def write_secret(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


def main() -> None:
    backend_dir = Path(__file__).resolve().parents[1] / "backend"
    os.chdir(backend_dir)

    db_url = os.environ.get("DATABASE_URL") or DEFAULT_DB_URL
    event_slug = os.environ.get("EVENT_SLUG") or "browser-qa"
    pack_dir = Path(os.environ.get("PRIVATE_DATA_DIR") or "fixtures/qa_pack")
    policy_path = Path(os.environ.get("QA_POLICY_FILE") or "fixtures/qa_policy.json")
    creds_dir = Path(os.environ.get("QA_CREDENTIALS_DIR") or "private/qa-creds")

    ensure_clean_database(db_url)
    os.environ["DATABASE_URL"] = db_url
    command.upgrade(Config("alembic.ini"), "head")

    settings = Settings(
        _env_file=None,
        app_env="development",
        database_url=db_url,
        private_data_dir=pack_dir,
        event_slug=event_slug,
        enable_synthetic=False,
        enable_partial_rehearsal=False,
    )
    pack = load_pack(pack_dir, synthetic=False, partial_rehearsal=False)
    policy = EventPolicy.model_validate_json(policy_path.read_bytes())

    engine = build_engine(settings)
    try:
        with Session(engine) as db, db.begin():
            event = start_event(db, event_slug, policy, pack)
            creds: dict[str, object] = {"event_slug": event_slug}

            for key, username, role in (
                ("organiser", "qa-organiser", "organiser"),
                ("organiser_alt", "qa-organiser-alt", "organiser"),
                ("organiser_ops", "qa-organiser-ops", "organiser"),
                ("projector", "qa-projector", "projector"),
            ):
                account, password = provision_organiser(db, event, username, role)
                creds[key] = {"username": account.username, "password": password}

            participants = {}
            for key, name, set_id in (
                ("lobby", "QA Lobby Investigator", "A"),
                ("r12_a", "QA Alpha Investigator", "A"),
                ("r12_b", "QA Beta Investigator", "B"),
                ("r34_recovery", "QA R34 Recovery Investigator", "B"),
                ("recovery", "QA Recovery Investigator", "C"),
                ("sessions", "QA Session Investigator", "A"),
                ("network", "QA Network Investigator", "B"),
                ("admin_ops", "QA Managed Investigator", "A"),
                ("board_live", "QA Standings Investigator", "C"),
                ("viewports", "QA Viewport Investigator", "A"),
            ):
                team, code = provision_team(db, event, name, set_id)
                participants[key] = {
                    "team_id": str(team.id),
                    "display_name": team.display_name,
                    "set_id": set_id,
                    "code": code,
                }
            creds["participants"] = participants
    finally:
        engine.dispose()

    write_secret(creds_dir / "qa-credentials.json", creds)


if __name__ == "__main__":
    main()
