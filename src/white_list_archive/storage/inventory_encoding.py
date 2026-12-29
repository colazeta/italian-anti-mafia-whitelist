"""Reversible storage representation for a *merged* recovery inventory.

The original v1 report stays authoritative. Only exact robot-state
references may be replaced by indices. The codec has no store or SQL access and
does not validate a recovery claim. The reducer must verify all four shards
before the writer can use this representation.
"""
from __future__ import annotations

import hashlib
import json
import re


_JSON = json.JSONEncoder(sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                         allow_nan=False)
_REVISION = re.compile(r"[0-9a-f]{40}")
_REFERENCE = re.compile(r"git:robot-state:[0-9a-f]{40}:state\.json#([a-z0-9_-]+)")
_INDEXED = "national_recovery_inventory_indexed"
_BOUND_ERROR = "Private inventory report exceeds its raw bound"


def _signature(value: dict, limit: int) -> tuple[int, str]:
    """Hash canonical JSON as a stream, without allocating an expanded body."""
    if type(limit) is not int or limit <= 0:
        raise ValueError("Invalid inventory size limit")
    digest = hashlib.sha256()
    size = 0
    for token in _JSON.iterencode(value):
        data = token.encode("utf-8")
        size += len(data)
        if size > limit:
            raise ValueError(_BOUND_ERROR)
        digest.update(data)
    return size, digest.hexdigest()


def _final_items(report: dict) -> list:
    if (not isinstance(report, dict) or type(report.get("schema_version")) is not int
            or report["schema_version"] != 1
            or report.get("report_kind") != "national_recovery_inventory"):
        raise ValueError("Only a final four-shard inventory can be indexed")
    selection = report.get("robot_selection")
    if (not isinstance(selection, dict) or type(selection.get("verification_shards")) is not int
            or selection["verification_shards"] != 4):
        raise ValueError("Only a final four-shard inventory can be indexed")
    for rev in (report.get("code_revision"), selection.get("robot_state_sha")):
        if not isinstance(rev, str) or not _REVISION.fullmatch(rev):
            raise ValueError("Invalid inventory revision")
    inventory = report.get("inventory")
    if (not isinstance(inventory, dict) or type(inventory.get("schema_version")) is not int
            or inventory["schema_version"] != 1 or not isinstance(inventory.get("metrics"), dict)):
        raise ValueError("Invalid final inventory")
    items = inventory.get("items")
    count = inventory["metrics"].get("denominator_items")
    if (not isinstance(items, list) or type(count) is not int or count != len(items)
            or inventory.get("recovery_search_complete") is not False):
        raise ValueError("Invalid final inventory denominator")
    if not all(isinstance(item, dict) and isinstance(item.get("evidence_refs"), list)
               for item in items):
        raise ValueError("Invalid inventory evidence list")
    return items


def _robot_reference(ref: str, item: dict) -> bool:
    if not isinstance(ref, str):
        raise ValueError("Invalid inventory evidence reference")
    if not ref.startswith("git:robot-state:"):
        return False
    match = _REFERENCE.fullmatch(ref)
    if (not match or item.get("identity_kind") != "capture"
            or match[1] != item.get("authority_key")):
        raise ValueError("Invalid robot-state evidence binding")
    return True


def _map_references(report: dict, convert) -> dict:
    items = []
    for item in _final_items(report):
        refs = item["evidence_refs"]
        items.append({**item, "evidence_refs": [convert(ref, item) for ref in refs]})
    return {**report, "inventory": {**report["inventory"], "items": items}}


def restore_inventory_report(document: dict, *, raw_limit: int) -> dict:
    """Restore a bounded v2 document and verify its original canonical identity."""
    if (not isinstance(document, dict)
            or set(document) != {"schema_version", "report_kind", "v1_bytes", "v1_sha256",
                                 "references", "report"}
            or type(document["schema_version"]) is not int or document["schema_version"] != 2
            or document["report_kind"] != _INDEXED):
        raise ValueError("Invalid indexed inventory envelope")
    _signature(document, raw_limit)
    size, digest = document["v1_bytes"], document["v1_sha256"]
    # The logical union cannot exceed the four bounded shard documents.
    if type(size) is not int or not raw_limit < size <= 4 * raw_limit:
        raise ValueError("Invalid indexed inventory length")
    refs = document["references"]
    if (not isinstance(refs, list) or not refs
            or not all(isinstance(r, str) and _REFERENCE.fullmatch(r) for r in refs)
            or refs != sorted(set(refs))):
        raise ValueError("Invalid inventory reference dictionary")
    used = set()

    def restore(ref, item):
        if type(ref) is int:
            if not 0 <= ref < len(refs):
                raise ValueError("Invalid inventory evidence index")
            used.add(ref)
            _robot_reference(refs[ref], item)
            return refs[ref]
        if _robot_reference(ref, item):
            raise ValueError("Unindexed robot-state reference")
        return ref

    original = _map_references(document["report"], restore)
    if len(used) != len(refs) or _signature(original, size) != (size, digest):
        raise ValueError("Inventory differs from its original canonical report")
    return original


def prepare_inventory_report(report: dict, *, raw_limit: int) -> dict:
    """Keep smaller reports verbatim. Validate a lossless index before writing.

    The storage layer still enforces both raw and gzip bounds and compares both
    byte streams after readback. Its digest identifies the actual stored JSON.
    """
    size, digest = _signature(report, 4 * raw_limit)
    if size <= raw_limit:
        return report
    refs = sorted({ref for item in _final_items(report)
                   for ref in item["evidence_refs"] if _robot_reference(ref, item)})
    if not refs:
        raise ValueError(_BOUND_ERROR)
    indices = {ref: i for i, ref in enumerate(refs)}
    document = {
        "schema_version": 2,
        "report_kind": _INDEXED,
        "v1_bytes": size,
        "v1_sha256": digest,
        "references": refs,
        "report": _map_references(report, lambda ref, _: indices.get(ref, ref)),
    }
    if restore_inventory_report(document, raw_limit=raw_limit) != report:
        raise ValueError("Inventory failed exact round trip")
    return document
