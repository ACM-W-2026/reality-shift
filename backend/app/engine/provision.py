"""Local and deployment provisioning. Secrets are written to an exclusive 0600 file."""

import argparse
import json
import os
import secrets
from collections import Counter
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import build_engine
from app.core.settings import Settings
from app.engine.catalog import PUZZLES, ROUND_IDS, ROUNDS, SET_IDS
from app.engine.policies import REHEARSAL_POLICY
from app.models import AuditEvent, Event, Organiser, PolicyVersion, Progress, Team
from app.schemas.policy import EventPolicy, validate_policy
from app.services.content import load_pack
from app.services.sessions import now_utc, password_hash, token_hash


def start_event(db, slug, policy, pack):
    validate_policy(policy, pack)
    event = Event(
        id=uuid4(),
        slug=slug,
        policy_version=policy.version,
        pack_fingerprint=pack.fingerprint,
        synthetic=pack.synthetic,
        started_at=now_utc(),
    )
    db.add(
        PolicyVersion(
            event_id=event.id,
            version=policy.version,
            definition=policy.model_dump(mode="json"),
        )
    )
    db.flush()
    db.add(event)
    db.flush()
    db.add(
        AuditEvent(
            event_id=event.id, kind="event_started", occurred_at=event.started_at
        )
    )
    return event


def assignment_counts(db, event):
    return Counter(db.scalars(select(Team.set_id).where(Team.event_id == event.id)))


def balanced_set(counts):
    return min(SET_IDS, key=counts.__getitem__)


def new_access_code():
    code = secrets.token_urlsafe(32)
    while code.startswith("-"):
        code = secrets.token_urlsafe(32)
    return code


def provision_team(db, event, display_name, set_id):
    if set_id not in SET_IDS or not 1 <= len(display_name.strip()) <= 100:
        raise ValueError("Invalid participant definition")
    code = new_access_code()
    team = Team(
        event_id=event.id,
        display_name=display_name.strip(),
        set_id=set_id,
        code_hash=token_hash(code),
    )
    db.add(team)
    db.flush()
    first = ROUNDS[ROUND_IDS[0]][0].id
    db.add_all(
        Progress(
            team_id=team.id,
            puzzle_id=puzzle,
            status="available" if puzzle == first else "locked",
        )
        for puzzle in PUZZLES
    )
    db.add(
        AuditEvent(
            event_id=event.id,
            team_id=team.id,
            kind="team_provisioned",
            details={"set_id": set_id},
            occurred_at=now_utc(),
        )
    )
    return team, code


def provision_organiser(db, event, username, role):
    if not 1 <= len(username.strip()) <= 128 or role not in {"organiser", "projector"}:
        raise ValueError("Invalid organiser definition")
    password = secrets.token_urlsafe(32)
    account = Organiser(
        event_id=event.id,
        username=username.strip(),
        role=role,
        password_hash=password_hash(password),
    )
    db.add(account)
    db.flush()
    db.add(
        AuditEvent(
            event_id=event.id,
            kind="organiser_provisioned",
            actor_id=account.id,
            details={"role": role},
            occurred_at=now_utc(),
        )
    )
    return account, password


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    start = commands.add_parser("start")
    start.add_argument(
        "--policy",
        type=Path,
        help="Complete approved EventPolicy JSON; required for live events",
    )
    team = commands.add_parser("participant", aliases=["team"])
    team.add_argument("--name", required=True)
    team.add_argument("--set", choices=SET_IDS)
    team.add_argument("--out", type=Path, required=True)
    organiser = commands.add_parser("organiser")
    organiser.add_argument("--username", required=True)
    organiser.add_argument(
        "--role", choices=("organiser", "projector"), default="organiser"
    )
    organiser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    settings = Settings()
    if not settings.event_slug or not settings.database_url:
        parser.error("EVENT_SLUG and DATABASE_URL are required")
    if args.action == "start" and not args.policy and not settings.enable_synthetic:
        parser.error("Provide an explicit approved event policy")

    if args.action != "start":
        args.out = args.out.resolve()
        checkout = Path(__file__).resolve().parents[3]
        if (
            args.out.is_relative_to(checkout)
            and "private" not in args.out.relative_to(checkout).parts[:-1]
        ):
            parser.error(
                "Write credentials outside the checkout or into an ignored private/ directory"
            )

    engine = build_engine(settings)
    created = None
    try:
        pack = load_pack(
            settings.private_data_dir,
            synthetic=settings.enable_synthetic,
            partial_rehearsal=settings.enable_partial_rehearsal,
        )
        with Session(engine) as db, db.begin():
            if args.action == "start":
                policy = (
                    EventPolicy.model_validate_json(args.policy.read_bytes())
                    if args.policy
                    else REHEARSAL_POLICY
                )
                start_event(db, settings.event_slug, policy, pack)
            else:
                event = db.scalar(
                    select(Event)
                    .where(Event.slug == settings.event_slug)
                    .with_for_update()
                )
                if (
                    event is None
                    or event.pack_fingerprint != pack.fingerprint
                    or event.synthetic != pack.synthetic
                ):
                    raise ValueError("Event unavailable")
                if args.action in {"participant", "team"}:
                    set_id = args.set or balanced_set(assignment_counts(db, event))
                    actor, secret = provision_team(db, event, args.name, set_id)
                    output = {
                        "team_id": str(actor.id),
                        "code": secret,
                        "set_id": set_id,
                    }
                else:
                    actor, secret = provision_organiser(
                        db, event, args.username, args.role
                    )
                    output = {"username": actor.username, "password": secret}
                fd = os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                created = args.out
                with os.fdopen(fd, "w", encoding="utf8") as file:
                    json.dump(output, file)
                    file.write("\n")
                    file.flush()
                    os.fsync(file.fileno())
    except Exception:  # noqa: BLE001 - credentials and private data must stay out of logs
        if created is not None:
            created.unlink(missing_ok=True)
        parser.exit(
            1,
            "Provisioning failed. Check the event, policy, pack and unused output path.\n",
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    run()
