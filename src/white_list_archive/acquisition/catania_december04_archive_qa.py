"""Read-only source preflight for two archived Catania XLSX candidates labelled 4 December.

The filename date is a discovery hint, not an approved edition/reference date.
Reuse the reviewed provisional physical parser and its fail-closed, aggregate-only
diagnostic, but never modify the 13 November pins the 20 November pins, or approved 6 November release.
No new writer, network acquisition, SourceEdition or public promotion.
"""
from __future__ import annotations

import json

from white_list_archive.acquisition.catania_november13_archive_qa import (
    _unknown,
    audit_primary_archive,
)

# Both bytes were captured in the existing robot pipeline and have matching
# sha256 / archived_sha256 in robot-state@f060de76b79d97c80f936dc14d4270c891e162b9.
# The protected reader must independently retrieve and SHA-verify both originals.
PINS = (
    ("catania-listed", "listed",
     "11c4da4c4358fd1574e8e637d258b7317fa1d1c7736ec1eabc62c01763b3faa5"),
    ("catania-applicants", "applicant",
     "c99f6a94d9e13f2f7ee4e1b9f3d7394921e21d0880cfa3386af118676dd52f81"),
)
ROBOT_STATE_REVISION = "f060de76b79d97c80f936dc14d4270c891e162b9"
SCOPE = "catania_2026_12_04_filename_candidate_source_only"


def audit_archived_pair(store, *, parser=None):
    """Retain the original contract, replacing only the two candidate byte pins."""
    kwargs = {"pins": PINS}
    if parser is not None:
        kwargs["parser"] = parser
    result = audit_primary_archive(store, **kwargs)
    if (
        result.get("checked_pins") != 2
        or result.get("review_only") is not True
        or result.get("capture_catalogue_verified_by_this_probe") is not False
        or result.get("date_attribution_or_edition_approved") is not False
        or result.get("postgresql_writes") != 0
        or result.get("public_promotions") != 0
        or {(item.get("source_key"), item.get("population")) for item
            in result.get("results", [])}
        != {(key, pop) for key, pop, _ in PINS}
    ):
        raise ValueError("Catania archived-pair review boundary mismatch")
    result["scope"] = SCOPE
    result["robot_discovery_revision"] = ROBOT_STATE_REVISION
    return result


def _unavailable():
    return {
        "schema_version": 1,
        "scope": SCOPE,
        "robot_discovery_revision": ROBOT_STATE_REVISION,
        "review_only": True,
        "checked_pins": 2,
        "primary_originals_verified": 0,
        "provisional_extractions": 0,
        "results": [_unknown(key, population) for key, population, _ in PINS],
        "capture_catalogue_verified_by_this_probe": False,
        "date_attribution_or_edition_approved": False,
        "postgresql_writes": 0,
        "public_promotions": 0,
    }


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    try:
        config = StoreConfig.from_env()
        report = audit_archived_pair(EvidenceStore(client_for(config), config))
    except Exception:
        # Never emit original values, provider paths or source exception strings.
        report = _unavailable()
    print(json.dumps(report, sort_keys=True))
    # Source-only diagnostic; other transform shards report failures separately.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
