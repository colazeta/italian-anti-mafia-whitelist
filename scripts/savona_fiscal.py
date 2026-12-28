"""Reproduce the selected projection before joining original cells by page and row."""
from pathlib import Path
import json

from reggio_emilia_fiscal import fields
from white_list_archive.publishing import presences, documentary_depth as depth
from white_list_archive.publishing.publication_handoff import records_digest
from white_list_archive.semantic.fiscal_audit import measure
from white_list_archive.storage.private_observations import save_snapshot

STEM = "savona-2026-12-23"


def attach(rows, cells, held):
    result = []
    for row, item in zip(rows, cells, strict=True):
        loc = f"page-{item.page}!{item.row}"
        if loc != row["source_fields"]["physical_locator"]:
            raise ValueError("Physical locator drift")
        name, raw = item.cells[1], item.cells[4]
        if (row["name"] and row["name"] != " ".join((name or "").split())) or (
                row["identifier_field_raw"] and row["identifier_field_raw"] != " ".join((raw or "").split())):
            raise ValueError("Physical identity mismatch")
        result.append({**row, "name": name or "", **fields(item.cells, [4]),
                       "reader_review": (item.page, item.row) in held})
    return result


def replay(store, folder=Path("data/publication")):
    from white_list_archive.acquisition import savona_intake as sv
    from white_list_archive.parsers import selective
    trial = json.loads((folder / "archive_trials" / (STEM + ".json")).read_bytes())
    if presences.fingerprint(trial) != depth.SAVONA_TRIAL:
        raise ValueError("Savona trial changed")
    current = json.loads(presences.exports(folder)["presenze.json"])
    selected = {s["source_key"]: s for s in current["series"] if s["authority_key"] == "savona"}
    records, reports = [], {}
    for cfg in trial["config"]["sources"]:
        key, role = cfg["source_key"], cfg["population_scope"]
        change = trial["changes"][key]
        if selected[key] != depth.savona_source(key) or cfg["sha256"] != selected[key]["sha256"]:
            raise ValueError("Unexpected selection")
        raw = store.read_digest_verified(cfg["sha256"])
        rows, _ = selective.read(raw, cfg)
        if len(rows) != change["count"] or records_digest(rows) != change["records_sha256"]:
            raise ValueError("Projection mismatch")
        cells, _ = sv._read(raw, role, sv.edition(cfg["reference_date"]))
        held = set()
        sv._cross_check(raw, cells, held)
        private = attach(rows, cells, held)
        reports[key] = dict(measure(private), reader_review=len(held))
        records.extend(private)
    if (set(reports) != set(depth.SAVONA_COUNTS) or len(records) != 466
            or len({r["record_locator"] for r in records}) != 466):
        raise ValueError("Savona denominator changed")
    digest = save_snapshot(store, dict(schema_version=1, trial=depth.SAVONA_TRIAL,
                                        records=records, publication_approved=False))
    return records, dict(series=reports, combined=measure(records), verified_sha256=digest)
