# Core engine handoff

## Rehearsal

Use a dedicated PostgreSQL database in `backend/.env`. Set `EVENT_SLUG=core-rehearsal` and `ENABLE_SYNTHETIC=true` with `APP_ENV=development`. The event slug selects one event for this API instance.

```sh
cd backend
.venv/bin/alembic upgrade head
mkdir -m 700 -p private
.venv/bin/python -m app.engine.provision start
.venv/bin/python -m app.engine.provision participant --name "Rehearsal A" --out private/participant-a.json
.venv/bin/python -m app.engine.provision participant --name "Rehearsal B" --set B --out private/participant-b.json
.venv/bin/python -m app.engine.provision participant --name "Rehearsal C" --set C --out private/participant-c.json
.venv/bin/python -m app.engine.provision organiser --username rehearsal-ops --out private/organiser.json
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8465 --no-access-log --no-proxy-headers
```

The commands write one-time credentials to exclusive owner-readable files. Give each code directly to its participant. Omit `--set` for a balanced assignment. The organiser opens gameplay from **Open investigation** in the console. Each login replaces that actor's session. On reload, redeem the code again and fetch `GET /api/v1/state` to recover progress. Keep the bearer in application memory and send it in the `Authorization` header.

Set `TEST_DATABASE_URL` in the environment or in ignored `backend/.env.test` for PostgreSQL tests. Use a dedicated database ending in `_test`. The fixture migrates it and creates isolated synthetic event records. When this variable is absent, PostgreSQL tests are skipped.

## Rehearsal policy and timing

The provisional policy in `app/engine/policies.py` preserves four rounds, the nine v3 caps, 50 Marvel and 50 CS points, and round durations of 11, 11, 13 and 12 minutes. Each puzzle has three attempts, one hint costing one point, and a two-point assistance deduction. Automatic timeout retains zero points. The board starts hidden. Confirm attempt budgets, hint availability and costs, assistance deductions, timeout action and retained credit, and board visibility with the organiser. See [Organiser operations](OPERATIONS.md) for the implemented tie-breaks, review adjustments and timer controls.

Each round starts its clock when the participant starts that round's first puzzle. Pending decisions have no running round clock. A timed step has an additional deadline within its round. A correct command admitted under the team lock before a deadline may finish, even if the response reaches the client later. Snapshot reads, commands and connected team streams reconcile elapsed deadlines. A disconnected team reconciles on its next authenticated state read or command.

`complete` automatically recovers timed-out puzzles in order and releases their minimum handoffs. `offer_assistance` makes expired puzzles eligible for the terminal assistance command. Active puzzles always offer emergency assistance, including with unlimited attempts or disabled timers. Assistance retains previously earned net points minus the configured penalty, floored at zero. Timeout uses the configured cap on net points. Rehearsal cases have equivalent score opportunities across all presentation choices.

Production event creation requires `provision start --policy /protected/approved-policy.json`. Include every round and puzzle, with explicit nulls where a duration or attempt limit is unlimited. Each puzzle rule declares `attempt_limit`, `hint_costs`, `assistance_penalty`, `timeout_credit_cap` and `timeout_action`. Set `version`, `leaderboard_visibility`, `round_duration_seconds` and `puzzles` at the top level. Event records pin the validated policy version and the pack fingerprint. Choose a new event slug when provisioning a changed policy or content pack.

## Evaluator workstreams

1. Export an `evaluator` instance from `app/evaluators/<puzzle_id_with_underscores>.py`. The core catalog registers the stable IDs and caps. The rehearsal arithmetic evaluator in `app/engine/synthetic.py` implements the same interface.
2. Validate public and private content at load. Provide a strict Pydantic answer model per step, an initial `Step`, and an explicit public `Projection`. Context provides the server-assigned set, prior narrative choices, durable step state, terminal puzzle states and earned evidence IDs.
3. Return an `Evaluation` with safe feedback, component IDs and their integer weights, and any next step or solved result. Each component is credited once per puzzle, under its v3 cap. Use stable component IDs across attempts. Change the step ID when the answer shape changes or an accepted substep must become unavailable. A solved result releases the manifest's solved handoff. Return `Evaluation.state` to persist outputs for the current step or a solved handoff. Return `next_step.state` to initialize a distinct next step and its timer.
4. Use a server-configured step duration for timed questions. An optional `on_step_timeout(context, step_id)` callback can return an advancing or solved evaluation for a timed substep. The core applies the round timeout first. Keep evaluator calls deterministic and local so the team lock is held briefly. The core owns persistence, score caps, revision, time and gate checks.

## Private packs

Set `PRIVATE_DATA_DIR` to the staged, read-only backend directory. For local private verification, the content workstream uses `/Users/aakash/Documents/RealityShift-Private`. Use the same layout on Render under a backend-only mounted path, such as `/var/data/reality-shift/<release>`. Stage an approved release through a restricted host or secret-backed delivery process, verify its checksums, and mount or expose it to the service user read-only before setting `EVENT_SLUG`. Provision the event against that pack before opening participant traffic. Configure access-log suppression for the app and redact protected delivery paths at proxies. Keep packs, credentials and grants out of build inputs, Git, logs and public storage. The current Blueprint requires separate private storage provisioning.

