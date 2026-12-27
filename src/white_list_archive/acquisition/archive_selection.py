"""Resolve a reviewed request against an exact, frozen robot-state index.

The index supplies capture IDs, never the originals or an approval. Only a
verified capture catalogue record and its independently read ContentObject can
enter a frozen release. Nothing here accesses live URLs or a database.
"""
from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path
import re

from white_list_archive.publishing.frozen_release import PUBLIC_PROJECTOR_REVISION
from white_list_archive.publishing.public_national_registry import _bundle_digest
from white_list_archive.storage.capture_catalogue import capture_record_key

from .auto_transform import _MAX_BYTES, _capture_timestamp_utc, _resource_urls, _verified_capture

SERIES = Path(__file__).resolve().parents[3] / "data/source_registry/source_series_inventory.csv"


def _reviewed_series():
    with SERIES.open(encoding="utf-8", newline="") as stream:
        series = list(csv.DictReader(stream))
    indexed = {s["source_series_key"]: s for s in series}
    if len(indexed) != len(series):
        raise ValueError("Ambiguous reviewed source inventory")
    return indexed


def _capture_before_publication(robot, resource, source, key):
    """Only a new, source-keyed record for the exact check can enter replay."""
    at = robot.get("checked_at")
    if (not at or robot.get("last_successful_check_at") != at
            or resource.get("last_checked_at") != at
            or resource.get("resolved_url") != source["resource_url"]
            or resource.get("sha256") != source["sha256"]
            or resource.get("archived_sha256") != source["sha256"]
            or resource.get("source_keys") != [] or not isinstance(resource.get("capture_history"), list)
            or not isinstance(resource.get("reviewed_capture_history"), list)):
        raise ValueError("Missing or unbound reviewed resource")
    events = [entry for entry in resource["reviewed_capture_history"] if entry.get("checked_at") == at]
    if len(events) != 1:
        raise ValueError("Missing or duplicate acquisition binding")
    event = events[0]
    start = _capture_timestamp_utc(at)
    instant = _capture_timestamp_utc(event.get("captured_at"))
    if (start is None or instant is None or not start <= instant <= start + timedelta(seconds=150)
            or event.get("source_key") != key or event.get("reference_date") is not None
            or event.get("population_scope") != source.get("population_scope")
            or event.get("byte_size") != resource.get("byte_size")
            or any(row.get("capture_id") == event.get("capture_id") for row in resource["capture_history"])):
        raise ValueError("Acquisition binding does not match the reviewed series")
    return events


def _indexed_capture(robot, key, member, reference):
    """Choose the latest compatible exact check independently of list order."""
    url = member["resource_url"]
    resource = robot["resources"].get(url)
    if isinstance(resource, dict) and resource.get("role") in ("landing", "candidate"):
        history = _capture_before_publication(robot, resource, member, key)
    elif (not isinstance(resource, dict) or resource.get("role") != "source"
            or not isinstance(resource.get("source_keys"), list)
            or resource["source_keys"].count(key) != 1
            or not isinstance(resource.get("capture_history"), list)):
        raise ValueError("Missing or unbound reviewed resource")
    else:
        history = resource["capture_history"]
    matches = {}
    for entry in history:
        if entry.get("source_key") != key or entry.get("sha256") != member["sha256"]:
            continue
        if entry.get("reference_date") not in (None, reference) or entry.get("captured_at") is None:
            # A legacy UUID without a trustworthy capture time is not a candidate.
            continue
        instant = _capture_timestamp_utc(entry["captured_at"])
        size = entry.get("byte_size")
        if (instant is None or type(size) is not int or not 0 < size <= _MAX_BYTES
                or entry.get("http_status") != 200 or not entry.get("content_type")
                or ("byte_size" in member and member["byte_size"] != size)):
            raise ValueError("Invalid reviewed capture metadata")
        capture_record_key(entry)  # Reject invalid source and UUID before any provider I/O.
        if instant.date().isoformat() < reference:
            continue
        identity = entry["capture_id"]
        if identity in matches:
            raise ValueError("Ambiguous capture identity in reviewed history")
        matches[identity] = (instant, entry)
    if not matches:
        raise ValueError("No compatible archived check for the reviewed source")
    selected = max(matches, key=lambda uid: (matches[uid][0], uid))
    return matches[selected][1]


