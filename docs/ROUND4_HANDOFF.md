# Round 4 integration handoff

The normal puzzle catalog and lazy frontend dispatch register Access Network, Dijkstra and Evidence Seal. Private JSON remains in the backend content mount.

- Access Network reads weighted `candidates` and private `genuine` and `source`. Its handoff has `edges` and `selected_source`.
- Dijkstra reads private `graph`, `source`, `destination`, `designated_relaxation_checkpoints` and `answer_key`. It recomputes the trace and validates the final tables, settlement states and declared checkpoint updates at load time.
- Evidence Seal reads structured public `cards`, private `required_valid_card_ids` and `culprit`, and the original codeword from Wordle terminal state. Startup checks the image asset checksum and the file, hash fragment, account, timestamp, registry and control record links. Participant views require matching prior state to show the verified image match.

An evaluator can implement `recover_state(context, fallback, *, timed_out)`. The engine passes a copy of the manifest fallback and pre-recovery server state. The evaluator returns terminal state with explicitly selected fields. Evaluators without the hook keep the static fallback. No database migration is required. Round 3 has a parallel adapter in its branch. Reconcile the two adapters when integrating.

The participant workspace shows the completed investigation. The organiser console downloads the extended report for a completed participant through an event-scoped, organiser-only endpoint.
