"""Organiser projections and locked, audited competition commands."""

from collections import Counter, defaultdict
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import delete, func, or_, select, update

from app.api.game import digest_for, publish
from app.engine.catalog import CHOICES, ROUND_IDS, ROUNDS
from app.engine.errors import conflict, missing
from app.engine.gameplay import TERMINAL, Investigation
from app.engine.provision import (
    assignment_counts,
    balanced_set,
    new_access_code,
    provision_team,
)
from app.models import (
    AssetUnlock,
    Attempt,
    AuditEvent,
    BearerSession,
    ComponentAward,
    DeepDiveReview,
    Event,
    EvidenceUnlock,
    HintUse,
    IdempotencyRecord,
    NarrativeDecision,
    OrganiserRequest,
    Progress,
    Recovery,
    Team,
)
from app.schemas.game import Timer
from app.schemas.operations import (
    Activity,
    Credential,
    OrganiserResult,
    OrganiserState,
    ReviewView,
    TeamMonitor,
)
from app.services.rankings import milliseconds, policy_definition, visibility
from app.services.sessions import (
    current_event,
    identity,
    now_utc,
    open_db,
    revoke_actor,
    token_hash,
)


def phase(team):
    if team.completed_at:
        return "completed"
    return "active" if team.started_at else "registered"


def timer(team, deadline, now):
    paused = [
        value
        for value in (team.paused_remaining_ms, team.paused_step_ms)
        if value is not None
    ]
    if paused:
        return Timer(status="paused", deadline_at=None, paused_remaining_ms=min(paused))
    return Timer(
        status=("expired" if deadline <= now else "running") if deadline else "idle",
        deadline_at=deadline,
        paused_remaining_ms=None,
    )


def read_snapshot(db, event, errors):
    now = now_utc()
    teams = list(
        db.scalars(
            select(Team)
            .where(Team.event_id == event.id)
            .order_by(Team.display_name, Team.id)
        )
    )
    ids = [team.id for team in teams]
    rows = defaultdict(dict)
    progress = db.execute(
        select(
            Progress.team_id,
            Progress.puzzle_id,
            Progress.status,
            Progress.points,
            Progress.attempts,
            Progress.step_deadline,
        ).where(Progress.team_id.in_(ids))
    )
    for row in progress:
        rows[row.team_id][row.puzzle_id] = row

    def counts(model, *conditions):
        return dict(
            db.execute(
                select(model.team_id, func.count())
                .where(model.team_id.in_(ids), *conditions)
                .group_by(model.team_id)
            ).all()
        )

    hints = counts(HintUse)
    assistance = counts(Recovery, Recovery.kind == "assisted")
    failures = counts(
        Attempt,
        Attempt.verdict == "fail",
        Attempt.occurred_at >= now - timedelta(minutes=5),
    )
    live = counts(
        BearerSession,
        BearerSession.expires_at > now,
        BearerSession.board_only.is_(False),
        BearerSession.revoked_at.is_(None),
    )
    activity = dict(
        db.execute(
            select(AuditEvent.team_id, func.max(AuditEvent.occurred_at))
            .where(AuditEvent.event_id == event.id, AuditEvent.team_id.in_(ids))
            .group_by(AuditEvent.team_id)
        ).all()
    )
    recent = db.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.event_id == event.id,
            or_(
                AuditEvent.kind.in_(
                    (
                        "session_taken_over",
                        "session_revoked",
                        "deadline_assistance_offered",
                        "timed_out",
                        "assisted",
                    )
                ),
                AuditEvent.kind.startswith("ops_", autoescape=True),
            ),
        )
        .order_by(AuditEvent.occurred_at.desc())
        .limit(20)
    )
    pending = db.scalar(
        select(func.count())
        .select_from(DeepDiveReview)
        .where(
            DeepDiveReview.event_id == event.id,
            DeepDiveReview.status == "pending",
        )
    )
    monitors = []
    for team in teams:
        status = phase(team)
        round_id = None if team.completed_at else ROUND_IDS[team.round_number - 1]
        puzzles = rows[team.id]
        current = (
            next(
                (
                    puzzles[puzzle.id]
                    for puzzle in ROUNDS[round_id]
                    if puzzles[puzzle.id].status not in TERMINAL
                ),
                None,
            )
            if round_id
            else None
        )
        deadlines = (team.round_deadline, current.step_deadline if current else None)
        deadline = min((value for value in deadlines if value), default=None)
        monitors.append(
            TeamMonitor(
                team_id=team.id,
                display_name=team.display_name,
                set_id=team.set_id,
                phase=status,
                round_id=round_id,
                puzzle_id=current.puzzle_id if current else None,
                puzzle_status=current.status if current else None,
                revision=team.revision,
                score=sum(p.points for p in puzzles.values()),
                attempts=sum(p.attempts for p in puzzles.values()),
                hints=hints.get(team.id, 0),
                assistance=assistance.get(team.id, 0),
                timer=timer(team, deadline, now) if current else None,
                last_activity=activity.get(team.id),
                assignment_locked=team.assignment_locked,
                session_active=team.id in live,
                recent_failed_attempts=failures.get(team.id, 0),
            )
        )
    phases = Counter(team.phase for team in monitors)
    return OrganiserState(
        revision=event.organiser_revision,
        server_time=now,
        opened_at=event.opened_at,
        submissions_frozen=event.submissions_frozen,
        finalized_at=event.finalized_at,
        visibility=visibility(db, event),
        policy=policy_definition(db, event),
        teams=monitors,
        registered=len(teams),
        ready=sum(t.session_active and t.phase == "registered" for t in monitors),
        signed_in=len(live),
        active=phases["active"],
        completed=phases["completed"],
        pending_reviews=pending,
        activity=[
            Activity(kind=row.kind, team_id=row.team_id, at=row.occurred_at)
            for row in recent
        ],
        errors=[Activity(kind=kind, team_id=None, at=at) for kind, at in errors],
    )