The `sets/A`, `sets/B` and `sets/C` directories each contain the following.

| File | Schema |
| --- | --- |
| `public.json` | `{"puzzles": {"<puzzle-id>": { ... }}}` with all nine IDs and evaluator-owned public input fields |
| `private.json` | The same wrapper and IDs with evaluator-owned keys and private configuration |
| `manifest.json` | `version: 1`, `set_id`, `puzzles`, `evidence` and `assets` |
| `assets/` | Delivery files referenced by the manifest |

Manifest `puzzles` entries contain `solved_evidence`, `recovery_evidence`, `recovery_text`, `hints` and optional private `recovery_state`. Include the minimum usable handoff on every failure path. Subsequent evaluators can consume that recovery state just as they consume a solved prior state. Evidence entries contain `title`, `summary` and `asset_ids`. Asset entries contain an `assets/…` relative `path`, a supported `media_type` and a lowercase SHA-256 digest. The loader checks all three sets, ID references, symlinks, file sizes and checksums. The asset endpoint delivers only earned asset IDs and requires both a short-lived capability and the active bearer that minted it.

## Integration contracts

- `GET /stream/team` authenticates the bearer and first emits `sync`. Use `revision` to invalidate the state snapshot. `deadline_at` is the earliest running team deadline or null. Fetch state after every reconnect. The optional `QuestionView.revealed_hints` field restores already purchased hints after a reload.
- An asset grant returns a backend-relative URL. Resolve it against the configured API origin and send the bearer with the fetch. The documented delivery route and HTTP 408/413 errors are additions to OpenAPI.
- Board and admin streams use the same event-scoped broadcaster. See [Organiser operations](OPERATIONS.md) for audience authorization, command revisions, and score reconciliation.
- Shared changes for integration include FastAPI route registration, HTTP hardening, settings, two additive wire fields, asset-delivery documentation, generated schemas and a dedicated synthetic PostgreSQL database in CI. The participant shell and dependency locks have no edits.
- Keep Render on one worker. SSE invalidations and rate limits live in that process. PostgreSQL preserves sessions, progress, scores and audit history across restarts. Invalidation delivery is best-effort and clients recover from committed state. IP limits use the peer address reported by the server. Configure trusted proxy hops explicitly and rehearse shared-NAT traffic before opening the event.

### Integrated browser rehearsal

Start Vite from the frontend directory with `VITE_API_ORIGIN=http://127.0.0.1:8465 npm run dev` when using the API command above. Keep the frontend origin in the API's exact CORS list. Use a fresh investigator access code from an ignored provision file, then open the frontend root and enter the code. The arithmetic test module runs through all nine IDs, including the three narrative decisions. The same code opens the participant’s committed state again after reload.

For the automated browser run, stop the dev servers on ports 8000 and 5173 first and export `EVENT_SLUG`, `DATABASE_URL`, `ENABLE_SYNTHETIC=true` and `APP_ENV=development` for Playwright's backend process. Set `REHEARSAL_TEAM_FILE` to the absolute path of a newly provisioned team's ignored JSON file. Run `npm run test:e2e` in `frontend/`. The test consumes that team's progression. Provision a fresh team for each run. CI provisions its own team.

### Upgrading from the two-set base

Apply Alembic revision `0004_individual_participation`. Existing event rows retain their historical open state and participants with prior gameplay retain their assigned sets. Newly provisioned events begin closed. The pack fingerprint now covers A, B and C, so provision a fresh event slug for the three-set rollout. Keep historical rows and the previous release’s pack for archival access. Downgrading the A/B/C constraint requires a database with zero Set C assignments.

For a live launch, stage the approved three-set pack with all nine evaluator modules, set `ENABLE_SYNTHETIC=false`, provision with the approved policy and distribute the new event’s credentials. Open the investigation only after verifying readiness in the console.

### First-half rehearsal with a private pack

For an isolated development event, set `ENABLE_PARTIAL_REHEARSAL=true`,
`ENABLE_SYNTHETIC=false` and point `PRIVATE_DATA_DIR` to an owner-only release
with a `DEVELOPMENT_ONLY` marker at its root. Each of Sets A, B and C must
still supply all nine puzzle definitions. The loader uses the registered
Round 1 and 2 evaluators and the arithmetic evaluator for the five Round 3
and 4 placeholders. It marks the event synthetic and pins the pack fingerprint.
Production settings reject this mode, and the normal private-pack loader
rejects a marked release.

Pass an explicit policy with `provision start --policy`. For this rehearsal,
use `attempt_limit: null` for the four real puzzles so evaluator-defined guesses,
mistakes and report limits govern play. Give Wordle and Connections two
one-point hints each, with the Wordle starting clue included in the free
question projection. Set Topological Sort and Metadata Trail hint costs to
an empty list. Provision individual credentials for A, B and C and open the
event using the organiser console. Keep local settings, credentials, pack
files and private gameplay captures outside the checkout.
