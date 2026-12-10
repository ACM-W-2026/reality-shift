# Round 3 implementation status

This branch is work in progress and does not implement Round 3 gameplay. The
standalone Deep Dive rules module is not registered with the engine. Do not
use it as a production evaluator or merge this branch as a finished feature.

The inspected image package identifies itself as a first-pass draft and omits
calibration artwork and restored origin panels. Its private provenance and
mask material must remain outside Git and the frontend build. Confirm the
final private release and asset mapping with the content owner.

The current review adapter prevents referral components from being awarded on
submission. Organiser approval adds a fixed component and depth; rejection
adds nothing. Implementing provisional raw credit requires a coordinated,
transactional engine/operations change to replace that credit exactly once and
recompute the capped score from total raw depth, including after recovery.

Remaining work includes both evaluators and their public projections, timed
question progression and review reconciliation, the image workspace and
private mask validation, protected asset delivery, provenance and Round 4
handoffs, recovery, private pack integration and end-to-end verification.
The score helper uses nonnegative integer half-up rounding pending organiser
confirmation of the event-wide rounding policy.