def read_reviews(db, event, status, offset):
    query = select(DeepDiveReview, Team.display_name).join(
        Team, Team.id == DeepDiveReview.team_id
    )
    query = query.where(DeepDiveReview.event_id == event.id)
    if status:
        query = query.where(DeepDiveReview.status == status)
    return [
        ReviewView.model_validate(
            {
                **{
                    key: getattr(review, key)
                    for key in ReviewView.model_fields
                    if key != "display_name"
                },
                "display_name": name,
            }
        )
        for review, name in db.execute(
            query.order_by(DeepDiveReview.submitted_at, DeepDiveReview.id)
            .offset(offset)
            .limit(50)
        )
    ]


def reset(investigation):
    db, team = investigation.db, investigation.team
    before = {
        "old_phase": phase(team),
        "old_score": sum(row.points for row in investigation.progress.values()),
        "old_attempts": sum(row.attempts for row in investigation.progress.values()),
        "old_round": investigation.round_id,
    }
    for model in (
        Attempt,
        ComponentAward,
        HintUse,
        Recovery,
        EvidenceUnlock,
        AssetUnlock,
        NarrativeDecision,
        IdempotencyRecord,
    ):
        db.execute(delete(model).where(model.team_id == team.id))
    db.execute(
        update(DeepDiveReview)
        .where(DeepDiveReview.team_id == team.id)
        .values(current_run=False)
    )
    db.execute(
        update(DeepDiveReview)
        .where(
            DeepDiveReview.team_id == team.id,
            DeepDiveReview.status == "pending",
        )
        .values(status="voided", reviewed_at=investigation.now)
    )
    first = ROUNDS["r1"][0].id
    for row in investigation.progress.values():
        row.status = "available" if row.puzzle_id == first else "locked"
        row.attempts = row.points = 0
        row.step_id = row.step_deadline = None
        row.step_state = {}
    team.started_at = team.completed_at = team.round_deadline = None
    team.paused_remaining_ms = team.paused_step_ms = None
    team.round_number = 1
    investigation.evidence.clear()
    investigation.decisions.clear()
    investigation.hints.clear()
    investigation.assets.clear()
    return before


