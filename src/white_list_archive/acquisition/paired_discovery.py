"""Reconcile two unbound attachment captures with their archived official page.

Only the existing protected readiness worker reads the originals. Capture IDs
and receipt digests stay in its private report. No series is reassigned here.
"""
from datetime import timedelta

from . import auto_transform as transform
from .dec03_landing_review import CURRENT_PINS, PINS, review_html
from .late_november_pdf_preflight import _SAVONA_LANDING_VARIANTS, savona_landing_pair

MARKER = "Verify paired discovery captures for the national coverage review"
# Pinned observation instants, independently of any administrative dates.
WINDOWS = {
    "reggio-calabria": (PINS["reggio-calabria"], "2026-12-03T04:05:58.767345+00:00"),
    "rieti": (PINS["rieti"], "2026-12-03T04:07:03.822669+00:00"),
    "rovigo": (CURRENT_PINS["rovigo"], "2026-12-04T05:33:14.314193+00:00"),
    "savona": (savona_landing_pair(*next(
        row[1:] for row in _SAVONA_LANDING_VARIANTS if row[1] == "485"
    )), "2026-11-30T20:28:03.865223+00:00"),
    "vicenza": (CURRENT_PINS["vicenza"], "2026-12-04T05:32:53.420115+00:00"),
}
# Existing territorial robot budget. Proximity never establishes a reference date.
BUDGET = timedelta(seconds=150)


def _entry(resources, key, role, pin, start):
    url, digest, size = pin
    resource = resources[url]
    if resource["role"] != ("landing" if role == "landing" else "candidate"):
        raise ValueError("Unexpected capture role")
    matches = []
    end = start if role == "landing" else start + BUDGET
    for event in resource["capture_history"]:
        if (event.get("sha256") != digest or event.get("byte_size") != size
                or event.get("source_key") != key + "-robot-discovery"):
            continue
        instant = transform._capture_timestamp_utc(event.get("captured_at"))
        if instant is not None and start <= instant <= end:
            matches.append(event)
    if len(matches) != 1 or matches[0].get("http_status") != 200:
        raise ValueError("No unique successful pinned capture")
    return {"url": url, "state": matches[0]}


def _verify(store, entry):
    # This shared reader verifies source, URL, UUID, size, SHA, immutable
    # manifest/receipt and full original. Also bind the claimed check time.
    manifest, receipt, raw = transform._verified_capture(store, entry)
    if any(manifest[field] != entry["state"][field] for field in
           ("captured_at", "reference_date", "http_status", "content_type")):
        raise ValueError("Check metadata disagrees with catalogue")
    return raw, {field: receipt[field] for field in
                 ("capture_id", "catalogue_record_sha256", "sha256", "byte_size")}


def audit(state, store):
    """Return bounded private receipts and a separate closed public projection."""
    private, results = {}, []
    for key, ((landing, attachments), observed_at) in WINDOWS.items():
        start = transform._capture_timestamp_utc(observed_at)
        private[key] = {}
        outcomes, anchors = {}, {}
        pins = [("landing", landing)] + [(row[0], row[1:4]) for row in attachments]
        for role, pin in pins:
            outcomes[role] = "index_unresolved"
            try:
                robot = state["robots"][key]
                if state["schema_version"] != 1 or robot["authority_key"] != key:
                    continue
                entry = _entry(robot["resources"], key, role, pin, start)
                outcomes[role] = "archive_unverified"
                raw, proof = _verify(store, entry)
                private[key][role] = {**proof, "captured_at": entry["state"]["captured_at"]}
                outcomes[role] = "verified"
                if role == "landing":
                    anchors = {item["population"]: item for item in
                               review_html(raw, landing[0], attachments)}
            except Exception:
                # A failed page analysis leaves any successful readback intact.
                # Never emit provider messages or source values.
                continue
        roles = {"listed", "applicant"}
        unique = (set(anchors) == roles and all(
            item["matched_exact_attachment_anchors"] == 1
            and item["conflicting_population_labels"] == 0 for item in anchors.values()))
        linked = (set(outcomes) == roles | {"landing"} and unique
                  and all(v == "verified" for v in outcomes.values()))
        labelled = linked and all(item["population_label_matches"] == 1 for item in anchors.values())
        results.append({"authority": key, "capture_outcomes": outcomes,
                        "both_links_and_captures_verified": linked,
                        "both_population_labels_verified": labelled})
    summary = {"scope": "paired_discovery_capture_review", "results": results,
               "verified_captures": sum(len(rows) for rows in private.values()),
               "expected_captures": 3 * len(WINDOWS),
               "edition_approved": False, "parser_binding_approved": False,
               "privacy_approved": False, "publications": 0}
    return private, summary
