"""Read-only ranking projections shared by the board and CSV export."""

import csv
from datetime import timedelta
from io import StringIO

from sqlalchemy import func, select

from app.models import DeepDiveReview, HintUse, PolicyVersion, Progress, Team
from app.schemas.game import Leaderboard, LeaderboardEntry
from app.services.sessions import now_utc


def policy_definition(db, event):
    return db.get(PolicyVersion, (event.id, event.policy_version)).definition


def visibility(db, event):
    return (
        event.board_visibility or policy_definition(db, event)["leaderboard_visibility"]
    )


def board_allowed(role, mode, finalized):
    return (
        role == "organiser" or mode == "visible" or (mode == "final_only" and finalized)
    )


def milliseconds(begin, end):
    return max(0, (end - begin) // timedelta(milliseconds=1))


def rank(entries):
    """Unstarted teams are excluded before ranking. UUID is the provisional last tie-break."""
    return sorted(
        entries, key=lambda item: (-item[1], -item[2], item[3], item[4], item[0].id)
    )


def leaderboard(db, event, role):
    now = now_utc()
    mode = visibility(db, event)
    finalized = event.finalized_at is not None
    accessible = board_allowed(role, mode, finalized)
    entries = []
    if accessible:
        eligible = (
            select(Team.id)
            .where(Team.event_id == event.id, Team.started_at.is_not(None))
            .cte("eligible_teams")
        )
        scores = (
            select(Progress.team_id, func.sum(Progress.points).label("total"))
            .join(eligible, eligible.c.id == Progress.team_id)
            .group_by(Progress.team_id)
            .subquery()
        )
        hints = (
            select(HintUse.team_id, func.count().label("used"))
            .join(eligible, eligible.c.id == HintUse.team_id)
            .group_by(HintUse.team_id)
            .subquery()
        )
        reviews = (
            select(
                DeepDiveReview.team_id,
                func.sum(DeepDiveReview.depth_delta).label("depth"),
            )
            .where(
                DeepDiveReview.event_id == event.id,
                DeepDiveReview.current_run.is_(True),
            )
            .group_by(DeepDiveReview.team_id)
            .subquery()
        )
        rows = db.execute(
            select(
                Team,
                scores.c.total,
                Progress.step_state["depth"],
                hints.c.used,
                reviews.c.depth,
            )
            .join(scores, scores.c.team_id == Team.id)
            .join(
                Progress,
                (Progress.team_id == Team.id) & (Progress.puzzle_id == "deep-dive"),
            )
            .outerjoin(hints, hints.c.team_id == Team.id)
            .outerjoin(reviews, reviews.c.team_id == Team.id)
            .where(Team.event_id == event.id, Team.started_at.is_not(None))
        )
        entries = [
            LeaderboardEntry(
                rank=position,
                team_handle=team.display_name,
                total=total,
                depth=depth,
                elapsed_ms=elapsed,
                hints_used=used,
                completed=team.completed_at is not None,
            )
            for position, (team, total, depth, elapsed, used) in enumerate(
                rank(
                    [
                        (
                            team,
                            total,
                            (depth if type(depth) is int and depth >= 0 else 0)
                            + (review or 0),
                            milliseconds(team.started_at, team.completed_at or now),
                            used or 0,
                        )
                        for team, total, depth, used, review in rows
                    ]
                ),
                1,
            )
        ]
    return Leaderboard(
        revision=event.organiser_revision,
        server_time=now,
        visibility=mode,
        accessible=accessible,
        finalized=finalized,
        entries=entries,
    )


def csv_text(columns, rows):
    def cell(value):
        if isinstance(value, str) and (
            value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠"))
            or value.startswith(("\t", "\n", "\r"))
        ):
            return "'" + value
        return value

    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(columns)
    writer.writerows([cell(value) for value in row] for row in rows)
    return output.getvalue()
