# Participant shell integration

The shell consumes the authenticated API. Bearers live in memory and re-entry with the team code restores committed state after reload. The current question mounts the default component named `features/puzzles/rN/<puzzle-id>.tsx` when present. See the [puzzle contract](../../../../docs/PUZZLE_CONTRACT.md) for `PuzzleProps`, the evaluator protocol and handoff identifiers.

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
