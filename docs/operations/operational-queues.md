# Remote queue review

White List operational queues runs after the main transform, on selected manifest or reuse request changes and via manual dispatch on main. It reads both shards of one completed attempt, even if a separate SQL step failed. Only matching reports verified against the current robot revision and selector qualify. A blocked stage fails the job after the other checks run. Wait for fresh evidence if revisions differ.

Read the job log for coverage actions, reuse states, refresh digests and the five Pages hashes. Private drafts expire with the runner. Reproduce them from the identified inputs for documentary review under [archive delivery](archive-delivery.md). This job cannot push, release, approve or export private data. A successful readback of an unchanged selector counts as zero. Follow the existing reviewed candidate, selection and Pages workflows and compare the public data before crediting any delivery.

The transform emits `coverage_census` only on its robot-triggered
`workflow_run` event. A source-only push may produce readiness without a
census. On such a trigger (or a queue-only push/manual dispatch), select the
latest completed robot-triggered transform, logging its run, attempt and head
SHA. Require ancestry and unchanged data, scripts and interpretation inputs
(the queue runner and standalone Vercelli source-only preflight are not refresh
inputs). Still require one attempt, exact current robot revision, selector and
verified report; never splice reports across attempts or fall back from a failed
robot-triggered census. Changed inputs block refresh until the next ordinary
sweep. This is read-only recovery, not another transform or release.

### Unassigned replacement discovery

When the replacement check stops at `review_link_labels`, it may report `unassigned_candidate_metadata`: two distinct, current discovery SHA-256/size metadata records linked exactly once from verified landing pages. This is diagnostic only: no attachment readback, assigned population, edition date, pair-for-review credit, or approval. A filename is not a role. No URLs, labels, capture IDs or row data are emitted. Missing, stale, redirected, repeated or conflicting evidence stays blocked. Use the same robot revision for subsequent protected documentary review; do not trigger a replay solely to populate this field.

### Replacement receipts for selected pairs

Keep each approved source active. After the protected census confirms the two
roles on the authority page, include both new, distinct, reviewed attachment
pins in reviewed_capture_bindings.json with replaces_sha256 set to each
selected predecessor. A change to either baseline retires the pair. A pin
change runs the existing acquisition worker for the changed authorities.
A fresh, direct, uniquely labelled response must match a prior discovery.
Preserve the discovery and create a distinct series receipt. No date, parser
result, approval or public data follows from enrolment.

Brescia, 21 December 2026. [Protected census](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50763948614/job/156650074931)
at robot revision dcdeed10070677b0d2c3c34899576d0c913a73b9 associates both
distinct attachments with the [Prefecture page](https://prefettura.interno.gov.it/it/prefetture/brescia/evidenza/white-list).
Both labels give 15 December, with 298430 and 107571 bytes archived for
listed and applicant populations. The dates still require review against
these originals. Keep the 10 September selection until national replay,
reuse review, selection and live verification succeed.
