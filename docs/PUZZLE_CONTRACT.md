# Puzzle contract

Use the nine stable puzzle IDs and round membership from [the product specification](PRODUCT_SPEC.md). Each puzzle workstream owns its evaluator, public view projection and concrete Pydantic payload, answer and feedback models. Register those models with the engine. The shared envelope carries `puzzle_id`, `step_id`, `view_version`, and a JSON payload. Replace each generic payload with generated discriminated variants as that module lands. Validate size, shapes and identifiers server-side before evaluating.

## Lifecycle

`locked → available → active → solved | exhausted | assisted | timed_out`

`exhausted → assisted | timed_out`. A failed attempt can leave a puzzle active. Exhausted puzzles expose emergency assistance. Solved, assisted and timed-out are terminal; each applies progression once. Assisted and timed-out paths release the minimum necessary handoff evidence and next gate through the same progression registry used by solved paths. Any required decision remains available before crossing its round boundary. Replays return the committed result. A valid event policy must allow a terminal recovery even if attempts and time both run out.

## Evaluator responsibility

Given the private set definition, prior server-owned substep state and typed submission, produce a verdict, safe feedback, component credit, next substep or terminal status, and symbolic evidence unlocks. Keep evaluators independent of SQL, HTTP, timers and sessions. The engine validates eligibility, applies penalties and caps, persists score and state and materializes evidence. Partial credit is component-based, with each component awarded once; hints or policy adjustments may reduce net credit. Floor puzzle totals at zero and cap them at the assigned maximum. Store an audit trail for score changes and define deterministic scoring for repeated steps.

Keep evaluation masks, hidden memberships, answers, decoys' truth labels and future-round files server-side. Projection can include earned story outputs where progression explicitly requires them, with scope checks. Keep production data outside source control and use synthetic fixtures for public tests. Verify real sets in a private test run.
