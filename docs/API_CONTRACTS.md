# API contracts

[OpenAPI v1](openapi-v1.json) and [generated TypeScript](../frontend/src/types/api.generated.ts) describe the FastAPI API. Wire models live in `backend/app/schemas/game.py` and `backend/app/schemas/operations.py`. Run `./scripts/contracts.sh` after contract changes.

All game routes use `/api/v1`. Use opaque UUIDs, UTC ISO 8601 timestamps, JSON snake_case fields and bearer authorization. Missing and inaccessible private resources return a generic 404 where existence would leak information. Errors have shape `{"error":{"code":"...","message":"..."}}`. Clients branch on code. Use 408 for request body timeouts, 413 for oversized request bodies, 401 for missing, expired or revoked sessions, 403 for role violations, 422 for invalid input, 409 for conflicts, 429 with Retry-After for throttles, and 503 for temporarily unavailable dependencies.

| Route | Membership and semantics |
| --- | --- |
| POST /auth/team | Redeem a participant’s organiser-issued random code. Default login replaces the gameplay session. Pass `board_only: true` to open a separate read-only board session for the same participant. |
| POST /auth/organiser | Separate organiser credentials and rate limits. The existing provision CLI supports organiser and projector roles. |
| DELETE /auth/session | Revoke the current bearer and its streams. Return 204. |
| GET /state | Participant revision, `phase`, `can_start`, round, timer, active public question, allowed decisions, per-puzzle progress, score and journal. Resolve expired progress server-side. |
| POST /puzzles/{puzzle_id}/start | Start only the current available puzzle after the organiser opens gameplay, setting the timer atomically. Before opening, returns `409 event_closed`. |
| POST /puzzles/{puzzle_id}/submissions | Submit the current `step_id` and a puzzle-specific answer. Reply with limited feedback, awarded score delta, evidence IDs and committed state. |
| POST /puzzles/{puzzle_id}/hints | Consume the next eligible hint and return its text and committed state. |
| POST /puzzles/{puzzle_id}/assistance | Terminal recovery after eligibility checks. Return the progression briefing, score delta and committed state. |
| POST /decisions | Commit a pending binary choice once. Return the new journal and next round state. |
| GET /evidence/assets/{asset_id}/grant | Mint a short-lived capability for an already unlocked asset. Resolve the returned relative URL against the backend origin and fetch it with the bound bearer. |
| GET /evidence/assets/{asset_id}/content/{capability} | Deliver the asset with a current capability, matching bearer and earned gate. Use private no-store caching. |
| GET /leaderboard | Team, board-only team, organiser or projector. Non-organisers get an empty snapshot with `accessible: false` when visibility excludes them. |
| GET /organiser/state | Organiser-only snapshot of event controls, policy, roster, progress, sessions and bounded activity. |
| POST /organiser/actions | Organiser-only audited command. Participant creation and code replacement deliver credentials once. |
| GET /organiser/reviews | Organiser-only queue and history. Pass `status` and `offset` for pages of up to 50 entries. Defaults to pending. |
| GET /organiser/results.csv | Organiser-only CSV, available after finalization. |
| GET /stream/{team,board,admin} | Fetch with Authorization header. LF-delimited `id:`, `event:` and `data:`; `event` equals envelope `kind`. Send `sync` on connect and periodically. `deadline_at` is the earliest running team deadline when available. |

Sessions are short-lived, opaque and sent once, with only a token hash or trusted token identifier persisted. Use high-entropy participant codes hashed at rest. On expiry or page reload, reauthenticate with the participant’s code and fetch state. Preserve unfinished progress server-side. Team stream never emits other teams' state. Announcements use the stream to invalidate state and may add a public payload through a versioned contract amendment.

## Mutations and concurrency

