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


def _table_review(raw, population, captured_at, expected, *, verified_capture=None):
    """Distinguish identical markup from a reconciled physical and dated population."""
    from .la_spezia_archive_preflight import review_source_content
    from .release_readiness import explicit_update_date

    try:
        table = review_source_content(raw, population)
        if table["physical_rows"] != expected:
            return {"status": "inconsistent_row_count"}
        counts = table["counts"]
        residual = table["residual_table_review"]
        try:
            page_marker = explicit_update_date(raw, captured_at)
        except ValueError:
            page_marker = None
        result = dict(status="diagnostic_only", page_update_marker=page_marker, edition_approved=False,
                    header_rows=counts.get("exact_header_rows", 0), blank_rows=counts.get("blank_rows", 0),
                    attributable=counts.get("data_shaped_rows_under_exact_header", 0),
                    unresolved=residual["unresolved_nonblank_rows"],
                    overlap=residual["unresolved_shape_counts"].get("exact_tuple_overlap_with_attributed_rows", 0),
                    other_notes=counts.get("note_other_review_required", 0),
                    outcomes=counts.get("outcome_nonblank_review_required", 0))
        # Only the protected drift path supplies a verified exact capture.
        # This second reader never changes the intake state or approves a source.
        if population == "applicant" and verified_capture is not None:
            try:
                from zoneinfo import ZoneInfo
                from .la_spezia_applicant import inspect_applicant

                instant = rotation.transform._capture_timestamp_utc(verified_capture.get("captured_at"))
                if (instant is None or verified_capture.get("captured_at") != captured_at
                        or verified_capture.get("http_status") != 200):
                    raise ValueError("Unbound capture")
                independent = inspect_applicant(raw, digest=verified_capture.get("sha256"),
                    size=verified_capture.get("byte_size"),
                    observed=instant.astimezone(ZoneInfo("Europe/Rome")).date().isoformat())
                if (independent["physical_rows"] != expected
                        or independent["header_rows"] != result["header_rows"]):
                    raise ValueError("Physical accounts differ")
                result["independent_applicant_review"] = independent
            except Exception:
                result["independent_applicant_review"] = {"status": "unverified", "distribution": False}
        return result
    except Exception:
        return {"status": "unverified"}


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
        if robot["authority_key"] == "la-spezia":
            differences[scope]["physical_review"] = _table_review(
                after, scope, entry["state"]["captured_at"], differences[scope]["after_rows"],
                verified_capture=entry["state"])
    return differences


def readback(robot, report, store, proofs, *, measure=False):
    """Private receipt proof, with a closed summary. No payload, identifier or URL in logs."""
    if not robot.get("capture_bindings"):
        return {"status": "not_enrolled"}
    try:
        if report.get("population_mapping_reviewed") is not True:
            changes = _drift(robot, report, store, proofs)
            return {"status": "html_changed", "comparison": changes} if changes else {"status": "review_pins"}
        pair = indexed_pair(robot, report)
        originals = {}
        for scope, (discovery, reviewed) in pair.items():
            first, proofs[scope+"_discovery"] = rotation._verify(store, discovery)
            second, proofs[scope+"_receipt"] = rotation._verify(store, reviewed)
            if first != second:
                raise ValueError("Discovery and new series capture disagree")
            originals[scope] = second
        result = {"status": "receipts_verified"}
        if measure:
            from .first_edition import inspect
            result["physical"] = inspect(robot, report, store, proofs, originals)
        return result
    except Exception:
        return {"status": "readback_unverified"}
