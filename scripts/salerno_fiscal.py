"""Private fiscal replay of the authenticated Salerno table history."""
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path

import depth_salerno
from white_list_archive.publishing import companies, documentary_depth as depth, presences
from white_list_archive.semantic.fiscal_audit import measure
from white_list_archive.storage.private_observations import save_snapshot

# Protected history receipt, run 52286277532 / job 161698447137.
HISTORY = "fa4f4d4c93181be5bbb6a443f6be8783e3f083264ddb8dfa15a3f457ccf740f8"


def restore(store):
    stream = store.client.get_object(Bucket=store.config.bucket,
                                     Key=f"history/v1/source/{HISTORY}.json.gz")["Body"]
    try:
        with gzip.GzipFile(fileobj=stream) as file:
            body = file.read(16000001)
    finally:
        stream.close()
    if len(body) > 16000000 or sha256(body).hexdigest() != HISTORY:
        raise ValueError("Salerno history mismatch")
    history = json.loads(body)
    if (history["authority"] != "salerno" or history["observed_on"] != "2026-12-26"
            or len(history["receipts"]) != 136):
        raise ValueError("Unexpected Salerno provenance")
    return history["tables"]


def project(tables, groups):
    sectors = [[tuple(row) for row in table] for table in tables["sectors"]]
    applications = [tuple(row) for page in tables["applications"] for row in page]
    if (tuple(map(len, sectors)) != depth_salerno._SECTOR_ROWS
            or len(tables["applications"]) != 53 or len(applications) != 2119):
        raise ValueError("Salerno source shape changed")
    positions, research = [], []
    depth_salerno._reconcile(sectors, applications, positions=positions, spacing=True,
                             contextual=True, research=research)
    original = companies.encode(sorted(positions, key=companies.encode))
    if len(original) != depth.SALERNO_BYTES or companies.digest(original) != depth.SALERNO_SHA:
        raise ValueError("Salerno projection drift")
    records = []
    for item in research:
        group = groups[item["role"]]
        code = item["identifier_field_raw"]
        if item["role"] == "listed" and item["listing_cell"] != code:
            raise ValueError("Salerno fiscal discrepancy")
        records.append(dict(item, authority_key="salerno", register_key=group["register_key"],
                            source_key=group["source_key"], reference_date=group["reference_date"],
                            population_scope=group["population_scope"], identifiers=[code]))
    if (Counter(r["source_key"] for r in records) != depth.SALERNO_ROWS
            or len({r["ordinal"] for r in records}) != len(records)
            or len({r["identifier_field_raw"] for r in records}) != len(records)):
        raise ValueError("Salerno reconciliation drift")
    return records


def replay(store):
    selected = json.loads(presences.exports(Path("data/publication"))["presenze.json"])
    current = [s for s in selected["series"] if s["authority_key"] == "salerno"]
    groups = {s["population_scope"]: s for s in current}
    if len(current) != 2 or groups != {s["population_scope"]: s for s in depth.groups("salerno")}:
        raise ValueError("Salerno selection changed")
    records = project(restore(store), groups)
    digest = save_snapshot(store, dict(schema_version=1, history=HISTORY, records=records,
                                        publication_approved=False))
    roles = {k: measure([r for r in records if r["role"] == k]) for k in groups}
    return records, dict(roles=roles, combined=measure(records), verified_sha256=digest)
