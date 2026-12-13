"""Test reviewed pairs against discovery and series receipts without inferring an edition."""
from __future__ import annotations

from . import rotating_coverage as rotation
from .archive_selection import _capture_before_publication
from .landing_drift import compare
from ..storage.capture_catalogue import capture_record_key


def current(robot, report, pin):
    authority, url = robot["authority_key"], pin["url"]
    start = rotation.transform._capture_timestamp_utc(report.get("checked_at"))
    if (start is None or report.get("authority_key") != authority or pin["authority_key"] != authority
            or report.get("status") not in {"baseline", "changed", "unchanged"}
            or report["checked_at"] != report.get("last_successful_check_at")):
        raise ValueError("Incomplete source check")
    role = "landing" if url in robot["landing_pages"] else "candidate"
    discovery = rotation._entry(report, url, role, start)
    if not discovery or report["resources"][url].get("resolved_url") != url:
        raise ValueError("Unbound discovery")
    return discovery


def indexed_pair(robot, report):
    """Metadata for scheduling only. Never return an orphan, retained or mixed-check pair."""
    if report.get("population_mapping_reviewed") is not True:
        raise ValueError("Intake has not matched both sources")
    ids, pair = set(), {}
    for pin in robot["capture_bindings"]:
        url = pin["url"]
        discovery = current(robot, report, pin)
        resource = report["resources"][url]
        event, = _capture_before_publication(report, resource, dict(pin, resource_url=url), pin["source_key"])
        capture_record_key(event)
        if (url not in report["captured_urls"] or event["sha256"] != pin["sha256"]
                or event["byte_size"] != pin["byte_size"] or event["http_status"] != 200
                or event["content_type"] != discovery["state"]["content_type"]):
            raise ValueError("Reviewed receipt conflicts with discovery")
        ids.update((event["capture_id"], discovery["state"]["capture_id"]))
        pair[pin["population_scope"]] = (discovery, {"url": url, "state": event})
    if len(ids) != 4 or set(pair) != {"listed", "applicant"} or len(robot["capture_bindings"]) != 2:
        raise ValueError("Independent source identities required")
    return pair


def _drift(robot, report, store, proofs):
    differences = {}
    for pin in robot["capture_bindings"]:
        url, scope = pin["url"], pin["population_scope"]
        if url not in robot["landing_pages"]:
            continue
        entry = current(robot, report, pin)
        if entry["state"]["sha256"] == pin["sha256"]:
            continue
        # Compare with an actual previously captured and reviewed original at this URL.
        history = report["resources"][url]["capture_history"]
        previous = [e for e in history if e.get("source_key") == robot["authority_key"]+"-robot-discovery"
                    and e.get("sha256") == pin["sha256"] and e.get("byte_size") == pin["byte_size"]
                    and e.get("http_status") == 200 and e.get("content_type") == entry["state"]["content_type"]
                    and rotation.transform._capture_timestamp_utc(e["captured_at"])
                    < rotation.transform._capture_timestamp_utc(report["checked_at"])]
        old = max(previous, key=lambda e: (e["captured_at"], e["capture_id"]))
        before, proofs[scope+"_before"] = rotation._verify(store, {"url": url, "state": old})
        after, proofs[scope+"_after"] = rotation._verify(store, entry)
        differences[scope] = compare(before, after, scope)
    return differences


def readback(robot, report, store, proofs):
    """Private receipt proof, with a closed summary. No payload, identifier or URL in logs."""
    if not robot.get("capture_bindings"):
        return {"status": "not_enrolled"}
    try:
        if report.get("population_mapping_reviewed") is not True:
            changes = _drift(robot, report, store, proofs)
            return {"status": "html_changed", "comparison": changes} if changes else {"status": "review_pins"}
        pair = indexed_pair(robot, report)
        for scope, (discovery, reviewed) in pair.items():
            first, proofs[scope+"_discovery"] = rotation._verify(store, discovery)
            second, proofs[scope+"_receipt"] = rotation._verify(store, reviewed)
            if first != second:
                raise ValueError("Discovery and new series capture disagree")
        return {"status": "receipts_verified"}
    except Exception:
        return {"status": "readback_unverified"}