def control_timer(investigation, action, extension):
    team, row, now = investigation.team, investigation.current, investigation.now
    paused = team.paused_remaining_ms is not None or team.paused_step_ms is not None
    if row is None:
        raise conflict("timer_unavailable", "This team has no current puzzle.")
    if action == "resume_timer" and paused:
        if team.paused_remaining_ms is not None:
            team.round_deadline = now + timedelta(milliseconds=team.paused_remaining_ms)
        if team.paused_step_ms is not None:
            row.step_deadline = now + timedelta(milliseconds=team.paused_step_ms)
        team.paused_remaining_ms = team.paused_step_ms = None
        return
    if action == "extend_timer":
        cap = 604800000
        if paused:
            if team.paused_remaining_ms is not None:
                team.paused_remaining_ms = min(
                    cap, team.paused_remaining_ms + extension * 1000
                )
            if team.paused_step_ms is not None:
                team.paused_step_ms = min(cap, team.paused_step_ms + extension * 1000)
            return
        if team.round_deadline or row.step_deadline:
            for target, attr in ((team, "round_deadline"), (row, "step_deadline")):
                deadline = getattr(target, attr)
                if deadline is not None:
                    setattr(
                        target,
                        attr,
                        min(
                            now + timedelta(days=7),
                            max(now, deadline) + timedelta(seconds=extension),
                        ),
                    )
            return
    if action == "pause_timer" and not paused:
        deadlines = (team.round_deadline, row.step_deadline)
        if any(deadlines) and all(value > now for value in deadlines if value):
            team.paused_remaining_ms, team.paused_step_ms = (
                milliseconds(now, value) if value else None for value in deadlines
            )
            team.round_deadline = row.step_deadline = None
            return
    raise conflict("timer_unavailable", "The requested timer operation is unavailable.")


def recover(investigation, parameters):
    team = investigation.team
    row = investigation.current
    if parameters is None and row is None:
        raise conflict("recovery_unavailable", "There is no current puzzle to recover.")
    if parameters is not None:
        target = ROUND_IDS.index(parameters.round_id) + 1
        if target != team.round_number + 1 or parameters.choice not in CHOICES.get(
            investigation.round_id, ()
        ):
            raise conflict(
                "invalid_round",
                "Choose the next round and a valid current-round narrative decision.",
            )
    if investigation.event.opened_at is None:
        raise conflict(
            "event_closed", "Open the investigation before advancing a participant."
        )
    if team.started_at is None:
        team.started_at = investigation.now
        team.assignment_locked = True
    # A recovery deliberately clears a held substep. Keep the paused round
    # remainder only while the same round still has an unfinished puzzle.
    team.paused_step_ms = None
    while (row := investigation.current) is not None:
        investigation.recover(row, timed_out=False)
        if parameters is None:
            break
    if investigation.current is None:
        team.paused_remaining_ms = None
    if parameters is not None:
        investigation.decide(
            SimpleNamespace(round_id=investigation.round_id, choice=parameters.choice)
        )


