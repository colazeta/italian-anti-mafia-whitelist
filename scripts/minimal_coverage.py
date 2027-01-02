"""Reconcile aggregate evidence for the selected documentary groups. No publication."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

import national_quality
import verify_quality_snapshot
from white_list_archive.publishing import presences, public_snapshot
from white_list_archive.semantic import fiscal_audit as fiscal


PROOF = Path("docs/operations/minimal-coverage-proof.json")
PROOF_SHA = "d9d48d6c857e9f9c5a3347c35329bf4356ffa640e4bf9588aaa1491f02a28f1c"
JOB = national_quality.REPO + "/actions/runs/52395802387/job/162071534411"
REVISION = "493953deba81b05bedb43168b60266f1772e3974"
# Exactly 128 lines: checkout, 18 audited batches, access, queue and 107 fiscal_area.
AGGREGATES = "5f5456b9bb26a2be1741e5aa9b194b1401ce599575271e966cc7430a0a35dc7b"
SELECTION = "3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09"
MINIMAL = "5e9b130d4217fb3b1bb024380bf5588ecec9128428ad8062babaf876c4da6c6a"
NO_COLUMN = "vicenza-observed-20261228"
METRICS = ("presences", "rows", "raw_only", "recoverable", "valid_rows", "with_token",
           "confirmed_single", "multiple", "unresolved", "no_field", "receipt_rows")


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def read_log(lines):
    """Keep only the logged aggregate fields. Refuse mixed, partial or unreviewed runs."""
    digest = sha256()
    areas, replay = {}, {}
    access = queue = revision = None
    for raw in lines:
        line = re.sub(r"^\d{4}-\d\d-\d\dT[^ ]+ ", "", raw.strip())
        if line.startswith(("Workbook held ", "Series held ", "Selected cohort held ",
                            "Documentary verification blocked ")):
            raise ValueError("Incomplete protected replay")
        if line.startswith(("Workbook audited ", "Series audited ", "Selected cohort audited ")):
            _, area, count = line.rsplit(" ", 2)
            replay[area] = int(count)
        elif line.startswith("fiscal_area "):
            _, area, value = line.split(" ", 2)
            areas[area] = json.loads(value)
        elif line.startswith("access_balance "):
            access = json.loads(line.split(" ", 1)[1])
        elif line.startswith("fiscal_queue "):
            queue = json.loads(line.split(" ", 1)[1])
        elif re.fullmatch("[a-f0-9]{40}", line):
            revision = line
        else:
            continue
        digest.update((line + "\n").encode())
    if digest.hexdigest() != AGGREGATES or revision != REVISION:
        raise ValueError("Unverified fiscal aggregates")
    total = areas.pop("Italia")
    if (fiscal.audit_queue(dict(authorities=areas, selected=total)) != queue
            or queue["remaining"] or not access):
        raise ValueError("Unbalanced fiscal audit")
    return areas, replay, access, queue


def layers(national, minimal):
    """The pinned job has no pending series. Require every original receipt separately."""
    layers = {}
    for s in national["series"]:
        layers[fiscal.key(s)] = "receipt" if fiscal.receipt(s)[0] else "detail"
    return layers, fiscal.access_balance(national["series"], minimal, layers)


def literal_group(metrics, no_column):
    # One recognisable token per row is weaker than a verified structured field.
    # A missing fiscal column is accounted for only on the exact Vicenza selection.
    n = metrics["rows"] - no_column
    return (n > 0 and metrics["names"] == metrics["rows"] and metrics["no_field"] == no_column
            and all(metrics[key] == n for key in ("raw_only", "recoverable", "valid_rows"))
            and not any(metrics[key] for key in ("multiple", "structured", "confirmed_single", "conflicts")))


def make_proof(lines, quality, national, minimal):
    """Reduce an already authenticated job to non-overlapping cohort totals."""
    areas, replay, access, queue = read_log(lines)
    if (set(areas) != {a["authority"] for a in quality["authorities"]}
            or access != layers(national, minimal)[1]):
        raise ValueError("Different fiscal selection")
    aggregate = Counter()
    literal = []
    for a in quality["authorities"]:
        area = a["authority"]
        counts = areas[area]
        if (counts["presences"] != a["presences"]
                or counts["receipt_rows"] != access["areas"].get(area, {}).get("receipt", 0)
                or (area in replay and counts["rows"] != replay[area])):
            raise ValueError("Different fiscal denominator")
        if a["cards"] or not a["minimal"]:
            continue  # never subtract public cards from fiscal findings
        aggregate.update({k: counts[k] for k in METRICS})
        # Keep small holds and their complements out of authority and series rows.
        aggregate["held"] += sum(counts[k] for k in fiscal.HOLDS)
        absent = sum(s["presences"] for s in a["series"] if s["source"] == NO_COLUMN)
        if literal_group(counts, absent):
            literal.append(area)
    return dict(job=JOB, revision=REVISION, aggregates_sha256=AGGREGATES,
                presenze_sha256=SELECTION, minime_sha256=MINIMAL,
                access_balance=access, fiscal_queue=queue, audited_batches=replay,
                no_cards_totals=dict(aggregate), literal_review=sorted(literal))


def proof():
    raw = PROOF.read_bytes()
    if sha256(raw).hexdigest() != PROOF_SHA:
        raise ValueError("Unverified documentary coverage proof")
    result = json.loads(raw)
    if (result["job"] != JOB or result["revision"] != REVISION
            or result["presenze_sha256"] != SELECTION or result["minime_sha256"] != MINIMAL
            or result["aggregates_sha256"] != AGGREGATES):
        raise ValueError("Unbound fiscal receipt")
    return result


def secondary_evidence(s, replay):
    """Explain a separate protected check without changing the robot's capture result."""
    area = s["authority_key"]
    if area == "ragusa" and s["population_scope"] == "listed":
        from depth_workbooks import pins
        parts = pins("ragusa")[:-1]
        bundle = sha256("".join(p["sha256"] for p in parts).encode("ascii")).hexdigest()
        if (len(parts) != 10 or s["digest_basis"] != "bundle"
                or s["sha256"] != bundle or not replay.get(area)):
            raise ValueError("Ragusa bundle mismatch")
        return "ordered_section_bundle"
    if area in ("sondrio", "varese"):
        from depth_replay import receipts
        basis, size, kind = (("raw", 6, "catalogue_pair") if area == "sondrio" else
                             ("semantic", 24, "two_pass_content"))
        if s["digest_basis"] != basis or len(receipts(area)) != size or not replay.get(area):
            raise ValueError("External catalogue proof mismatch")
        return kind
    return None