def _verified_resource(store, source, label, url, entry):
    # This is the same catalogue, receipt and byte-readback boundary used by
    # the protected transformer. Never substitute another check after failure.
    capture, receipt, body = _verified_capture(store, {"url": url, "state": entry})
    if (any(capture.get(field) != entry.get(field) for field in
            ("reference_date", "content_type", "http_status"))
            or _capture_timestamp_utc(capture["captured_at"]) != _capture_timestamp_utc(entry["captured_at"])):
        raise ValueError("Immutable capture provenance conflicts with the index")
    if source["authority_key"] == "taranto":
        from .release_readiness import explicit_update_date
        if explicit_update_date(body, capture["captured_at"]) != source["reference_date"]:
            raise ValueError("Taranto original does not carry the reviewed update date")
    return dict(label=label, capture=capture, catalogue=receipt, reviewed_resource_url=url,
                source_reference_date=source["reference_date"])


def select_archive_inputs(request, state, store):
    """Return schema-2 source bindings for select_verified_release, or fail closed."""
    sources, changes, versions = request["config"]["sources"], request["changes"], request["parser_versions"]
    keys = [source["source_key"] for source in sources]
    if (not keys or len(set(keys)) != len(keys) or set(keys) != set(changes) or set(keys) != set(versions)
            or type(state.get("schema_version")) is not int or state["schema_version"] != 1
            or not isinstance(state.get("robots"), dict)):
        raise ValueError("Inconsistent reviewed source scopes or invalid robot index")

    oristano = [s for s in sources if s['authority_key'] == 'oristano']
    if any(s['parser'].startswith('oristano_ods_') for s in oristano):
        from .oristano_intake import verify_edition
        verify_edition(oristano, state['robots']['oristano'], store)
    selective = [s for s in sources if s['parser'].startswith('selective_')]
    if selective:
        from ..parsers.selective import config, ROLES, version
        key = selective[0]['authority_key']
        day = selective[0]["reference_date"]
        if (len(sources) != 2 or not all(config(key, role, day) in selective for role in ROLES)
                or any(versions[s["source_key"]] != version(s) for s in selective)):
            raise ValueError("Both pinned populations required")
        if key == 'oristano':
            from .oristano_intake import verify_edition
            from ..parsers.oristano_ods import config as original
            verify_edition([original(role) for role in ROLES], state['robots'][key], store)
    inventory = _reviewed_series()
    plan, capture_ids = [], set()
    for source in sources:
        key, authority = source["source_key"], source["authority_key"]
        series = inventory.get(key)
        robot = state["robots"].get(authority)
        if (not series or any(series[field] != source[field] for field in ("authority_key", "population_scope"))
                or not isinstance(robot, dict) or robot.get("authority_key") != authority
                or robot.get("population_mapping_reviewed") is not True):
            raise ValueError("Unreviewed source, population or authority binding")
        reference = source["reference_date"]
        if (not isinstance(reference, str) or date.fromisoformat(reference).isoformat() != reference
                or any(source[f] != changes[key][f] for f in ("parser", "sha256", "reference_date"))
                or not isinstance(source["parser"], str) or not source["parser"].strip()
                or not isinstance(versions[key], str) or not versions[key].strip()):
            raise ValueError("Inconsistent reviewed parser, digest or source date")

        urls = _resource_urls(source)
        members = source.get("resources")
        if members is not None:
            if _bundle_digest({label: item["sha256"] for label, item in members.items()}) != source["sha256"]:
                raise ValueError("Reviewed bundle identity differs from its member hashes")
        elif not re.fullmatch("[0-9a-f]{64}", source["sha256"]):
            raise ValueError("Every source must pin its original, including semantic approvals")
        parts = []
        for label, url in sorted(urls.items()):
            member = source if members is None else members[label]
            entry = _indexed_capture(robot, key, member, reference)
            if entry["capture_id"] in capture_ids:
                raise ValueError("Each resource requires a distinct capture")
            capture_ids.add(entry["capture_id"])
            parts.append((label, url, entry))
        plan.append((source, parts))

    return [
        dict(source_key=source["source_key"],
             parser_revision=f"{source['parser']}@{versions[source['source_key']]}",
             projector_revision=PUBLIC_PROJECTOR_REVISION,
             resources=[_verified_resource(store, source, *part) for part in parts])
        for source, parts in plan
    ]