def review_answer(investigation, command, actor_id):
    db, team, params = investigation.db, investigation.team, command.parameters
    review = db.get(DeepDiveReview, params.review_id, with_for_update=True)
    if review is None or review.team_id != team.id:
        raise missing()
    if review.status != "pending" or not review.current_run:
        raise conflict("review_closed", "This review has already been resolved.")
    row = investigation.progress["deep-dive"]
    evaluator = investigation.pack.evaluators["deep-dive"]
    if hasattr(evaluator, "score_from_depth"):
        rejected = command.action == "reject_review"
        tier = review.tiers.get(params.tier)
        if (rejected and params.tier is not None) or (not rejected and tier is None):
            raise conflict(
                "invalid_tier", "Select an offered tier only when approving."
            )
        previous = row.points
        review.status = "rejected" if rejected else "approved"
        review.selected_tier = None if rejected else params.tier
        review.depth_delta = (0 if rejected else tier["depth"]) - 2
        review.reviewed_at = investigation.now
        review.reviewer_id = actor_id
        db.flush()
        investigation.recalculate_depth_score(row)
        review.points_delta = row.points - previous
        return {
            "review_id": str(review.id),
            "tier": review.selected_tier,
            "points_delta": review.points_delta,
            "depth_delta": review.depth_delta,
        }
    if command.action == "reject_review":
        if params.tier is not None:
            raise conflict("invalid_tier", "Rejection does not take a rarity tier.")
        review.status = "rejected"
    else:
        tier = review.tiers.get(params.tier)
        if tier is None:
            raise conflict(
                "invalid_tier", "Select a rarity tier offered by the evaluator."
            )
        prior = db.scalar(
            select(DeepDiveReview.id)
            .where(
                DeepDiveReview.team_id == team.id,
                DeepDiveReview.component_id == review.component_id,
                DeepDiveReview.current_run.is_(True),
                DeepDiveReview.status == "approved",
            )
            .limit(1)
        )
        if prior or review.component_id in investigation.components["deep-dive"]:
            raise conflict(
                "review_already_credited",
                "This question already received review credit.",
            )
        row = investigation.progress["deep-dive"]
        previous = row.points
        investigation.award(row, {review.component_id: tier["points"]})
        recovery = db.get(Recovery, (team.id, "deep-dive"))
        rule = investigation.policy.puzzles["deep-dive"]
        if recovery is not None:
            if recovery.kind == "assisted":
                row.points = max(0, row.points - rule.assistance_penalty)
            else:
                row.points = min(row.points, rule.timeout_credit_cap)
        review.status = "approved"
        review.selected_tier = params.tier
        review.points_delta = row.points - previous
        review.depth_delta = tier["depth"]
    review.reviewed_at = investigation.now
    review.reviewer_id = actor_id
    return {
        "review_id": str(review.id),
        "tier": review.selected_tier,
        "points_delta": review.points_delta,
        "depth_delta": review.depth_delta,
    }


def apply_team(investigation, command, actor_id):
    team, action, params = investigation.team, command.action, command.parameters
    revoked, details, credentials = [], {}, []
    if action == "rotate_access_code":
        code = new_access_code()
        team.code_hash = token_hash(code)
        credentials.append(
            Credential(
                team_id=team.id,
                display_name=team.display_name,
                set_id=team.set_id,
                code=code,
            )
        )
    elif action == "reassign_set":
        if team.assignment_locked:
            raise conflict(
                "team_started", "The participant’s set is locked after gameplay begins."
            )
        team.set_id = params.set_id
        details = params.model_dump()
    elif action == "reset_team":
        details = reset(investigation)
    elif action in ("pause_timer", "resume_timer", "extend_timer"):
        extension = params.extension_seconds if action == "extend_timer" else None
        control_timer(investigation, action, extension)
        details = params.model_dump()
    elif action in ("unlock_round", "recover_puzzle"):
        recover(investigation, params if action == "unlock_round" else None)
        details = params.model_dump()
    elif action in ("approve_review", "reject_review"):
        details = review_answer(investigation, command, actor_id)
    if action in ("reset_team", "revoke_session", "rotate_access_code"):
        revoked = revoke_actor(investigation.db, team, investigation.now)
        details["revoked_sessions"] = len(revoked)
    return revoked, details, credentials


def finalize(db, event, now):
    pending = db.scalar(
        select(DeepDiveReview.id)
        .where(
            DeepDiveReview.event_id == event.id,
            DeepDiveReview.status == "pending",
        )
        .limit(1)
    )
    incomplete = db.scalar(
        select(Team.id)
        .where(
            Team.event_id == event.id,
            Team.started_at.is_not(None),
            Team.completed_at.is_(None),
        )
        .limit(1)
    )
    completed = db.scalar(
        select(Team.id)
        .where(
            Team.event_id == event.id,
            Team.completed_at.is_not(None),
        )
        .limit(1)
    )
    if pending or incomplete or not completed:
        raise conflict(
            "event_not_ready",
            "Finish every started investigation, complete at least one investigation, and resolve pending reviews.",
        )
    event.finalized_at, event.submissions_frozen = now, True


