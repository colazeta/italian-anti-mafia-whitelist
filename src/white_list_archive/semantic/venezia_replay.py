"""Private source cells for Venezia, joined only on the verified physical locator."""
import json
from pathlib import Path

from white_list_archive.publishing import documentary_depth as depth, presences
from white_list_archive.publishing.publication_handoff import records_digest
from white_list_archive.semantic.fiscal_audit import measure
from white_list_archive.storage.private_observations import save_snapshot

STEM = "venezia-2026-12-18"


def project(rows, cells, expected):
    from white_list_archive.acquisition.venezia_intake import _compact, _ID
    selected = []
    remaining = dict(cells)
    for row in rows:
        locator = row["source_fields"]["physical_locator"]
        if locator not in remaining:
            continue
        name, raw = remaining.pop(locator)
        token = _compact(raw)
        if (not name.strip() or not _ID.fullmatch(token)
                or row.get("identifier_field_raw") not in ("", token)
                or row.get("name") not in ("", " ".join(name.split()))):
            raise ValueError("Venezia identity disagreement")
        selected.append(dict(row, name=name, identifier_field_raw=raw, identifiers=[token]))
    if remaining or len(selected) != expected or len(cells) != expected:
        raise ValueError("Unmatched Venezia source cells")
    return selected


def replay(store, folder=Path("data/publication")):
    from white_list_archive.parsers import venezia_selective

    trial = json.loads((folder / "archive_trials" / (STEM + ".json")).read_bytes())
    proof = json.loads((folder / "documentary" / (STEM + ".json")).read_bytes())
    pin = json.loads((folder.parents[1] / "docs/publication/societa/editions" / (STEM + ".json")).read_bytes())
    expected = depth.venezia_proof_counts(proof, trial, pin)
    national = json.loads(presences.exports(folder)["presenze.json"])
    current = {s["source_key"]: s for s in national["series"] if s["authority_key"] == "venezia"}
    records, reports = [], {}
    for cfg in trial["config"]["sources"]:
        key, role = cfg["source_key"], cfg["population_scope"]
        if current[key] != depth.venezia_source(key):
            raise ValueError("Venezia series drift")
        raw = store.read_digest_verified(cfg["sha256"])
        cells = {}
        rows, counts = venezia_selective.read(raw, cfg, source_cells=cells)
        if (counts != proof["roles"][role]["partition"]
                or records_digest(rows) != trial["changes"][key]["records_sha256"]):
            raise ValueError("Venezia partition drift")
        selected = project(rows, cells, expected[key])
        reports[key] = measure(selected)
        records.extend(selected)
    if set(reports) != set(depth.VENEZIA_COUNTS) or len(records) != 1750:
        raise ValueError("Incomplete Venezia pair")
    digest = save_snapshot(store, dict(schema_version=1, trial=depth.VENEZIA_TRIAL,
                                        proof=depth.VENEZIA_PROOF_SHA, records=records,
                                        publication_approved=False))
    return records, dict(series=reports, combined=measure(records), verified_sha256=digest)
