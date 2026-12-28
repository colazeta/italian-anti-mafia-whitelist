"""Private comparison of physical hypotheses. No administrative inferences."""
from collections import Counter, defaultdict
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import logging
import os
from pathlib import Path
import sys

from review_quarantines_914 import cohort, queue, StoreConfig, EvidenceStore, client_for, refusal
from white_list_archive.parsers import successor_candidates as reader
from white_list_archive.publishing import presences
from white_list_archive.publishing.structural_rows import excluded
from white_list_archive.semantic.ferrara_sections import section_link
from white_list_archive.semantic.fiscal_audit import valid_cf, TOKEN, key
from white_list_archive.storage.private_observations import save_snapshot

PIN = "c4041504b08c77c053cd9984902e7d5708a0b595"
EXPECTED = {"palermo": 474, "pescara": 39, "ferrara": 883, "asti": 487, "frosinone": 275,
            "bolzano-bozen": 1746, "lecco": 23, "cuneo": 27, "imperia": 224, "belluno": 38}


def name(row):
    return " ".join((row.get("name") or "").casefold().split())


def tokens(row):
    raw = row.get("identifier_field_raw") or ""
    parts = {str(x.get("raw_value") if isinstance(x, dict) else x).strip().upper()
             for x in (row.get("identifiers") or [])}
    return parts | set(TOKEN.findall(raw.upper()))


def compare(rows, baseline):
    by_id, by_name, groups = defaultdict(list), defaultdict(set), defaultdict(list)
    for r in baseline:
        for code in tokens(r):
            by_id[code].append(r)
        by_name[name(r)].update(tokens(r) or {""})
    labels = defaultdict(set)
    held = []
    candidate_names = defaultdict(set)
    for row in rows:
        values = {"".join(cell.upper().split()) for cell in row["source_fields"]["fiscal_cells"] if cell.strip()}
        label = name(row)
        for value in values:
            labels[value].add(label)
        if len(values) != 1 or not label:
            held.append(row["record_locator"])
            continue
        code, = values
        if not code.isascii() or not (reader.valid_number(code) or valid_cf(code)):
            held.append(row["record_locator"])
            continue
        candidate_names[label].add(code)
        groups[code, label].append(row["record_locator"])
    counts = dict(rows=len(rows), unresolved=len(held), repeat_rows=0, matched=0,
                  ambiguous=0, unseen=0, groups=len(groups), baseline=len(baseline))
    decisions = []
    for (code, label), locators in groups.items():
        matches = by_id.get(code, [])
        if (len(labels[code]) != 1 or len(candidate_names[label]) != 1 or not baseline or len(matches) > 1
                or any(name(r) != label for r in matches)
                or (label in by_name and by_name[label] != {code})):
            category = "ambiguous"
        elif matches:
            category = "matched"
        else:
            category = "unseen"
        counts[category] += 1
        counts["repeat_rows"] += len(locators)-1
        decisions.append(dict(locators=locators, category=category,
                              prior=[r["record_locator"] for r in matches]))
    if (counts["rows"] != counts["unresolved"] + counts["repeat_rows"] + counts["groups"]
            or counts["groups"] != sum(counts[k] for k in ("matched","ambiguous","unseen"))):
        raise ValueError("Balance")
    return counts, decisions, held


def compare_fiscal_fields(rows, baseline, other, evidence, held, decisions):
    """Adjudicate complete token sets. Never join separate prior locations into a match."""
    by_code, by_name, repeats = defaultdict(set), defaultdict(set), Counter()
    provenance = {loc: d.get("review", d["category"]) for d in decisions for loc in d["locators"]}
    for loc in held:
        if loc in provenance:
            raise ValueError("Overlapping prior decisions")
        provenance[loc] = "held"
    if set(provenance) != set(evidence) or len(provenance) != len(rows) or not baseline:
        raise ValueError("Unbalanced fiscal evidence")
    for row in rows:
        loc = row["record_locator"]
        codes = frozenset(tokens(row) | {v for v in evidence[loc]["values"].values() if v})
        for code in codes:
            by_code[code].add(name(row))
        by_name[name(row)].add(codes)
        repeats[name(row), codes] += 1
    selected = [(r, tokens(r)) for r in baseline]
    elsewhere = [(r, tokens(r)) for r in other]
    counts = Counter()
    for row in rows:
        loc = row["record_locator"]
        item = evidence[loc]
        shape, label = item["shape"], name(row)
        codes = frozenset(v for v in item["values"].values() if v)
        same = [(r,t) for r,t in selected if codes & t]
        different = [(r,t) for r,t in elsewhere if codes & t]
        if not item["confirmed"]:
            status = "reader_review"
        elif shape in {"empty", "partial", "invalid", "untyped", "unbound"}:
            status = "field_review"
        elif (not label or len(by_name[label]) != 1 or any(len(by_code[c]) != 1 for c in codes)
              or repeats[label, codes] != 1):
            status = "candidate_conflict"
        elif any(t != codes or name(r) != label for r,t in same + different):
            status = "prior_conflict"
        elif any(t != codes for r, t in selected + elsewhere if name(r) == label):
            status = "name_conflict"
        elif len(same) > 1 or len(different) > 1:
            status = "repeated_prior"
        elif same:
            status = "same_series"
        elif different:
            status = "other_series"
        else:
            status = "absent_local"
        item.update(outcome=status, previous=provenance[loc],
                    same=[r["record_locator"] for r,t in same],
                    other=[r["record_locator"] for r,t in different])
        counts["reviewed"] += 1
        counts["outcome_" + status] += 1
        counts["shape_" + shape] += 1
        if item["confirmed"]:
            for kind, check in item["checks"].items():
                counts[kind + "_" + check] += 1
            counts["same_row_confirmed"] += 1
        if provenance[loc] == "held":
            counts["previous_held"] += 1
            counts["held_" + shape] += 1
            counts["held_outcome_" + status] += 1
            if item["confirmed"]:
                counts["held_confirmed_" + shape] += 1
                for kind, check in item["checks"].items():
                    counts["held_" + kind + "_" + check] += 1
        elif provenance[loc] == "absent_from_selection":
            counts["previous_absent"] += 1
            counts["absent_outcome_" + status] += 1
            counts["absent_confirmed"] += int(item["confirmed"])
    if (counts["previous_held"] != len(held)
            or sum(v for k,v in counts.items() if k.startswith("held_outcome_")) != len(held)
            or sum(v for k,v in counts.items() if k.startswith("outcome_")) != len(rows)):
        raise ValueError("Unbalanced fiscal comparison")
    return counts


