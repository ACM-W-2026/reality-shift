# Organiser operations

## Rehearsal

Follow the [core rehearsal setup](CORE_ENGINE.md#rehearsal) with a dedicated development database and a separate test database ending in `_test`. Apply `alembic upgrade head`. Provision an organiser account with a generated password in an ignored owner-readable file.

```sh
cd backend
mkdir -m 700 -p private
.venv/bin/python -m app.engine.provision organiser --username rehearsal-ops --out private/ops-organiser.json
.venv/bin/python -m app.engine.provision organiser --username rehearsal-projector --role projector --out private/ops-projector.json
```

Start FastAPI on port 8000 and Vite on port 5173 using the README commands. Open [the organiser console](http://127.0.0.1:5173/admin) and sign in with the organiser file. Use **Projector view** to preview the board using the current organiser session. Open [the standalone leaderboard](http://127.0.0.1:5173/leaderboard) from another device and sign in with a projector account when the board is visible. A participant can sign into the standalone board without replacing its gameplay session. A separate organiser account can project a hidden board when appropriate.

Choose **Create participants** and enter one name or up to 100 names, one per line. Append `| A`, `| B` or `| C` for an explicit set. Save the one-time credential CSV before dismissing it and distribute codes privately. Use **Replace access code** to recover lost delivery or replace a compromised credential. The replacement revokes the previous code and sessions while preserving the participant’s set and progress.

For the Chromium suite, create a fresh synthetic event. Set `REHEARSAL_TEAM_FILE` and `REHEARSAL_MOBILE_TEAM_FILE` to two participant credential files and `REHEARSAL_ORGANISER_FILE` to an organiser credential file. Run `npm run test:e2e -- --workers=1` so the operations test exercises the closed lobby and opens the event before the gameplay tests. Set `OPERATIONS_SCREENSHOTS` and `REHEARSAL_SCREENSHOTS` to output directories outside tracked source to retain screenshots.

## Live controls

- **Open investigation** enables participant starts without starting any clocks. **Ready in lobby** counts signed-in participants who have yet to start their current run. **Signed in** includes all valid gameplay sessions.
- The roster shows a valid gameplay session and, separately, an open gameplay SSE stream sampled from the current process. Recent failed attempts and session takeovers are triage signals. Internal and database errors are sanitized and kept in a bounded in-memory buffer. Durable operation, recovery and review audit records are stored in PostgreSQL.
- Freeze blocks participant commands. Running clocks and configured timeout recovery continue. To suspend a particular participant’s progression, pause their running clock. Pause holds both round and step remainders, resume reconstructs their deadlines, and extension adds time to both extant deadlines or their paused remainders. Extensions are capped at seven days of remaining time. Idle timers require starting a puzzle first.
- Manual recovery invokes the existing assistance policy and handoff registry. A next-round unlock recovers remaining puzzles in sequence and records an explicit branch decision. Use current-puzzle recovery for the final round. Reset clears the active run's score, attempts, choices and evidence, revokes sessions, and leaves the code valid. It preserves durable audit events and original Deep Dive referrals. Pending referrals are voided and previously reviewed referrals remain available as history.
- Gameplay policy is pinned at event provisioning. Visibility is an audited live override stored separately. Finalization requires at least one completed participant, completion of every started participant, and resolution of pending reviews. Standings include participants who have started. Finalization freezes gameplay and locks score-changing actions. Visibility and session revocation stay available.

## Ranking and publication

Rank by score descending, Deep Dive depth descending, elapsed milliseconds ascending, then hints consumed ascending. Participant UUID ascending is the provisional fallback for an otherwise exact tie. The current elapsed metric is wall time from the first puzzle start to completion, or to the snapshot time for active participants. Pauses and gaps between rounds count in this provisional metric. The projector formats elapsed time to whole seconds while tie-breaks use milliseconds.

Deep Dive unlisted responses receive two provisional raw points. Approval
replaces those points with the selected rarity tier and rejection removes
them. Review decisions apply once under the participant transaction lock.
The engine recalculates the capped score and leaderboard depth from persisted
raw depth and the current run's review adjustments. See the
[Round 3 scoring policy](workstreams/round-3-status.md).

Final results include resolved reviews. Final CSV export is organiser-only.
Leaderboard visibility can be live, hidden or final-only. Organisers can
always see the board.

## Production Deep Dive evaluator

Implement `Evaluation.review = ReviewReferral(component_id, tiers)` for an unlisted response that progresses the question or solves the puzzle. Use a stable `review:<question-key>` component and an evaluator-owned map of rarity tier names to `Tier(points, depth)`. Points are integer gross component credit. Depth is the incremental contribution to the tie-break. Keep provisional depth in the existing integer `step_state["depth"]` and exclude referred credit there. The engine saves the raw submission and the public projection of the current question before applying the evaluation. Never put aliases, answer keys, or private evaluator state into the public projection or tier keys.

Use one review component per question and leave its award to the review workflow. The engine rejects duplicate approval and applies its existing 18-point gross cap, hint deductions and terminal recovery policy. Review decisions, credited deltas, actor IDs and reasons are preserved. Confirm integer weights, depth contributions, accepted aliases, attempt budgets for all four timed questions and rounding with the puzzle owner before loading the production pack.

## Integration

Migration `0003_operations` adds organiser request replay metadata, the review queue/history, publication and timer fields, and separately scoped board sessions. It follows `0002_game_engine`. The downgrade invalidates scoped board tokens before removing the authorization column. The API additions and regenerated contracts are listed in [API contracts](API_CONTRACTS.md).

Retain the single FastAPI worker. Team, board and admin SSE reuse the bounded broadcaster and committed invalidations. Live snapshots refetch after reconnection and on heartbeat. The projector groups live invalidations in two-second windows to limit snapshot traffic from shared networks. The leaderboard projects only team handles, ranks and tie-break data. Shared-NAT limits, hosted capacity, production content and event policy require a live rehearsal. Confirm freeze clock behavior, pause treatment in elapsed time, the complete-tie fallback, and the handling of corrections after finalization.
