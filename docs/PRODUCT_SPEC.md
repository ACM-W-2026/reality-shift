# Product specification

Reality Shift is a self-paced, non-elimination investigation for individual participants. Investigators uncover who triggered the Convergence in the classified PROJECT MIRROR archive. The participant workspace, investigation journal, organiser console, and leaderboard are separate experiences. Build for desktop with responsive, touch-compatible interactions and reduced motion.

v3 governs gameplay and scores. The website framework governs infrastructure and security. The branching design governs narrative. Phase 1 establishes infrastructure and interfaces.

| Round | Puzzle IDs and point caps | Handoff |
| --- | --- | --- |
| R1 · The Fractured Timeline | `wordle` 16 Marvel, `topological-sort` 10 CS | Codeword, generated timeline key, normalized UTC timestamps and reference decision |
| R2 · The Corrupted Archive | `connections` 16 Marvel, `metadata-trail` 6 CS | Archive sectors, lock time (latest normalized record +20 minutes), suspicious file and provenance, current hash, archive decision |
| R3 · The Deception Protocol | `deep-dive` 18 Marvel, `image-forensics` 14 CS | Depth, manipulation report, provenance, restored breach origin and verification decision |
| R4 · System Restoration | `access-network` 3 CS, `dijkstra` 11 CS, `evidence-seal` 6 CS | Reconstructed graph, route and cost, evidence-backed accusation and seal |

Maximum 100 points, split 50 Marvel and 50 CS. v3 round targets are 11/11/13/12 minutes. Timestamp normalization is part of topological sort, whose evaluator checks edges and accepts all valid orders. Deep Dive has four individually timed open responses with fixed rarity tiers, alias matching, a review queue for unlisted answers and an 18-point cap. The suspect file's current hash gates the image lab. ELA, noise residuals, and FFT are corroborating clues about manipulation and provenance. Dijkstra validates the settle and relax sequence from the selected start, then validates the final route and cost against the true breach origin. The seal reuses the Wordle codeword. v3 omits Round 0 and the schematic viewer.

Assign each participant to Set A, B or C server-side. Balance automatic assignments and allow audited organiser overrides before gameplay begins. An organiser opens gameplay after participants sign in and reach the lobby. Each participant starts independently, with the round clock starting at its first puzzle. Each set has a fixed culprit. Three binary presentation decisions produce eight histories per set.

| Decision | Opening consequence |
| --- | --- |
| Preserve original or divergent timeline | R2 archive starts by timestamp or reality divergence |
| Isolate anomalous records or retain complete archive | R3 opens with a quarantine or unified archive report |
| Verify source or verify content | R4 starts with a provenance-oriented or findings-oriented map |

All histories retain essential evidence, equivalent scoring opportunities and the same final objective. Persist recovered evidence and all three decisions in the journal.

## Policy and content still to confirm

- Store policy per event with an immutable version assigned at start. The private `EventPolicy` schema is in `backend/app/schemas/policy.py`. Require a complete policy for all rounds and puzzles before an event starts. Configure attempt limits, hint costs and availability, assistance penalties, timeout action/credit, timer durations, leaderboard visibility and operator overrides. Record v3 values as proposed event configuration, including hint costs and puzzle-specific caps. Keep gate recovery available under every valid configuration.
- v3 tie-break order is score, Dive depth, elapsed time, then hints. Confirm how to resolve complete ties, how review changes affect finalized scores, and which clock metric counts during pauses.
- Confirm Deep Dive fractional rounding, Dijkstra per-step allocation and Wordle starting-clue charge semantics. Use one integer rounding rule per evaluator and test caps and category totals.
- Obtain v2 carryover metadata tables and Deep Dive tier lists, complete fact-checks and approved forensic assets, then verify all three sets through real evaluators across all 24 set/history combinations. Run two cold rehearsals and a concurrent load rehearsal before event day.