def next_review(source, layer, area, literal):
    if layer == "receipt":
        return "replay_receipt"
    if area["cards"]:
        return "reconcile_partial_access"
    if source == NO_COLUMN:
        return "absent_fiscal_column"
    if area["authority"] in literal:
        return "check_literal_against_source"
    return "review_fiscal_cells"


def report(quality, robots, national, minimal, proof):
    coverage, balance = layers(national, minimal)
    if (balance != proof["access_balance"] or proof["fiscal_queue"]["remaining"]
            or minimal["corporate"] + minimal["minimal"] != proof["fiscal_queue"]["presences"]):
        raise ValueError("Minimal fiscal balance changed")
    selected = {s["source_key"]: s for s in national["series"]}
    checked = datetime.fromisoformat(quality["checked_at"])
    rows = []
    for a in quality["authorities"]:
        area = a["authority"]
        if not a["minimal"]:
            continue
        robot = robots.get(area, {})
        pins = {s["sha256"] for s in a["series"] if s["basis"] == "raw"}
        originals, _ = national_quality.evidence(robot, checked, pins)
        for item in a["series"]:
            key = item["source"]
            n = item["minimal"]
            if n != sum(minimal["series"][key]["cells"].values()):
                raise ValueError("Minimal series balance changed")
            if not n:
                continue
            s = selected[key]
            if n < 10 or item["coverage"] != "documentary_only":
                raise ValueError("Unreviewed group")
            raw = item["basis"] == "raw"
            original = ("capture" if item["sha256"] in originals else "unmatched") if raw else "other_basis"
            route = national_quality.route_state(robot, item["sha256"], checked) if raw else "other_basis"
            if original != item["original"] or route != item["route"]:
                raise ValueError("Inconsistent source evidence")
            layer = coverage[fiscal.key(s)]
            rows.append(dict(authority=area, register=item["register"], role=item["role"], series=key,
                             edition=item["edition"], observation=item["observation"],
                             url=s["source_url"], sha256=item["sha256"], basis=item["basis"],
                             original=original, route=route,
                             separate_check=secondary_evidence(s, proof["audited_batches"]),
                             presences=item["presences"], cards=item["cards"], minimal=n, fiscal=layer,
                             access="partial_authority" if a["cards"] else "no_cards",
                             review=next_review(key, layer, a, proof["literal_review"]),
                             recoverable_cards=None))
    rows.sort(key=lambda r: (r["authority"], r["series"]))
    totals = {}
    for field in ("access", "fiscal", "original", "route", "separate_check", "review"):
        counts = Counter()
        for row in rows:
            if row[field]:
                counts[row[field]] += row["minimal"]
        totals[field] = dict(counts)
    if (sum(totals["access"].values()) != minimal["minimal"]
            or totals["access"].get("no_cards") != proof["no_cards_totals"]["presences"]):
        raise ValueError("Unbalanced access scopes")
    return dict(schema_version=1, job=proof["job"], fiscal_revision=proof["revision"],
                checked_at=quality["checked_at"], quality_run=quality["run"], revision=quality["revision"],
                presenze_sha256=SELECTION, minime_sha256=MINIMAL,
                authorities=len({r["authority"] for r in rows}), series_count=len(rows),
                minimal=minimal["minimal"], totals=totals, no_cards_totals=proof["no_cards_totals"],
                publication_authorized=False, series=rows)


