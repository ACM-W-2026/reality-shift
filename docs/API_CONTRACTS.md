# API contracts

[OpenAPI v1](openapi-v1.json) and [generated TypeScript](../frontend/src/types/api.generated.ts) describe the implemented participant API and the planned operations routes. Use Pydantic models in `backend/app/schemas/game.py` as the source. Run `./scripts/contracts.sh` after shared changes. The core gameplay routes and authenticated streams run in FastAPI. The leaderboard and organiser operations routes are planned for the operations workstream.

All game routes use `/api/v1`. Use opaque UUIDs, UTC ISO 8601 timestamps, JSON snake_case fields and bearer authorization. Missing and inaccessible private resources return a generic 404 where existence would leak information. Errors have shape `{"error":{"code":"...","message":"..."}}`. Clients branch on code. Use 408 for request body timeouts, 413 for oversized request bodies, 401 for missing, expired or revoked sessions, 403 for role violations, 422 for invalid input, 409 for conflicts, 429 with Retry-After for throttles, and 503 for temporarily unavailable dependencies.

| Route | Membership and semantics |
| --- | --- |
| POST /auth/team | Redeem organiser-issued random code. Team and set come from the credential. Atomically revoke the prior session for this team. |
| POST /auth/organiser | Separate organiser credentials and rate limits. Provision projector bearer credentials through the organiser workflow before enabling a restricted board. |
| DELETE /auth/session | Revoke the current bearer and its streams. Return 204. |
| GET /state | Team revision, round, timer, active public question, allowed decisions, per-puzzle progress, score and journal. Resolve expired progress server-side. |
| POST /puzzles/{puzzle_id}/start | Start only the current available puzzle, setting its timer atomically. |
| POST /puzzles/{puzzle_id}/submissions | Submit the current `step_id` and a puzzle-specific answer. Reply with limited feedback, awarded score delta, evidence IDs and committed state. |
| POST /puzzles/{puzzle_id}/hints | Consume the next eligible hint and return its text and committed state. |
| POST /puzzles/{puzzle_id}/assistance | Terminal recovery after eligibility checks. Return the progression briefing, score delta and committed state. |
| POST /decisions | Commit a pending binary choice once. Return the new journal and next round state. |
| GET /evidence/assets/{asset_id}/grant | Mint a short-lived capability for an already unlocked asset. Resolve the returned relative URL against the backend origin and fetch it with the bound bearer. |
| GET /evidence/assets/{asset_id}/content/{capability} | Deliver the asset with a current capability, matching bearer and earned gate. Use private no-store caching. |
| GET /leaderboard | Team/organiser/projector according to policy. Hidden board has no rows. Visible rows contain team handles and ranking information. |
| GET /organiser/state | Organiser-only view of current progression and event freeze. |
| POST /organiser/actions | Role-checked, validated and audited command. Use action-specific parameters. |
| GET /stream/{team,board,admin} | Fetch with Authorization header. LF-delimited `id:`, `event:` and `data:`; `event` equals envelope `kind`. Send `sync` on connect and periodically. `deadline_at` is the earliest running team deadline when available. |

Sessions are short-lived, opaque and sent once, with only a token hash or trusted token identifier persisted. Use high-entropy team codes hashed at rest. On expiry or page reload, reauthenticate with the team code and fetch state. Preserve unfinished progress server-side. Team stream never emits other teams' state. Announcements use the stream to invalidate state and may add a public payload through a versioned contract amendment.

## Mutations and concurrency

- Every game command carries a UUID `request_id` and `expected_revision`. Team revisions are team-scoped. Organiser commands use organiser revision and lock any affected team rows in a fixed order.
- Authenticate first. Lock the aggregate with `SELECT ... FOR UPDATE` and recheck active session generation, event freeze, policy and timing under the transaction. Look up the idempotency record before checking revision. Scope uniqueness to event, actor, and request ID. Store canonical method/route/body digest and committed result in the transaction. Repeat with the same digest returns the original result, even after the team advances. Reuse with a different digest returns `409 idempotency_conflict`. A stale new request returns `409 stale_revision` and the caller refetches. Drop old replay snapshots on the client when a newer revision is already cached.
- Persist attempt, score, gate changes, journal entries, idempotency record and durable event together. Unique constraints prevent duplicate terminal awards, per-step answers and choices. Commit before returning or publishing invalidation. A rollback consumes no attempts or points. Run timeout transitions through the same locked command path, letting only one terminal transition win.
- Use one server clock decision under lock for submissions and deadline races. Missing the deadline reconciles state as configured and generally responds with `409 deadline_expired` so the client refetches. Timers may pause or resume only through authorised commands. Store a paused remainder and derive a new absolute deadline on resume.

Organiser actions also carry the audit reason. The command uses one team ID for `reassign_set`, `reset_team`, `unlock_round`, timer commands and `revoke_session`. Event freeze commands require no team ID.

| Action | Parameters |
| --- | --- |
| `create_teams` | `teams` list of `{display_name, set_id}` entries, with set A or B. Deliver codes separately in a one-time organiser response defined by the operations owner. |
| `reassign_set` | `set_id` A or B. Reject after play begins until a reset has been approved. |
| `unlock_round` | `round_id`. Release any minimum evidence required by that round through the audited recovery path. |
| `extend_timer` | Positive integer `extension_seconds`. |
| `reset_team`, `pause_timer`, `resume_timer`, `freeze`, `unfreeze`, `revoke_session` | Empty object. |

Define typed per-action models, one-time code delivery, CSV exports, filterable audit log and bounded progress queries when wiring the organiser service.

## Participant integration

- The snapshot's available progress item is the puzzle to start. Its question is present only after start. Already purchased hints are in `question.revealed_hints`.
- Team stream reconnects resubscribe and fetch state. Revision and earliest deadline are synchronization signals. Render round and step clocks from the snapshot's absolute timestamps. The API authorizes every timed command.
- Narrative presentation derives from the ordered, server-recorded choices. Use the latest applicable choice for the current round. Evaluators receive the complete history for a public projection.
- An uncertain mutation retry sends the same UUID and revision when the command and answer are unchanged. A 409 refreshes state. A 408 can be retried and a 413 requires a smaller request.
- The completed snapshot adds an authorized `final_report` with the accusation outcome and nullable Deep Dive depth. Score, evidence and decisions come from the snapshot.
