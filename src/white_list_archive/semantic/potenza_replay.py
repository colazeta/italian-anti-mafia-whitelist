"""Potenza combined observation. The observation day is not an edition date."""
from collections import Counter
import json
from pathlib import Path
import tempfile

from white_list_archive.parsers.potenza_webapp import _text
from white_list_archive.publishing import presences
from white_list_archive.publishing.public_contract import public_record
from white_list_archive.publishing.publication_handoff import records_digest
from white_list_archive.semantic.fiscal_audit import measure
from white_list_archive.storage.private_observations import save_snapshot

STEM = "potenza-2026-12-20"
KEY = "potenza-combined"


def attach_originals(rows, originals):
    """Match the literal combined field by the source's own stable ID."""
    cells = {_text(r["id"]): r["partita_iva_cf"] for r in originals}
    if len(cells) != len(originals) or len(rows) != len(cells):
        raise ValueError("Potenza ID count mismatch")
    result = []
    for row in rows:
        locator = row["source_fields"]["physical_locator"]
        source_id = locator.removeprefix("source-id:")
        if (locator != "source-id:" + source_id or source_id not in cells
                or not row["record_locator"].endswith(":id-" + source_id)):
            raise ValueError("Potenza locator mismatch")
        cell = cells.pop(source_id)
        if not _text(cell) or _text(cell) != row["identifier_field_raw"]:
            raise ValueError("Potenza field mismatch")
        result.append(dict(row, partita_iva_cf_original=cell))
    return result


def replay(store, folder=Path("data/publication")):
    from white_list_archive.publishing import public_national_registry as registry
    trial = json.loads((folder / "archive_trials" / (STEM + ".json")).read_bytes())
    if presences.fingerprint(trial) != presences.SELECTION[STEM]:
        raise ValueError("Unbound Potenza observation")
    cfg, = trial["config"]["sources"]
    change = trial["changes"][KEY]
    national = json.loads(presences.exports(folder)["presenze.json"])
    current, = [s for s in national["series"] if s["authority_key"] == "potenza"]
    if (any(current[k] != cfg[k] for k in ("source_key", "reference_date", "population_scope", "register_key"))
            or current["digest_basis"] != "semantic" or current["sha256"] != cfg["semantic_sha256"]
            or current["presences"] != 1063 or current["date_basis"] != "observation"):
        raise ValueError("Potenza selection changed")
    raw = store.read_digest_verified(cfg["sha256"])
    if len(raw) != 450312:
        raise ValueError("Potenza response length changed")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "potenza.json"
        path.write_bytes(raw)
        batch = registry._parse_source(path, cfg)
        registry._validate_batch(cfg, batch)
    if registry._semantic_digest(batch.records) != cfg["semantic_sha256"]:
        raise ValueError("Potenza content drift")
    projected = registry._adapt_potenza_public_fields(batch, cfg["parser"])
    rows = [public_record(r) for r in projected.records]
    if (len(rows) != change["count"] or records_digest(rows) != change["records_sha256"]
            or Counter(r["source_status"] for r in rows) != change["statuses"]):
        raise ValueError("Potenza row drift")
    records = attach_originals(rows, json.loads(raw)["Records"])
    digest = save_snapshot(store, dict(schema_version=1, trial=presences.SELECTION[STEM],
                                        records=records, publication_approved=False))
    statuses = {k: measure([r for r in records if r["source_status"] == k])
                for k in change["statuses"]}
    return records, dict(statuses=statuses, combined=measure(records), verified_sha256=digest)