COMPARISON = Path("docs/operations/minimal-comparison-proof.json")
COMPARISON_SHA = "661c05213d95775078ae4bbe1edd1a549328851f63ea24534a5abab0a83a3ef5"
COMPARISON_KEYS = ("authority", "register", "role", "series", "sha256", "edition", "observation",
                   "presences", "cards", "minimal", "review")
# Targets for a whole cohort only. No classification of individuals from area-level counts.
REVIEWS = {
    "check_literal_against_source": ("Minimal review", "check_literal_source_fields"),
    "reconcile_partial_access": ("Mixed access", "check_residual_source_fields"),
    "replay_receipt": ("Access residue", "review_replayed_fields"),
    "review_fiscal_cells": ("Access residue", "review_fiscal_cells"),
    "absent_fiscal_column": ("Access residue", "absent_fiscal_column"),
}


def comparison_proof():
    raw = COMPARISON.read_bytes()
    if sha256(raw).hexdigest() != COMPARISON_SHA:
        raise ValueError("Unverified access comparison proof")
    return json.loads(raw)


def verify_comparison_log(lines, name):
    """Match only the bounded aggregates and Git checkout, never retain a complete log."""
    proof = comparison_proof()
    job = proof[name]
    expected = {**proof["shared"], **{k: v for k, v in job.items() if isinstance(v, dict)}}
    seen = {}
    revisions = []
    for raw in lines:
        line = re.sub(r"^\d{4}-\d\d-\d\dT[^ ]+ ", "", raw.strip())
        if re.fullmatch("[a-f0-9]{40}", line):
            revisions.append(line)
            continue
        for key in (*proof["shared"], "Minimal review", "Mixed access", "Access residue"):
            if line.startswith(key + " "):
                if key in seen or key not in expected:
                    raise ValueError("Unexpected comparison line")
                seen[key] = json.loads(line[len(key)+1:])
    if revisions != [job["revision"]] or encode(seen) != encode(expected):
        raise ValueError("Comparison evidence changed")


