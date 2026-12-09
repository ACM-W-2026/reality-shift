# Participant shell integration

The shell owns presentation only. `App.tsx` consumes the generated `TeamState` and sends commands with `request_id` and `expected_revision`. The production backend is not yet present in the scaffold. Team tokens are held in memory, so a reload requires a code again. Do not put private payloads or answers in this package.

The current question workspace is a deliberately inert placeholder. The integration owner should connect each of the nine puzzle-owner modules (`wordle`, `topological-sort`, `connections`, `metadata-trail`, `deep-dive`, `image-forensics`, `access-network`, `dijkstra`, `evidence-seal`) to the `state.question.puzzle_id` dispatch point in `App.tsx`. Pass the public `QuestionView`, progress, and server command callbacks; preserve each owner's module boundary. Payload and feedback shapes remain owned by each puzzle and must be narrowed when generated discriminated types land. Never calculate scoring, eligibility, or advancement in the component.

Reusable exports in `components/Workspace.tsx`:

- `PuzzleHeading({ eyebrow: string, title: string, children: ReactNode })`
- `EvidenceCard({ index: string, title: string, children: ReactNode })`
- `WorkspaceSurface({ label: string, children: ReactNode })`
- `StateMessage({ title: string, children: ReactNode })`
- `Dialog({ title: string, onClose: () => void, children: ReactNode })`
- `SubmissionBar({ children })`, `ValidationFeedback({ children, tone?: 'neutral' | 'error' | 'success' })`, `AttemptIndicator({ remaining: number | null })`
- `SelectionTile({ selected: boolean, onClick: () => void, children })`, `DraggableCard({ children })`, `DataTable({ label: string, children })`, `CanvasContainer({ label: string, children })`, `Toolbar({ label: string, children })`

Example: `<PuzzleHeading eyebrow="PUZZLE / RECORDS" title="Inspect the record">{question.instructions}</PuzzleHeading>`; then render the feature-owned interaction inside `CanvasContainer` or `DataTable`, and use `SubmissionBar` for the server submission action. `DraggableCard` is styling only: the puzzle owner must implement equivalent keyboard and touch interactions.

Development only: `/preview/landing`, `/preview/login`, `/preview/briefing`, `/preview/round-1` through `/preview/round-4`, `/preview/decision-1` through `/preview/decision-3`, `/preview/evidence`, `/preview/journal`, `/preview/hint`, `/preview/assistance`, `/preview/context`, and `/preview/final`. These use fictional synthetic data, are dynamically imported behind `import.meta.env.DEV`, and are absent from the production bundle. `/dev` is the scaffold connectivity screen.

Integration requirements: verify the planned API against the engine as it lands; add real puzzle mounting, start and submission commands, branch-specific server-projected presentation, transition screens, and report fields only when authorised projections exist. The current generated state contract does not include conclusion, culprit, ranking, or Deep Dive depth. SSE reconnect and invalidation are foundations and need concurrency and revocation integration tests against the real server. No ranking is inferred locally.