def selected(path):
    raw = Path(path).read_bytes()
    current = json.loads(presences.exports(Path("data/publication"), raw)["presenze.json"])
    series = {key(s): s for s in current["series"]}
    by_key = defaultdict(list)
    for row in json.loads(raw)["records"]:
        if key(row) not in series or excluded(row):
            continue
        link = section_link(row)
        if link and link["detached_heading"]:
            row = dict(row, identifiers=[], identifier_field_raw="")
        by_key[key(row)].append(row)
    return series, by_key


def receipt(store, job, old, revision):
    identity = queue._identity(job, revision)
    proof = queue._read_existing(store, queue._key(identity), identity)
    if (not proof or proof["capture_manifest_sha256"] != old["capture_manifest_sha256"]
            or proof["capture_id"] != old["capture_id"] or proof["publication_approved"]
            or not proof["records"] or "successor_review" not in proof["qa_flags"]):
        raise ValueError("Unverified candidate")
    return proof


def audit(store, job, old, series, base):
    cfg = job["config"]
    area = job["authority_key"]
    if area not in EXPECTED:
        raise ValueError("Unexpected area")
    proof = receipt(store, job, old, PIN)
    rows = proof["records"]
    if len(rows) != EXPECTED[area] or len({r["record_locator"] for r in rows}) != len(rows):
        raise ValueError("Physical denominator drift")
    keys = [k for k in series if k[:4] == key(dict(cfg, reference_date=""))[:4]]
    if len(keys) != 1:
        raise ValueError("Source selection mismatch")
    k, = keys
    if len(base[k]) != series[k]["presences"]:
        raise ValueError("Incomplete baseline")
    counts, decisions, held = compare(rows, base[k])
    save_snapshot(store, dict(schema_version=1, candidate=proof["payload_sha256"],
                              selected=series[k], counts=counts, decisions=decisions,
                              unresolved=held, publication_approved=False))
    return counts


class SheetBoundary(ValueError):
    pass


def recover(store, job, old):
    revision = os.environ["GITHUB_SHA"]
    outcome = queue.extract_one(job, store=store, code_revision=revision)
    if not outcome.get("records"):
        import tempfile
        manifest, _, data = queue._verified_capture(store, dict(url=job["url"], state=job["capture"]))
        cfg = dict(job["config"], reference_date="", resource_url=job["url"], sha256=manifest["sha256"])
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / ("candidate"+queue._suffix(job["url"]))
            path.write_bytes(data)
            if job["authority_key"] == "matera":
                import openpyxl
                book = openpyxl.load_workbook(path, read_only=True, data_only=False)
                counts = Counter()
                for sheet in book.worksheets[:10]:
                    for i, row in enumerate(sheet.iter_rows(max_col=16, max_row=500), 1):
                        for col, cell in enumerate(row):
                            value = reader.literal(cell)
                            if i == 1:
                                for clue in ("fisc", "prefettura", "ragione", "denominazione", "iva"):
                                    if clue in value.casefold():
                                        counts[clue + str(col)] += 1
                            elif value.casefold() in {"mt","matera"}:
                                counts["area"+str(col)] += 1
                            elif reader.valid_number(value):
                                counts["code"+str(col)] += 1
                            elif value:
                                counts["text"+str(col)] += 1
                            elif cell.data_type == "f":
                                counts["formula"+str(col)] += 1
                book.close()
                raise SheetBoundary(dict(counts))
            reader.parse(path, cfg)
        raise ValueError("Unverified output")
    proof = receipt(store, job, old, revision)
    return dict(rows=len(proof["records"]), held=len(proof["diagnostics"]["held_positions"]))


def main(path):
    logging.disable(logging.CRITICAL)
    cfg = StoreConfig.from_env()
    store = EvidenceStore(client_for(cfg), cfg)
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        cases = cohort(store)
        series, base = selected(path)
    errors = 0
    totals = Counter()
    seen = set()
    for shard, slot, job, old in cases:
        source = job["config"]["source_key"]
        if source == "forli-cesena-combined":
            continue
        if source in seen:
            raise ValueError("Duplicate candidate")
        seen.add(source)
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                if source in reader.ADDITIONAL:
                    result = recover(store, job, old)
                else:
                    result = audit(store, job, old, series, base)
                    totals.update(result)
        except Exception as exc:
            result = refusal(exc)
            if isinstance(exc, SheetBoundary):
                result["profile"] = exc.args[0]
            errors += 1
        print("candidate_balance", source, json.dumps(result, sort_keys=True), flush=True)
    print("original_balance", json.dumps(totals, sort_keys=True))
    return int(errors or totals["rows"] != 4216 or len(seen) != 16)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