def apply_event(db, event, command, now):
    action = command.action
    credentials, details = [], {}
    if action == "create_teams":
        assigned = assignment_counts(db, event)
        assigned.update(d.set_id for d in command.parameters.teams if d.set_id)
        for definition in command.parameters.teams:
            set_id = definition.set_id or balanced_set(assigned)
            if definition.set_id is None:
                assigned[set_id] += 1
            team, code = provision_team(db, event, definition.display_name, set_id)
            credentials.append(
                Credential(
                    team_id=team.id,
                    display_name=team.display_name,
                    set_id=set_id,
                    code=code,
                )
            )
        details = {"team_ids": [str(credential.team_id) for credential in credentials]}
    elif action == "set_visibility":
        event.board_visibility = command.parameters.visibility
        details = command.parameters.model_dump()
    elif action == "open_event":
        if event.opened_at is not None:
            raise conflict("event_already_open", "The investigation is already open.")
        event.opened_at = now
    elif action == "finalize":
        finalize(db, event, now)
    else:
        event.submissions_frozen = action == "freeze"
    return credentials, details


def execute(request, bearer, command):
    digest = digest_for("organiser", None, command)
    revoked, credentials = [], []
    state = investigation = None
    with open_db(request) as db, db.begin():
        event = current_event(db, request)
        identity(db, event, bearer, role="organiser")
        # Every team mutation takes a shared event lock before locking the
        # team. Acquire the exclusive event lock first, then actor and team.
        event = db.get(Event, event.id, with_for_update=True, populate_existing=True)
        active = identity(db, event, bearer, role="organiser", lock=True)
        key = (event.id, active.actor.id, command.request_id)
        replay = db.get(OrganiserRequest, key)
        if replay is not None:
            if replay.digest != digest:
                raise conflict(
                    "idempotency_conflict",
                    "Request ID already used for another command.",
                )
            return OrganiserResult(
                **replay.result,
                delivery_already_consumed=command.action
                in {"create_teams", "rotate_access_code"},
            )
        if command.expected_revision != event.organiser_revision:
            raise conflict(
                "stale_revision", "Organiser state changed. Refresh before retrying."
            )
        if event.finalized_at and command.action not in (
            "set_visibility",
            "revoke_session",
            "rotate_access_code",
        ):
            raise conflict("event_finalized", "Finalized results are locked.")
        now, audit_id = now_utc(), uuid4()
        team_id = getattr(command, "team_id", None)
        if team_id:
            team = db.scalar(
                select(Team)
                .where(Team.id == team_id, Team.event_id == event.id)
                .with_for_update()
            )
            if team is None:
                raise missing()
            if command.expected_team_revision != team.revision:
                raise conflict(
                    "stale_revision",
                    "Participant state changed. Refresh before retrying.",
                )
            investigation = Investigation(db, team, event, request.app.state.pack, now)
            revoked, details, credentials = apply_team(
                investigation, command, active.actor.id
            )
            investigation.reserve_revision(active.actor.id)
            state = investigation.snapshot()
        else:
            credentials, details = apply_event(db, event, command, now)
        event.organiser_revision += 1
        revision, event_id = event.organiser_revision, event.id
        db.add(
            AuditEvent(
                id=audit_id,
                event_id=event_id,
                team_id=team_id,
                actor_id=active.actor.id,
                revision=revision,
                kind="ops_" + command.action,
                details={"reason": command.reason, **details},
                occurred_at=now,
            )
        )
        db.add(
            OrganiserRequest(
                event_id=event_id,
                actor_id=active.actor.id,
                request_id=command.request_id,
                digest=digest,
                result={"revision": revision, "audit_id": str(audit_id)},
            )
        )
    request.app.state.broadcast.revoke(revoked)
    if state:
        publish(request, investigation, state)
    else:
        request.app.state.broadcast.changed(event_id, None, None, None)
    if command.action in {"open_event", "freeze", "unfreeze"}:
        request.app.state.broadcast.event_gate_changed(event_id)
    return OrganiserResult(
        revision=revision, audit_id=audit_id, credentials=credentials or None
    )
