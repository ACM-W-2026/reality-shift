# Round 3 integration

Deep Dive uses four server-timed steps and scores from persisted raw depth.
Unlisted entries receive two provisional depth points. A review replaces that
credit with the selected tier or removes it. The existing review deltas
support signed corrections, so no migration is needed.

The event policy's optional `deep_dive_scoring` setting controls rounding
(`half_up` or `half_even`) and whether unlisted and reviewed credit contributes
to puzzle points (`reconcile` or `exclude_from_score`). Existing event policies
default to half-up and reconciliation. The organiser still needs to confirm
these settings for the live event. The event's existing timeout and assistance
policy controls deductions and credit caps.

Image Forensics unlocks `lab-controls` at calibration and `lab-views` at
comparison. The origin marker uses existing solve/recovery evidence. The
localisation mask is verified and decoded once when loading the assigned pack.
Terminal state uses the manifest's `origin_node_id` and `record_ids` and
preserves the submitted report and private provenance for Round 4.

The recovery hook matches Workstream 09's
`recover_state(context, fallback, *, timed_out)` contract. Integrate the
equivalent engine hook once when combining the branches.
