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
