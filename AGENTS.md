# Reality Shift conventions

Read `docs/PRODUCT_SPEC.md`, `docs/API_CONTRACTS.md`, `docs/PUZZLE_CONTRACT.md` and `docs/WORKSTREAMS.md` before changing a feature. Gameplay follows v3, infrastructure follows the website framework, and narrative follows the branching scenario.

Work on `feature/*` from `preview` in a separate worktree. Integrate into `preview` before an approved production release. Coordinate shared schemas, route registration, lockfiles and migrations with the owner. Keep production state, scores, decisions and transitions scoped and authoritative on the backend.

Keep confidential specifications, production answers, private forensic assets and credentials out of Git and frontend build directories. Use ignored `private/` paths or a backend mount outside the checkout. Perform tests against private packs locally. CI uses synthetic data.

Regenerate contracts after schema changes. Run the README checks. Ask the organiser to confirm unresolved event policies and configure them per event. Never make a failed puzzle a permanent progression gate.
