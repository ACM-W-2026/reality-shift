# Workstreams

Branch from `preview` using separate `feature/*` branches and worktrees. Changes to shared files go through the integration owner.

| Owner | Exclusive files |
| --- | --- |
| Core engine and identity | `backend/app/engine/`, `backend/app/models/`, `backend/app/api/{auth,game,evidence}.py`, `backend/app/services/{sessions,content,assets}.py`, core migrations and `backend/tests/{engine,auth,evidence}/` |
| Round 1 | `backend/app/evaluators/{wordle,topological_sort}.py`, `backend/tests/round1/`, `frontend/src/features/puzzles/r1/` |
| Round 2 | `backend/app/evaluators/{connections,metadata_trail}.py`, `backend/tests/round2/`, `frontend/src/features/puzzles/r2/` |
| Round 3 | `backend/app/evaluators/{deep_dive,image_forensics}.py`, `backend/tests/round3/`, `frontend/src/features/puzzles/r3/` |
| Round 4 | `backend/app/evaluators/{access_network,dijkstra,evidence_seal}.py`, `backend/tests/round4/`, `frontend/src/features/puzzles/r4/` |
| Participant shell and visual system | `frontend/src/main.tsx`, `frontend/src/app/`, `frontend/src/components/`, `frontend/src/styles/`, `frontend/src/features/{auth,game,story,evidence}/` |
| Live and operations | `backend/app/api/{streams,leaderboard,organiser}.py`, `backend/app/services/{broadcast,rankings,organiser}.py`, `backend/tests/operations/`, `frontend/src/features/{admin,leaderboard}/` |
| Content and assets | `assets_pipeline/`, plus private production files outside Git |
| Integration | `backend/app/main.py`, shared schemas, API transport, generated contracts, deployment and CI files, dependency manifests/locks, and cross-feature E2E |

Individual puzzle owners keep registrations in feature-owned modules and coordinate the engine registry entries through core. Core owns the migration chain. Operations requests its schema changes through core. Integration owns regeneration and compatibility checks.

## Integration order

1. Lock IDs, state model, command semantics, event-policy schema and private pack format. Build core auth, persistence, progress/recovery and evaluator registration against synthetic data.
2. In parallel, build shell, puzzle views/evaluators, and private asset packs using the stable contract. Operations starts read projections and streams after session interfaces are agreed.
3. Integrate R1 through R4 in dependency order. Verify each evidence handoff and recovery path before stitching the next round. Wire organiser actions and leaderboard around committed state.
4. Check all three sets and all branch histories, run load and abuse rehearsals, and fix event blockers before approving release from preview to main.

The exact frontend entry points are listed below. Each owner also has its matching backend evaluator files and round test directory from the table above. Shared loader and registry changes are needed only for new puzzle IDs. Coordinate any changes to evidence handoff fields with the adjacent round and content owners before merging.

| Round | Entry files under `frontend/src/features/puzzles/` |
| --- | --- |
| R1 | `r1/wordle.tsx`, `r1/topological-sort.tsx` |
| R2 | `r2/connections.tsx`, `r2/metadata-trail.tsx` |
| R3 | `r3/deep-dive.tsx`, `r3/image-forensics.tsx` |
| R4 | `r4/access-network.tsx`, `r4/dijkstra.tsx`, `r4/evidence-seal.tsx` |
