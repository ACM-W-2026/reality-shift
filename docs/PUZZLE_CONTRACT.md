# Puzzle contract

Use the nine stable puzzle IDs and round membership from [the product specification](PRODUCT_SPEC.md). Each puzzle workstream owns its evaluator, public view projection and concrete Pydantic payload, answer and feedback models. Register those models with the engine. The shared envelope carries `puzzle_id`, `step_id`, `view_version`, and a JSON payload. Replace each generic payload with generated discriminated variants as that module lands. Validate size, shapes and identifiers server-side before evaluating.

## Lifecycle

`locked → available → active → solved | exhausted | assisted | timed_out`

`exhausted → assisted | timed_out`. A failed attempt can leave a puzzle active. Exhausted puzzles expose emergency assistance. Solved, assisted and timed-out are terminal; each applies progression once. Assisted and timed-out paths release the minimum necessary handoff evidence and next gate through the same progression registry used by solved paths. Any required decision remains available before crossing its round boundary. Replays return the committed result. A valid event policy must allow a terminal recovery even if attempts and time both run out.

## Evaluator responsibility

Given the private set definition, prior server-owned substep state and typed submission, produce a verdict, safe feedback, component credit, next substep or terminal status, and symbolic evidence unlocks. Keep evaluators independent of SQL, HTTP, timers and sessions. The engine validates eligibility, applies penalties and caps, persists score and state and materializes evidence. Partial credit is component-based, with each component awarded once; hints or policy adjustments may reduce net credit. Floor puzzle totals at zero and cap them at the assigned maximum. Store an audit trail for score changes and define deterministic scoring for repeated steps.

Keep evaluation masks, hidden memberships, answers, decoys' truth labels and future-round files server-side. Projection can include earned story outputs where progression explicitly requires them, with scope checks. Keep production data outside source control and use synthetic fixtures for public tests. Verify real sets in a private test run.

## Implemented module boundaries

Export an `evaluator` from `backend/app/evaluators/<puzzle_id_with_underscores>.py`. The backend loader derives the import from the fixed catalog. Open the same ID as a default-exported React component in `frontend/src/features/puzzles/rN/<puzzle-id>.tsx`. The shell discovers these entry files by name. Use subdirectories for extra UI files. No route registration or shared dispatch edits are needed for the nine IDs.

The [Python evaluator protocol](../backend/app/engine/evaluator.py) defines the exact interface. `validate_content(public, private)` verifies the set at startup. `start(Context) -> Step` sets the first ID, private state, and optional duration. `project(Context, step_id) -> Projection` returns instructions and a white-listed JSON payload for the authorized step. `answer_model(step_id)` returns the puzzle's strict Pydantic model. `evaluate(Context, step_id, answer) -> Evaluation` returns verdict, safe feedback, credited components, optional next step, and optionally scoped evidence IDs or durable state. For timed substeps implement `on_step_timeout(Context, step_id) -> Evaluation` where required. Use distinct stable step IDs for different response shapes.

Publish each module's public payload, submission and feedback types alongside its component. Narrow incoming JSON at the render boundary. Call `submit(answer)` with only the puzzle fields. The shell attaches the step ID, UUID and expected revision. The return value includes backend feedback, point delta and state. Keep draft inputs local and use the supplied `progress`, `decisions` and `evidence` to render authoritative status. Use `fetchAsset(id)` for earned blobs and `downloadAsset(id)` for downloads. Revoke any object URL created by the component on cleanup.

The synthetic example pairs [SyntheticEvaluator](../backend/app/engine/synthetic.py) with [Rehearsal](../frontend/src/features/puzzles/Rehearsal.tsx). Its `sum` step projects `operands: [number, number]` and a rehearsal flag. It validates `{answer: integer}` and returns `{message: string}` plus the shared verdict and credit. The shell includes this renderer in development and explicit staging builds.

## Optional evaluator hooks

- `hint_unlocked(context, index)` narrows the policy's hint availability in
  both the state snapshot and the purchase command. The index starts at zero
  and counts paid hints only.
- `reveal_hint(context, index)` selects the text at purchase time. The engine
  charges the configured cost and persists the text in the same transaction.
  Earlier hint records without saved text use their pinned manifest entry.
- `is_exhausted(context)` sees the committed evaluation's updated state
  before the snapshot is built. A solved evaluation takes precedence. Shared
  attempt limits still apply when configured, so use a null policy limit when
  a puzzle counts mistakes or enforces its own report limit.

## Inter-round handoffs

Use the shared IDs below in all three sets. These are identifiers and private terminal state shapes for round authors and the content owner. Keep value-bearing state server-side except where an earned, allow-listed projection specifically needs it. Include the necessary handoff IDs and values in both the solved and recovery paths.

| Producer | Manifest evidence ID | Private terminal state consumed downstream |
| --- | --- | --- |
| Wordle | `access-codeword` | `codeword: string` for archive access and final seal |
| Topological Sort | `timeline-key`, `normalized-timeline` | `timeline_key: string`, `timestamps_utc: Record<string, string>` for archive access and metadata lock |
| Connections | `archive-sectors` | `sector_ids: string[]` for archive presentation |
| Metadata Trail | `file-provenance`, `lab-access` | `file_id: string`, `account_id: string`, `modified_utc: string`, `current_hash: string` for the lab and final evidence |
| Deep Dive | `deep-dive-record` | `depth: integer` for the final report |
| Image Forensics | `forensic-report`, `breach-origin` | `origin_node_id: string`, `record_ids: string[]` for the network and final board |
| Access Network | `restored-network` | `edges: [{from: string, to: string, weight: number}]` for Dijkstra |
| Dijkstra | `breach-route` | `route: string[]`, `cost: number` for the evidence board |
| Evidence Seal | `case-seal` | `accusation_correct: boolean` when the evaluator recorded a conclusion |

Read these fields from `Context.prior_states[puzzleId]`. On a solved result store them in `Evaluation.state`. Recovery uses the private manifest's `recovery_state`. Coordinate the manifest and evaluator with the content owner as a pair. The arithmetic rehearsal uses its own evidence IDs and synthetic values.

Only a completed participant’s snapshot includes `final_report`. A seal with a recorded boolean maps to confirmed or incorrect, otherwise the report says unrecorded. A missing Deep Dive depth is null. The report contains neither a culprit identity nor rank. See [private pack layout](CORE_ENGINE.md#private-packs).