def compared(result, quality):
    """Keep the former receipt-only evidence visible beside its later replay."""
    proof = comparison_proof()
    if (result["schema_version"] != 1 or result["publication_authorized"] is not False
            or any(quality["files"].get(k) != pin for k, pin in proof["products"].items())):
        raise ValueError("Comparison applies only to the four reviewed products")
    rows = result["series"]
    if (result["minimal"] != 5360
            or len(rows) != 35 or len({r["series"] for r in rows}) != 35
            or sha256(encode([{k: r[k] for k in COMPARISON_KEYS} for r in rows])).hexdigest()
            != proof["series_sha256"]):
        raise ValueError("Comparison targets changed")
    first = proof["first"]
    latter = proof["remaining"]
    receipts = proof["shared"]["Receipt details"]
    national = proof["shared"]["fiscal_area Italia"]
    if (national["rows"] != 85088 or national["receipt_rows"] or national["pending"]
            or proof["shared"]["fiscal_queue"]["detailed"] != 85088
            or proof["shared"]["fiscal_queue"]["remaining"] or receipts["detailed"] != 266
            or len(receipts["outcomes"]) != 6 or set(receipts["outcomes"].values()) != {"verified"}):
        raise ValueError("Detail readback incomplete")
    review = first["Minimal review"]
    mixed = latter["Mixed access"]
    residue = latter["Access residue"]
    if (set(review["single_pair_by_series"]) != {r["series"] for r in rows
                                                 if r["review"] == "check_literal_against_source"}
            or len(review["single_pair_by_series"]) != 11 or review["series"] != 188
            or review["rows"] != 1362 or mixed["series"] != 6 or mixed["minimal"] != 1597
            or mixed["selected"] != 2518 or mixed["one_to_one"] + mixed["equal_multiplicity"] != 921
            or mixed["cards"] != 921 or residue["series"] != 18 or residue["rows"] != 2401
            or residue["receipt_rows"] != 266 or residue["national_series"] != 188
            or any(r["status"] != "compared" or r["detailed"] != 85088 or r["publication_approved"] is not False
                   or r["recoverable_cards"] is not None or r.get("writes", 0) for r in (review, mixed, residue))):
        raise ValueError("Unbalanced or unauthorised comparison")
    replayed = [r for r in rows if r["fiscal"] == "receipt"]
    if (len(replayed) != 6 or sum(r["minimal"] for r in replayed) != 266
            or {r["authority"] for r in replayed} != receipts["outcomes"].keys()
            or any((r["fiscal"] == "receipt") != (r["review"] == "replay_receipt")
                   or r["fiscal"] not in {"receipt", "detail"} or r["recoverable_cards"] is not None for r in rows)):
        raise ValueError("Receipt roles changed")
    next_rows = []
    totals, sections, tasks = Counter(), Counter(), Counter()
    for r in rows:
        stage, action = REVIEWS[r["review"]]
        job = first if stage == "Minimal review" else latter
        next_rows.append(dict(r, comparison=stage, comparison_job=job["job"], compared_fiscal="detail",
                              next_review=action, publication_authorized=False))
        totals[stage] += r["minimal"]
        sections[stage] += 1
        tasks[action] += r["minimal"]
    if totals != {"Minimal review": 1362, "Mixed access": 1597, "Access residue": 2401} or sections != {
            "Minimal review": 11, "Mixed access": 6, "Access residue": 18}:
        raise ValueError("Comparison cohorts overlap")
    counts = dict(result["totals"], comparison=dict(totals), compared_fiscal={"detail": 5360},
                  comparison_series=dict(sections), next_review=dict(tasks))
    return dict(result, schema_version=2, totals=counts, series=next_rows, comparison_sha256=COMPARISON_SHA,
                comparison_evidence=proof, recoverable_cards=None)


def inputs(folder, path):
    verify_quality_snapshot.verify(folder)
    quality = json.loads((folder / "qualita.json").read_bytes())
    national = presences.exports(Path("data/publication"))["presenze.json"]
    if (quality["files"]["presenze.json"] != SELECTION or sha256(national).hexdigest() != SELECTION
            or quality["files"]["minime.json"] != MINIMAL):
        raise ValueError("Refresh the protected comparison first")
    raw = path.read_bytes() if path else public_snapshot.download(
        public_snapshot.PAGES_URL + "data/minime.json", 11321)
    if sha256(raw).hexdigest() != MINIMAL:
        raise ValueError("Different minimal register")
    return quality, json.loads(national), json.loads(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Four files from one robot-state commit")
    parser.add_argument("--minimal", type=Path, help="Use an offline minime.json instead of Pages")
    parser.add_argument("--verify-log", action="store_true", help="Check protected aggregate lines from stdin")
    parser.add_argument("--compared", action="store_true", help="Overlay the first three protected comparisons")
    parser.add_argument("--verify-comparison-job", choices=("first", "remaining"),
                        help="Check stdin from one exact comparison job and include --compared")
    parser.add_argument("--csv", action="store_true")
    args = parser.parse_args()
    if args.verify_log and args.verify_comparison_job:
        parser.error("Provide only one evidence stream")
    if args.verify_comparison_job:
        verify_comparison_log(sys.stdin, args.verify_comparison_job)
    quality, national, minimal = inputs(args.folder, args.minimal)
    checked = proof()
    if args.verify_log and make_proof(sys.stdin, quality, national, minimal) != checked:
        raise ValueError("Protected evidence changed")
    robots = json.loads((args.folder / "state.json").read_bytes())["robots"]
    result = report(quality, robots, national, minimal, checked)
    if args.compared or args.verify_comparison_job:
        result = compared(result, quality)
    if args.csv:
        writer = csv.DictWriter(sys.stdout, fieldnames=list(result["series"][0]))
        writer.writeheader()
        writer.writerows(result["series"])
    else:
        sys.stdout.buffer.write(encode(result))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("Minimal coverage unverified. Check the selection, quality cycle and aggregate evidence.")