- Every game command carries a UUID `request_id` and `expected_revision`. Team revisions are team-scoped. Organiser commands use organiser revision and lock any affected team rows in a fixed order.
- Authenticate first. Lock the aggregate with `SELECT ... FOR UPDATE` and recheck active session generation, event freeze, policy and timing under the transaction. Look up the idempotency record before checking revision. Scope uniqueness to event, actor, and request ID. Store canonical method/route/body digest and committed result in the transaction. Repeat with the same digest returns the original result, even after the team advances. Reuse with a different digest returns `409 idempotency_conflict`. A stale new request returns `409 stale_revision` and the caller refetches. Drop old replay snapshots on the client when a newer revision is already cached.
- Persist attempt, score, gate changes, journal entries, idempotency record and durable event together. Unique constraints prevent duplicate terminal awards, per-step answers and choices. Commit before returning or publishing invalidation. A rollback consumes no attempts or points. Run timeout transitions through the same locked command path, letting only one terminal transition win.
- Use one server clock decision under lock for submissions and deadline races. Missing the deadline reconciles state as configured and generally responds with `409 deadline_expired` so the client refetches. Timers may pause or resume only through authorised commands. Store a paused remainder and derive a new absolute deadline on resume.

Organiser commands require a nonblank `reason`, `confirmed: true`, a UUID `request_id` and the current organiser `expected_revision`. Team commands also require `team_id` and `expected_team_revision`. A matching replay returns its original audit ID and revision. For `create_teams` and `rotate_access_code`, replays report `delivery_already_consumed: true` without returning codes. The console exports plaintext credentials from the initial in-memory response.

| Action | Parameters |
| --- | --- |
| `create_teams` | `teams`, one to 100 entries with `display_name` and optional `set_id`. The server balances entries across A, B and C after accounting for explicit overrides in the batch. |
| `reassign_set` | `set_id` A, B or C. Reject after play begins, including after a gameplay reset. |
| `open_event` | Empty object. Opens gameplay and leaves participant clocks idle. |
| `rotate_access_code` | Empty object. Replaces a participant’s code, revokes their sessions and delivers the new code once. |
| `unlock_round` | The next `round_id` and an allowed `choice` for the current round. Run recovery and record the branch decision. |
| `extend_timer` | `extension_seconds`, from 1 to 86,400. |
| `set_visibility` | `visibility` of `hidden`, `visible` or `final_only`. |
| `approve_review`, `reject_review` | `review_id`, plus an evaluator-provided `tier` for approval. |
| `recover_puzzle`, `reset_team`, `pause_timer`, `resume_timer`, `freeze`, `unfreeze`, `revoke_session`, `finalize` | Empty object. |

Admin and board `sync` frames carry the organiser command revision. Gameplay and session changes can invalidate either snapshot with a null revision. Clients refresh on every relevant invalidation, on reconnect and periodically. Stream frames carry no roster or board rows. A non-organiser board stream returns 403 when visibility does not authorize it and an open stream rechecks authorization on heartbeat. Organisers retain access in every visibility mode.

See [Organiser operations](OPERATIONS.md) for ranking, finalization, timing and review integration.

## Participant integration

- New participants see `phase: lobby` with no running timer. `can_start` becomes true when gameplay is opened and commands are unfrozen. A gate update invalidates participant snapshots with a null-revision `state_changed` SSE frame. Organiser state exposes `opened_at`, `ready`, `signed_in` and per-participant `assignment_locked`. Existing `team` wire names still identify individual participant records.
- The snapshot's available progress item is the puzzle to start. Its question is present only after start. Already purchased hints are in `question.revealed_hints`.
- Team stream reconnects resubscribe and fetch state. Revision and earliest deadline are synchronization signals. Render round and step clocks from the snapshot's absolute timestamps. The API authorizes every timed command.
- Narrative presentation derives from the ordered, server-recorded choices. Use the latest applicable choice for the current round. Evaluators receive the complete history for a public projection.
- An uncertain mutation retry sends the same UUID and revision when the command and answer are unchanged. A 409 refreshes state. A 408 can be retried and a 413 requires a smaller request.
- The completed snapshot adds an authorized `final_report` with the accusation outcome and nullable Deep Dive depth. Score, evidence and decisions come from the snapshot.
