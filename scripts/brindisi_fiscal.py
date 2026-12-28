"""Private, read-back verified supplement for the selected 18 December pair."""
from collections import Counter
import json
from pathlib import Path
import re
import tempfile

from white_list_archive.parsers import brindisi_december as parser
from white_list_archive.publishing import companies, presences
from white_list_archive.publishing.public_contract import public_record
from white_list_archive.publishing.publication_handoff import records_digest
from white_list_archive.semantic.fiscal_audit import NUMBER, measure, valid_cf
from white_list_archive.storage.private_observations import save_snapshot

STEM = "brindisi-2026-12-18"
# Logical observations, contributing rows, and rows without a single parser token.
EXPECTED = {"brindisi-listed": (418, 845, 2), "brindisi-applicants": (30, 30, 8)}


def selection(folder):
    trial = json.loads((folder / "archive_trials" / (STEM + ".json")).read_bytes())
    if presences.fingerprint(trial) != presences.SELECTION[STEM]:
        raise ValueError("Brindisi trial drift")
    current = json.loads(presences.exports(folder)["presenze.json"])
    series = [r for r in current["series"] if r["authority_key"] == "brindisi"]
    if len(series) != 2 or {r["source_key"] for r in series} != EXPECTED.keys():
        raise ValueError("Incomplete Brindisi selection")
    for item in series:
        key = item["source_key"]
        cfg, = [s for s in trial["config"]["sources"] if s["source_key"] == key]
        change = trial["changes"][key]
        if (item["digest_basis"] != "raw" or item["date_basis"] != "source_reference"
                or any(item[k] != cfg[k] for k in ("register_key", "population_scope", "reference_date", "sha256"))
                or cfg["sha256"] != change["sha256"] or item["presences"] != EXPECTED[key][0]
                or change["count"] != item["presences"]):
            raise ValueError("Unexpected Brindisi scope")
    return trial


def cell(words, box):
    if not box:
        return ""
    left, top, right, bottom = box
    inside = [w for w in words if left <= (w[0]+w[2])/2 < right and top <= (w[1]+w[3])/2 < bottom]
    return " ".join(w[4] for w in sorted(inside, key=lambda w: (round(w[1], 1), w[0])))


def compact(value):
    return "".join(value.upper().split())


def review(row, views):
    """Only join spacing when a second reader sees a single intact token in the same cell."""
    raw, tokens = row["identifier_field_raw"], row["identifiers"]
    name, value = compact(row["name"]), compact(raw)
    aligned = bool(views and name and value and all(
        compact(v["name"]) == name and compact(v["identifier"]) == value for v in views))
    if len(tokens) == 1:
        reason = "single"
    elif tokens:
        reason = "multiple"
    elif re.fullmatch(r"[0-9]{9}", raw):
        reason = "nine_digits"
    elif not aligned:
        reason = "reader_disagreement"
    elif (all(v["identifier"].upper() == value for v in views)
          and ((NUMBER.fullmatch(value) and companies.valid_number(value)) or valid_cf(value))):
        return dict(row, identifiers=[value]), "verified_spacing", aligned
    elif raw.isascii() and raw.isdigit():
        reason = "other_numeric_length"
    else:
        reason = "raw_unresolved"
    return row, reason, aligned


def audit(rows, locations, pages):
    aligned, decisions, projected, evidence = 0, Counter(), [], {}
    for row in rows:
        locator = row["record_locator"]
        places = locations[locator]
        if not places:
            raise ValueError("Missing Brindisi location")
        views = [{key: cell(pages[p["page"]-1], p[key]) for key in ("name", "identifier")}
                 for p in places]
        result, reason, agree = review(row, views)
        decisions[reason] += 1
        aligned += int(agree)
        projected.append(result)
        evidence[locator] = dict(locations=places, independent_cells=views, aligned=agree,
                                 decision=reason, parser_identifiers=row["identifiers"])
    return projected, evidence, dict(measure(projected), aligned=aligned, decisions=dict(decisions))


def read(body, cfg, change):
    import pymupdf
    key = cfg["source_key"]
    n, physical, exceptional = EXPECTED[key]
    locations = {}
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / (key + ".pdf")
        path.write_bytes(body)
        batch = parser.parse(path, cfg, private_locations=locations)
    rows = [public_record(r) for r in batch.records]
    unique = {(entry["page"], entry["grid"]) for group in locations.values() for entry in group}
    if (len(rows) != n or len(locations) != n or len(unique) != physical
            or sum(map(len, locations.values())) != physical
            or records_digest(rows) != change["records_sha256"]
            or dict(Counter(r["source_status"] for r in rows)) != change["statuses"]
            or sum(len(r["identifiers"]) != 1 for r in rows) != exceptional):
        raise ValueError("Brindisi row balance drift")
    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != len(parser.PINS[key][3]):
            raise ValueError("Brindisi page count drift")
        pages = [page.get_text("words") for page in doc]
    selected, evidence, report = audit(rows, locations, pages)
    report.update(physical=physical, statuses=change["statuses"],
                  missing_application_dates=batch.diagnostics["missing_application_dates"])
    return selected, evidence, report


def replay(store, folder=Path("data/publication")):
    trial = selection(folder)
    records, trace, reports = [], {}, {}
    for cfg in trial["config"]["sources"]:
        key = cfg["source_key"]
        body = store.read_digest_verified(cfg["sha256"])
        rows, evidence, reports[key] = read(body, cfg, trial["changes"][key])
        records.extend(rows)
        trace.update(evidence)
    if len(records) != len(trace) or len(trace) != 448 or set(reports) != EXPECTED.keys():
        raise ValueError("Incomplete Brindisi pair")
    digest = save_snapshot(store, dict(schema_version=1, trial=presences.SELECTION[STEM],
                                        reader="brindisi-fiscal-v1", records=records,
                                        evidence=trace, publication_approved=False))
    return records, dict(series=reports, combined=measure(records), verified_sha256=digest)
