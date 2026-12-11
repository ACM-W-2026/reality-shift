from collections import defaultdict
from copy import deepcopy
from datetime import timedelta

from pydantic import ValidationError
from sqlalchemy import select

from app.engine.catalog import CHOICES, PUZZLES, ROUND_IDS, ROUNDS
from app.engine.errors import conflict, invalid_answer
from app.engine.evaluator import Context, Evaluation, Step
from app.models import (
    AssetUnlock,
    Attempt,
    AuditEvent,
    ComponentAward,
    EvidenceUnlock,
    HintUse,
    NarrativeDecision,
    PolicyVersion,
    Progress,
    Recovery,
)
from app.schemas import game
from app.schemas.policy import EventPolicy
from app.services.deep_dive_reviews import record_referral, reviewed_depth

TERMINAL = {"solved", "assisted", "timed_out"}


class Investigation:
    """Loaded and used while the caller owns the team's transaction lock."""

    def __init__(self, db, team, event, pack, now):
        self.db = db
        self.team = team
        self.event = event
        self.pack = pack
        self.now = now
        self.content = pack.sets[team.set_id]
        self.policy = EventPolicy.model_validate(
            db.get(PolicyVersion, (event.id, event.policy_version)).definition
        )
        self.progress = {p.puzzle_id: p for p in self.rows(Progress)}
        self.decisions = {d.round_number: d for d in self.rows(NarrativeDecision)}
        self.evidence = {e.evidence_id: e for e in self.rows(EvidenceUnlock)}
        self.assets = {a.asset_id for a in self.rows(AssetUnlock)}
        self.hints = defaultdict(list)
        for hint in self.rows(HintUse):
            self.hints[hint.puzzle_id].append(hint)
        self.components = defaultdict(dict)
        for award in self.rows(ComponentAward):
            self.components[award.puzzle_id][award.component_id] = award.points
        self.changes = []

    def rows(self, model):
        return self.db.scalars(select(model).where(model.team_id == self.team.id))

    @property
    def round_id(self):
        return ROUND_IDS[self.team.round_number - 1]

    @property
    def current(self):
        for puzzle in ROUNDS[self.round_id]:
            row = self.progress[puzzle.id]
            if row.status not in TERMINAL:
                return row
        return None

    def context(self, row):
        puzzle = row.puzzle_id
        return Context(
            puzzle_id=puzzle,
            set_id=self.team.set_id,
            public=self.content.public[puzzle],
            private=self.content.private[puzzle],
            history=tuple(self.decisions[i].choice for i in sorted(self.decisions)),
            step_state=deepcopy(row.step_state),
            evidence_ids=frozenset(self.evidence),
            review_depth=reviewed_depth(self.db, self.team.id)
            if puzzle == "deep-dive"
            else 0,
            verified_links=self.content.verified_links,
            prior_states={
                p.puzzle_id: deepcopy(p.step_state)
                for p in self.progress.values()
                if p.status in TERMINAL
            },
        )

    def timer(self, deadline):
        if deadline is None:
            return game.Timer(status="idle", deadline_at=None, paused_remaining_ms=None)
        status = "expired" if deadline <= self.now else "running"
        return game.Timer(status=status, deadline_at=deadline, paused_remaining_ms=None)

    def available_assistance(self, row):
        return (
            row.status in {"active", "exhausted"} and not self.event.submissions_frozen
        )

    def available_hint(self, row):
        puzzle_id = row.puzzle_id
        index = len(self.hints[puzzle_id])
        if (
            row.status != "active"
            or self.event.submissions_frozen
            or index >= len(self.policy.puzzles[puzzle_id].hint_costs)
        ):
            return False
        check = getattr(self.pack.evaluators[puzzle_id], "hint_unlocked", None)
        return check is None or check(self.context(row), index)

    def final_report(self):
        seal_state = self.progress["evidence-seal"].step_state
        seal = seal_state.get("accusation_correct")
        network = self.progress["access-network"].step_state
        route = self.progress["dijkstra"].step_state
        depth = self.progress["deep-dive"].step_state.get("depth")
        depth = depth if type(depth) is int and depth >= 0 else None
        review_depth = reviewed_depth(self.db, self.team.id)
        if review_depth:
            depth = (depth or 0) + review_depth
        return game.FinalReport(
            accusation_outcome=(
                "confirmed"
                if seal is True
                else "incorrect"
                if seal is False
                else "unrecorded"
            ),
            deep_dive_depth=depth,
            assigned_set=self.team.set_id,
            round_points={
                round_id: sum(self.progress[p.id].points for p in puzzles)
                for round_id, puzzles in ROUNDS.items()
            },
            selected_source=network.get("selected_source"),
            route=route.get("route"),
            route_cost=route.get("cost"),
            selected_card_ids=seal_state.get("selected_card_ids", []),
            accusation=seal_state.get("accusation"),
            codeword_correct=seal_state.get("codeword_correct"),
        )

    def snapshot(self):
        team = self.team
        completed = team.completed_at is not None
        row = self.current
        question = None
        if (
            row is not None
            and row.step_id is not None
            and row.status in {"active", "exhausted"}
        ):
            projection = self.pack.evaluators[row.puzzle_id].project(
                self.context(row), row.step_id
            )
            hints = self.content.manifest.puzzles[row.puzzle_id].hints
            question = game.QuestionView(
                puzzle_id=row.puzzle_id,
                step_id=row.step_id,
                view_version=1,
                instructions=projection.instructions,
                payload=projection.payload,
                timer=(
                    game.Timer(
                        status="paused",
                        deadline_at=None,
                        paused_remaining_ms=team.paused_step_ms,
                    )
                    if team.paused_step_ms is not None
                    else self.timer(row.step_deadline)
                    if row.step_deadline
                    else None
                ),
                revealed_hints=[
                    hint.revealed_text
                    if hint.revealed_text is not None
                    else hints[hint.number - 1]
                    for hint in sorted(
                        self.hints[row.puzzle_id], key=lambda hint: hint.number
                    )
                ],
            )
        marvel = sum(
            p.points for p in self.progress.values() if PUZZLES[p.puzzle_id].marvel
        )
        computer_science = sum(
            p.points for p in self.progress.values() if not PUZZLES[p.puzzle_id].marvel
        )
        menu = None
        if row is None and self.round_id in CHOICES:
            menu = game.DecisionMenu(
                round_id=self.round_id, choices=list(CHOICES[self.round_id])
            )
        return game.TeamState(
            team_id=team.id,
            can_start=self.event.opened_at is not None
            and not self.event.submissions_frozen,
            display_name=team.display_name,
            revision=team.revision,
            server_time=self.now,
            phase="completed"
            if completed
            else "investigating"
            if team.started_at
            else "lobby",
            round_id=None if completed else self.round_id,
            round_timer=(
                None
                if completed
                else game.Timer(
                    status="paused",
                    deadline_at=None,
                    paused_remaining_ms=team.paused_remaining_ms,
                )
                if team.paused_remaining_ms is not None
                else self.timer(team.round_deadline)
            ),
            question=question,
            final_report=self.final_report() if completed else None,
            pending_decision=menu,
            progress=[self.public_progress(self.progress[p]) for p in PUZZLES],
            evidence=[
                game.Evidence(
                    **self.evidence_details(e.evidence_id),
                    evidence_id=e.evidence_id,
                    recovered_at=e.recovered_at,
                )
                for e in sorted(
                    self.evidence.values(),
                    key=lambda e: (e.recovered_at, e.evidence_id),
                )
            ],
            decisions=[
                game.Decision(
                    round_id=ROUND_IDS[i - 1],
                    choice=d.choice,
                    recorded_at=d.recorded_at,
                )
                for i, d in sorted(self.decisions.items())
            ],
            score=game.Score(
                marvel=marvel,
                computer_science=computer_science,
                total=marvel + computer_science,
            ),
        )

    def evidence_details(self, evidence_id):
        entry = self.content.manifest.evidence[evidence_id].model_dump()
        if evidence_id == "access-codeword":
            wordle = self.progress["wordle"]
            if wordle.status in {"solved", "assisted", "timed_out"}:
                codeword = wordle.step_state.get("codeword")
                if codeword:
                    entry["summary"] = f"Recovered access codeword: {codeword}"
        return entry

    def attempt_limit(self, puzzle_id):
        evaluator = self.pack.evaluators[puzzle_id]
        if getattr(evaluator, "counts_mistakes", False):
            return None
        return getattr(
            evaluator, "filing_limit", self.policy.puzzles[puzzle_id].attempt_limit
        )

    def public_progress(self, row):
        cap = self.attempt_limit(row.puzzle_id)
        return game.PuzzleProgress(
            puzzle_id=row.puzzle_id,
            status=row.status,
            attempts_used=row.attempts,
            attempts_remaining=None if cap is None else max(0, cap - row.attempts),
            hint_available=self.available_hint(row),
            assistance_available=self.available_assistance(row),
            points=row.points,
            max_points=PUZZLES[row.puzzle_id].cap,
        )

    def reserve_revision(self, actor_id):
        self.team.revision += 1
        for kind, details in self.changes:
            self.db.add(
                AuditEvent(
                    event_id=self.event.id,
                    team_id=self.team.id,
                    actor_id=actor_id,
                    revision=self.team.revision,
                    kind=kind,
                    details=details,
                    occurred_at=self.now,
                )
            )

    def require_current(self, puzzle_id, allowed):
        row = self.current
        if row is None or row.puzzle_id != puzzle_id or row.status not in allowed:
            raise conflict(
                "puzzle_unavailable", "The puzzle is not available for this action."
            )
        return row

    def set_step(self, row, step: Step):
        if not 1 <= len(step.id) <= 100:
            raise ValueError("Evaluator returned an invalid step ID")
        if step.duration_seconds is not None and not 0 < step.duration_seconds <= 86400:
            raise ValueError("Evaluator returned an invalid duration")
        row.step_id = step.id
        row.step_state = step.state
        if not step.keep_deadline:
            row.step_deadline = (
                self.now + timedelta(seconds=step.duration_seconds)
                if step.duration_seconds is not None
                else None
            )

    def start(self, puzzle_id):
        if self.event.opened_at is None:
            raise conflict(
                "event_closed", "The organiser has not opened the investigation."
            )
        row = self.require_current(puzzle_id, {"available"})
        if self.team.started_at is None:
            self.team.started_at = self.now
            self.team.assignment_locked = True
        duration = self.policy.round_duration_seconds[self.round_id]
        if duration is not None and self.team.round_deadline is None:
            self.team.round_deadline = self.now + timedelta(seconds=duration)
        self.set_step(row, self.pack.evaluators[puzzle_id].start(self.context(row)))
        row.status = "active"
        self.unlock_stage(row)
        self.changes.append(("puzzle_started", {"puzzle_id": puzzle_id}))
        return {}

    def award(self, row, components):
        credited = self.components[row.puzzle_id]
        remaining = PUZZLES[row.puzzle_id].cap - sum(credited.values())
        for component, points in sorted(components.items()):
            if not 1 <= len(component) <= 80 or type(points) is not int or points < 0:
                raise ValueError("Evaluator returned malformed component credit")
            if component not in credited and points and remaining:
                accepted = min(points, remaining)
                self.db.add(
                    ComponentAward(
                        team_id=self.team.id,
                        puzzle_id=row.puzzle_id,
                        component_id=component,
                        points=accepted,
                    )
                )
                credited[component] = accepted
                remaining -= accepted
        row.points = max(
            0, sum(credited.values()) - sum(h.cost for h in self.hints[row.puzzle_id])
        )

    def unlock(self, ids):
        added = []
        for evidence_id in ids:
            if evidence_id in self.evidence:
                continue
            spec = self.content.manifest.evidence[evidence_id]
            evidence = EvidenceUnlock(
                team_id=self.team.id, evidence_id=evidence_id, recovered_at=self.now
            )
            self.evidence[evidence_id] = evidence
            self.db.add(evidence)
            added.append(evidence_id)
            for asset_id in spec.asset_ids:
                if asset_id not in self.assets:
                    self.assets.add(asset_id)
                    self.db.add(
                        AssetUnlock(
                            team_id=self.team.id,
                            asset_id=asset_id,
                            recovered_at=self.now,
                        )
                    )
        return added

    def unlock_stage(self, row):
        evaluator = self.pack.evaluators[row.puzzle_id]
        stage_evidence = getattr(evaluator, "stage_evidence", None)
        if stage_evidence is None:
            return []
        ids = stage_evidence(row.step_id)
        handoff = self.content.manifest.puzzles[row.puzzle_id]
        if not set(ids) <= self.content.manifest.evidence.keys() or set(ids) & set(
            handoff.solved_evidence + handoff.recovery_evidence
        ):
            raise ValueError("Invalid intermediate evidence declaration")
        return self.unlock(ids)

    def advance(self, row, status):
        row.status = status
        row.step_deadline = None
        next_row = self.current
        if next_row is not None:
            next_row.status = "available"
        elif self.round_id == "r4":
            self.team.completed_at = self.now
            self.team.round_deadline = None
            self.changes.append(("game_completed", {}))
        else:
            self.team.round_deadline = None

    def recalculate_depth_score(self, row):
        score = getattr(self.pack.evaluators[row.puzzle_id], "score_from_depth", None)
        if score is None:
            return False
        depth = row.step_state.get("depth", 0) + reviewed_depth(self.db, self.team.id)
        row.points = score(depth, row.step_state, self.policy.deep_dive_scoring)
        recovery = self.db.get(Recovery, (self.team.id, row.puzzle_id))
        if recovery is not None:
            rule = self.policy.puzzles[row.puzzle_id]
            if recovery.kind == "assisted":
                row.points = max(0, row.points - rule.assistance_penalty)
            else:
                row.points = min(row.points, rule.timeout_credit_cap)
        return True

    def apply_evaluation(self, row, result: Evaluation):
        handoff = self.content.manifest.puzzles[row.puzzle_id]
        if result.solved and result.verdict != "pass":
            raise ValueError("A solved result requires a passing verdict")
        if not set(result.evidence_ids) <= set(handoff.solved_evidence):
            raise ValueError("Evaluator released evidence outside its manifest handoff")
        self.award(row, result.components)
        if result.next_step is not None:
            if (
                result.solved
                or result.state is not None
                or result.next_step.id == row.step_id
            ):
                raise ValueError("Evaluator progression requires a distinct next step")
            self.set_step(row, result.next_step)
        elif result.state is not None:
            row.step_state = result.state
        self.recalculate_depth_score(row)
        stage_evidence = self.unlock_stage(row) if result.next_step is not None else []
        evidence = list(result.evidence_ids)
        if result.solved:
            evidence.extend(handoff.solved_evidence)
            self.advance(row, "solved")
        return stage_evidence + self.unlock(evidence)

    def submit(self, puzzle_id, body):
        row = self.require_current(puzzle_id, {"active"})
        if body.step_id != row.step_id:
            raise conflict("invalid_step", "This question step is no longer current.")
        evaluator = self.pack.evaluators[puzzle_id]
        try:
            answer = evaluator.answer_model(row.step_id).model_validate(body.answer)
        except ValidationError:
            raise invalid_answer() from None

        before = row.points
        result = evaluator.evaluate(self.context(row), row.step_id, answer)
        record_referral(self, row, body, evaluator, result)
        row.attempts += 1
        unlocked = self.apply_evaluation(row, result)
        limit = self.attempt_limit(puzzle_id)
        exhausted = getattr(evaluator, "is_exhausted", None)
        if (
            not result.solved
            and (
                result.next_step is None or not getattr(evaluator, "fixed_steps", False)
            )
            and (
                (limit is not None and row.attempts >= limit)
                or (exhausted is not None and exhausted(self.context(row)))
            )
        ):
            row.status = "exhausted"
        delta = row.points - before
        self.db.add(
            Attempt(
                team_id=self.team.id,
                puzzle_id=puzzle_id,
                number=row.attempts,
                request_id=body.request_id,
                step_id=body.step_id,
                answer=body.answer,
                verdict=result.verdict,
                points_delta=delta,
                occurred_at=self.now,
            )
        )
        self.changes.append(
            (
                "submission_evaluated",
                {
                    "puzzle_id": puzzle_id,
                    "verdict": result.verdict,
                    "points_delta": delta,
                    "evidence_ids": unlocked,
                },
            )
        )
        return {
            "verdict": result.verdict,
            "feedback": result.feedback,
            "points_delta": delta,
            "unlocked_evidence_ids": unlocked,
        }

    def hint(self, puzzle_id):
        row = self.require_current(puzzle_id, {"active"})
        if not self.available_hint(row):
            raise conflict("hint_unavailable", "There are no eligible hints.")
        hints = self.hints[puzzle_id]
        number = len(hints)
        reveal = getattr(self.pack.evaluators[puzzle_id], "reveal_hint", None)
        text = (
            reveal(self.context(row), number)
            if reveal is not None
            else self.content.manifest.puzzles[puzzle_id].hints[number]
        )
        hint = HintUse(
            revealed_text=text,
            team_id=self.team.id,
            puzzle_id=puzzle_id,
            number=number + 1,
            cost=self.policy.puzzles[puzzle_id].hint_costs[number],
            occurred_at=self.now,
        )
        self.db.add(hint)
        hints.append(hint)
        before = row.points
        self.award(row, {})
        delta = row.points - before
        self.changes.append(
            ("hint_consumed", {"puzzle_id": puzzle_id, "points_delta": delta})
        )
        return {
            "text": text,
            "points_delta": delta,
        }

    def recover(self, row, *, timed_out):
        puzzle = row.puzzle_id
        rule = self.policy.puzzles[puzzle]
        before = row.points
        evaluator = self.pack.evaluators[puzzle]
        if not getattr(evaluator, "preserve_recovery_credit", False):
            if timed_out:
                row.points = min(before, rule.timeout_credit_cap)
            else:
                row.points = max(0, before - rule.assistance_penalty)
        kind = "timed_out" if timed_out else "assisted"
        handoff = self.content.manifest.puzzles[puzzle]
        fallback = deepcopy(handoff.recovery_state)
        recover_state = getattr(evaluator, "recover_state", None)
        row.step_state = (
            recover_state(self.context(row), fallback, timed_out=timed_out)
            if recover_state is not None
            else fallback
        )
        unlocked = self.unlock(handoff.recovery_evidence)
        delta = row.points - before
        self.db.add(
            Recovery(
                team_id=self.team.id,
                puzzle_id=puzzle,
                kind=kind,
                points_delta=delta,
                occurred_at=self.now,
            )
        )
        self.changes.append(
            (
                kind,
                {"puzzle_id": puzzle, "points_delta": delta, "evidence_ids": unlocked},
            )
        )
        self.advance(row, kind)
        text = handoff.recovery_text
        if puzzle == "wordle" and "access-codeword" in self.evidence:
            text = f"{text} {self.evidence_details('access-codeword')['summary']}"
        return {"text": text, "points_delta": delta}

    def assist(self, puzzle_id):
        row = self.require_current(puzzle_id, {"active", "exhausted"})
        return self.recover(row, timed_out=False)

    def reconcile_deadline(self):
        if (
            self.event.finalized_at
            or self.team.paused_remaining_ms is not None
            or self.team.paused_step_ms is not None
        ):
            return
        while (row := self.current) is not None:
            round_expired = (
                self.team.round_deadline and self.team.round_deadline <= self.now
            )
            step_expired = row.step_deadline and row.step_deadline <= self.now
            if not (round_expired or step_expired):
                return
            step_timeout = getattr(
                self.pack.evaluators[row.puzzle_id], "on_step_timeout", None
            )
            if not round_expired and step_timeout and row.status == "active":
                result = step_timeout(self.context(row), row.step_id)
                if result is not None:
                    if not (result.solved or result.next_step):
                        raise ValueError(
                            "Timed evaluator must advance or solve its step"
                        )
                    before = row.points
                    unlocked = self.apply_evaluation(row, result)
                    self.changes.append(
                        (
                            "step_timed_out",
                            {
                                "puzzle_id": row.puzzle_id,
                                "points_delta": row.points - before,
                                "evidence_ids": unlocked,
                            },
                        )
                    )
                    return
            if self.policy.puzzles[row.puzzle_id].timeout_action == "offer_assistance":
                if row.status != "exhausted" or row.step_deadline is not None:
                    row.status = "exhausted"
                    row.step_deadline = None
                    self.changes.append(
                        ("deadline_assistance_offered", {"puzzle_id": row.puzzle_id})
                    )
                return
            self.recover(row, timed_out=True)

    def decide(self, body):
        if (
            self.current is not None
            or self.round_id != body.round_id
            or body.choice not in CHOICES.get(self.round_id, ())
        ):
            raise conflict(
                "decision_unavailable", "This choice is not currently available."
            )
        decision = NarrativeDecision(
            team_id=self.team.id,
            round_number=self.team.round_number,
            choice=body.choice,
            recorded_at=self.now,
        )
        self.db.add(decision)
        self.decisions[self.team.round_number] = decision
        self.team.round_number += 1
        self.progress[ROUNDS[self.round_id][0].id].status = "available"
        self.changes.append(
            ("decision_recorded", {"round_id": body.round_id, "choice": body.choice})
        )
        return {}
