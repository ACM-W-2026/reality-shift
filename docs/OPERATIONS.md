# Organiser operations

## Rehearsal

Follow the [core rehearsal setup](CORE_ENGINE.md#rehearsal) with a dedicated development database and a separate test database ending in `_test`. Apply `alembic upgrade head`. Provision an organiser account with a generated password in an ignored owner-readable file.

```sh
cd backend
mkdir -m 700 -p private
.venv/bin/python -m app.engine.provision organiser --username rehearsal-ops --out private/ops-organiser.json
.venv/bin/python -m app.engine.provision organiser --username rehearsal-projector --role projector --out private/ops-projector.json
```

Start FastAPI on port 8000 and Vite on port 5173 using the README commands. Open [the organiser console](http://127.0.0.1:5173/admin) and sign in with the organiser file. Use **Projector view** to preview the board using the current organiser session. Open [the standalone leaderboard](http://127.0.0.1:5173/leaderboard) from another device and sign in with a projector account when the board is visible. A team can sign into the standalone board without replacing its gameplay session. A separate organiser account can project a hidden board when appropriate.

Create teams one per line. Append `| A` or `| B` for an explicit set. Save the credential CSV before dismissing it. Distribute codes privately and store the CSV as a credential file. The initial response is the sole delivery opportunity. A lost response can be checked by replaying the same command ID, which confirms creation without returning the codes. If that delivery is lost, the roster entries remain and the console has no code reissue workflow.

For the Chromium suite, set `REHEARSAL_TEAM_FILE` and `REHEARSAL_ORGANISER_FILE` to files in a fresh synthetic event. Set `OPERATIONS_SCREENSHOTS` to an output directory outside tracked source to retain desktop and projector screenshots. The test creates and plays rehearsal teams.

## Live controls

- The roster shows a valid gameplay session and, separately, an open gameplay SSE stream sampled from the current process. Recent failed attempts and session takeovers are triage signals. Internal and database errors are sanitized and kept in a bounded in-memory buffer. Durable operation, recovery and review audit records are stored in PostgreSQL.
- Freeze blocks participant commands. Running clocks and configured timeout recovery continue. To suspend a particular team's progression, pause that team's running clock. Pause holds both round and step remainders, resume reconstructs their deadlines, and extension adds time to both extant deadlines or their paused remainders. Extensions are capped at seven days of remaining time. Idle timers require starting a puzzle first.
- Manual recovery invokes the existing assistance policy and handoff registry. A next-round unlock recovers remaining puzzles in sequence and records an explicit branch decision. Use current-puzzle recovery for the final round. Reset clears the active run's score, attempts, choices and evidence, revokes sessions, and leaves the code valid. It preserves durable audit events and original Deep Dive referrals. Pending referrals are voided and previously reviewed referrals remain available as history.
- Gameplay policy is pinned at event provisioning. Visibility is an audited live override stored separately. Finalization requires at least one completed team, completion of every started team, and resolution of pending reviews. Unstarted teams are omitted. Finalization freezes gameplay and locks score-changing actions. Visibility and session revocation stay available.

## Ranking and publication

Rank by score descending, Deep Dive depth descending, elapsed milliseconds ascending, then hints consumed ascending. Team UUID ascending is the provisional fallback for an otherwise exact tie. The current elapsed metric is wall time from the first puzzle start to completion, or to the snapshot time for active teams. Pauses and gaps between rounds count in this provisional metric. The projector formats elapsed time to whole seconds while tie-breaks use milliseconds.

Pending reviews award zero incremental score and depth. Provisional rows show any already committed score and depth. Final results include resolved reviews, with no score mutation available once finalized. Final CSV export is organiser-only. Visibility is available live, hidden, or final-only, with final-only release occurring when the organiser finalizes. Organisers always see the board.

## Production Deep Dive evaluator

Implement `Evaluation.review = ReviewReferral(component_id, tiers)` for an unlisted response that progresses the question or solves the puzzle. Use a stable `review:<question-key>` component and an evaluator-owned map of rarity tier names to `Tier(points, depth)`. Points are integer gross component credit. Depth is the incremental contribution to the tie-break. Keep provisional depth in the existing integer `step_state["depth"]` and exclude referred credit there. The engine saves the raw submission and the public projection of the current question before applying the evaluation. Never put aliases, answer keys, or private evaluator state into the public projection or tier keys.

Use one review component per question and leave its award to the review workflow. The engine rejects duplicate approval and applies its existing 18-point gross cap, hint deductions and terminal recovery policy. Review decisions, credited deltas, actor IDs and reasons are preserved. Confirm integer weights, depth contributions, accepted aliases, attempt budgets for all four timed questions and rounding with the puzzle owner before loading the production pack.

## Integration

Migration `0003_operations` adds organiser request replay metadata, the review queue/history, publication and timer fields, and separately scoped board sessions. It follows `0002_game_engine`. The downgrade invalidates scoped board tokens before removing the authorization column. The API additions and regenerated contracts are listed in [API contracts](API_CONTRACTS.md).

Retain the single FastAPI worker. Team, board and admin SSE reuse the bounded broadcaster and committed invalidations. Live snapshots refetch after reconnection and on heartbeat. The projector groups live invalidations in two-second windows to limit snapshot traffic from shared networks. The leaderboard projects only team handles, ranks and tie-break data. Shared-NAT limits, hosted capacity, production content and event policy require a live rehearsal. Confirm freeze clock behavior, pause treatment in elapsed time, the complete-tie fallback, and the handling of corrections after finalization.
