"""Public logs contain only diagnostics on entire editions. No row artefacts."""

import argparse
import gzip
import hashlib
import importlib
import io
import json
import subprocess
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from white_list_archive.publishing import public_contract, public_snapshot
from white_list_archive.semantic import applicant_pages
from white_list_archive.semantic.date_coordinates import source_positions
from white_list_archive.semantic.pordenone_dates import check_pordenone
from white_list_archive.semantic.temporal_review import (
    census,
    evidence,
    literal_on_page,
    projected_date,
    targets,
    verify_projection,
    verify_temporal_counts,
)

OLD = "public-data-36342687206-1"
SPEC = {
    "bytes": 112828885,
    "sha256": "27683ba0bf5075a56f9154dea01977b4240617855cfb660511bd6181ddaaa7aa",
}
# Regression cohort documented in #217, independently of any later screening range.
EXPECTED = Counter(
    [
        ("bari-applicants", "application_date", f"2204-{suffix}")
        for suffix in ("03-19", "03-05", "02-08", "02-01")
    ]
    + [
        ("bergamo-applicants", "application_date", "1202-11-21"),
        ("roma-applicants", "application_date", "5201-05-28"),
        ("roma-applicants", "application_date", "1202-04-15"),
        ("caserta-listed", "observed_expiry_date", "2525-01-22"),
    ]
)
SOURCES = {
    "bari-applicants": "bari_tables",
    "bergamo-applicants": "bergamo_positioned",
    "caserta-listed": "caserta_tables",
    "caserta-applicants": "caserta_tables",
    "taranto-applicants": "taranto_html",
    "pordenone-provincial-listed": "pordenone_tables",
    **applicant_pages.PROFILES,
    "roma-applicants": "roma_positioned",
    "agrigento-applicants": "agrigento_positioned",
}


def registry(tag, spec):
    url = f"https://github.com/{public_snapshot.REPOSITORY}/releases/download/{tag}/registry.json.gz"
    packed = public_snapshot.download(url, spec["bytes"] + 65536)
    with gzip.GzipFile(fileobj=io.BytesIO(packed)) as stream:
        raw = stream.read(spec["bytes"] + 1)
    public_snapshot.verify(raw, spec, "registry.json")
    data = json.loads(raw)
    public_contract.validate_registry(data)
    rows = data["records"]
    counts = census(rows)
    print("Temporal totals", tag, json.dumps(counts, sort_keys=True), flush=True)
    found = Counter()
    extras = Counter()
    partials = Counter()
    for r in rows:
        for field, (extreme, _) in targets(r).items():
            if extreme:
                item = (r["source_key"], field, r[field])
                if item in EXPECTED:
                    found[item] += 1
                else:
                    extras[(item[0], item[1], item[2][:4])] += 1
        for field in ("application_date", "observed_expiry_date"):
            if r.get(field) and projected_date(r, field) is None:
                partials[r["source_key"]] += 1
    print(
        "Temporal screening",
        tag,
        "original extreme matches",
        sum(found.values()),
        "other years",
        sorted(extras.items()),
        "non ISO",
        sorted(partials.items()),
        flush=True,
    )
    if tag == OLD and (found != EXPECTED or counts["later"] != 23):
        raise ValueError("Historical denominator mismatch")
    return [r for r in rows if targets(r) or r["source_key"] in SOURCES]


def check_agrigento(batch, selected):
    counts = batch.diagnostics["page_rows"]
    pages = [page for page, size in enumerate(counts, 1) for _ in range(size)]
    records = batch.records
    if (
        len(pages) != len(records)
        or len(records) != len(selected)
        or len(records) != 306
    ):
        raise ValueError("Agrigento population changed")
    by_key = {r["record_locator"]: r for r in selected}
    groups = defaultdict(list)
    for n, (row, page) in enumerate(zip(records, pages, strict=True), 1):
        chosen = by_key[row["record_locator"]]
        fields = (
            "name",
            "identifier_field_raw",
            "application_date",
            "source_status",
            "outcome_raw",
            "registered_office",
            "capture_sha256",
        )
        if row["source_row_ordinal"] != n or any(row[k] != chosen[k] for k in fields):
            raise ValueError("Agrigento observation mismatch")
        if row["identifier_field_raw"] and chosen.get("identifiers") and row["name"]:
            groups[tuple(row[k] for k in fields)].append(page)
    repeated = [v for v in groups.values() if len(v) > 1]
    if (
        len(repeated) != 1
        or len(repeated[0]) != 2
        or repeated[0][1] != repeated[0][0] + 1
    ):
        raise ValueError("Agrigento repetition not reproduced")
    print(
        "Agrigento consecutive pages verified",
        len(repeated[0]),
        "page totals",
        json.dumps(counts),
        flush=True,
    )


def check(cfg, releases, path, originals=None):
    key = cfg["source_key"]
    if key == "pordenone-provincial-listed":
        return {
            tag: check_pordenone(cfg, [r for r in rows if targets(r)])
            for tag, rows in releases.items()
        }

    target = urlsplit(cfg["resource_url"])
    if (
        target.scheme != "https"
        or target.netloc != "prefettura.interno.gov.it"
        or target.query
        or target.fragment
    ):
        raise ValueError("Unexpected original")
    html = key == "taranto-applicants"
    book = key == "fermo-applicants"
    if not html and not target.path.lower().endswith(".xlsx" if book else ".pdf"):
        raise ValueError("Unexpected document type")
    path = path.with_suffix(".html" if html else (".xlsx" if book else ".pdf"))
    digests = {r["capture_sha256"] for rows in releases.values() for r in rows}
    if len(digests) != 1 or (not html and cfg["sha256"] not in digests):
        raise ValueError("Unbound capture")
    digest = next(iter(digests))
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("Invalid source fingerprint")
    local = originals / digest if originals is not None else None
    if local and local.is_file():
        body = local.read_bytes()
    elif html:
        # Mutable pages are not a replacement for the approved archived HTML.
        return {
            tag: Counter(archive_required=sum(len(targets(r)) for r in rows))
            for tag, rows in releases.items()
        }
    else:
        body = public_snapshot.download(cfg["resource_url"], 32 * 1024 * 1024)
    if hashlib.sha256(body).hexdigest() != digest:
        raise ValueError("Different source bytes")
    path.write_bytes(body)
    independent = {}
    if key in applicant_pages.PROFILES:
        batch = applicant_pages.parse(path, cfg)
        pages, independent = applicant_pages.anchors(path, cfg, batch)
    else:
        module = importlib.import_module("white_list_archive.parsers." + SOURCES[key])
        batch = getattr(module, "parse_" + key.replace("-", "_"))(
            path, dict(cfg, sha256=next(iter(digests)))
        )
        if key == "agrigento-applicants":
            for rows in releases.values():
                verify_projection(batch.records, rows)
                check_agrigento(batch, rows)
            return {tag: Counter() for tag in releases}
        if key == "caserta-applicants":
            physical = module._data_rows(
                path, pages=68, width=8, population="applicants"
            )
            pages = {}
            for rec, entry in zip(batch.records, physical, strict=True):
                if entry["index"] != rec["source_row_ordinal"]:
                    raise ValueError("Misaligned application")
                pages[rec["record_locator"]] = entry["page"]
                independent[rec["record_locator"]] = entry["cells"][6]
        elif html:
            table = module._find_rows(module._tables(path), applicant=True)
            independent = {
                r["record_locator"]: v[4]
                for r, v in zip(batch.records, table, strict=True)
            }
        else:
            pages = source_positions(path, cfg, batch.records)
    lines = (
        []
        if html or book
        else subprocess.run(
            ["pdftotext", "-layout", "-", "-"],
            input=body,
            capture_output=True,
            check=True,
        )
        .stdout.decode()
        .split("\f")
    )
    index = {r["record_locator"]: r for r in batch.records}
    results = {}
    for tag, rows in releases.items():
        verify_projection(batch.records, rows)
        tally = Counter()
        for chosen in rows:
            if not targets(chosen):
                continue
            locator = chosen["record_locator"]
            rec = index[locator]
            for field in targets(chosen):
                if html or book:
                    text = independent[locator]
                    confirmed = text == chosen[field] or literal_on_page(
                        text, chosen[field]
                    )
                    tally["source_cell" if confirmed else "unconfirmed_cell"] += 1
                else:
                    if independent.get(locator):
                        rec = dict(
                            rec,
                            source_fields={
                                "application_date_raw": independent[locator]
                            },
                        )
                    tally[evidence(rec, chosen, lines[pages[locator] - 1], field)] += 1
        results[tag] = tally
    return results


def main():
    arg = argparse.ArgumentParser()
    arg.add_argument(
        "--originals",
        type=Path,
        help="Private directory of immutable originals, named by exact SHA-256",
    )
    args = arg.parse_args()
    directory = Path("data/publication")
    current = json.loads((directory / "public_snapshot.json").read_bytes())
    public_snapshot.validate_manifest(current)
    historical = registry(OLD, SPEC)
    selected = registry(current["release_tag"], current["files"]["registry.json"])

    def signature(r):
        return tuple(
            r.get(k)
            for k in (
                "source_key",
                "capture_sha256",
                "reference_date",
                "record_locator",
                "application_date",
                "observed_expiry_date",
                "source_status",
                "name",
                "identifier_field_raw",
            )
        )

    surviving = {signature(r) for r in selected}
    print(
        "Historical temporal flags still present",
        sum(signature(r) in surviving and bool(targets(r)) for r in historical),
    )
    pilot = directory / "multi_prefecture_pilot.json"
    baseline = subprocess.check_output(
        ["git", "show", "f218461d0f80272388c40410fc2a521e53ecf288:" + str(pilot)]
    )
    tasks = defaultdict(dict)
    cfgs = {}
    totals = {}
    for tag, rows, payload in [
        ("historical", historical, baseline),
        ("selected", selected, pilot.read_bytes()),
    ]:
        configs = {s["source_key"]: s for s in json.loads(payload)["sources"]}
        groups = defaultdict(list)
        for row in rows:
            groups[row["source_key"]].append(row)
        totals[tag] = Counter(
            pending_review=sum(
                len(targets(r)) for r in rows if r["source_key"] not in SOURCES
            )
        )
        for key in SOURCES:
            cfg = configs[key]
            group = groups[key]
            if not group or len(group) != cfg["expected_source_rows"]:
                raise ValueError("Missing selected observations")
            slot = (
                key,
                cfg["reference_date"],
                cfg["sha256"],
                group[0]["capture_sha256"],
            )
            tasks[slot][tag] = group
            cfgs[slot] = cfg
    failed = []
    with tempfile.TemporaryDirectory() as work:
        for slot, releases in tasks.items():
            key = slot[0]
            try:
                results = check(
                    cfgs[slot], releases, Path(work) / "source.pdf", args.originals
                )
                for tag, counts in results.items():
                    totals[tag].update(counts)
                    print(
                        "Source evidence",
                        tag,
                        key,
                        json.dumps(counts, sort_keys=True),
                        flush=True,
                    )
            except Exception as exc:  # noqa: BLE001 - prevent individual source text in logs
                import traceback

                last = traceback.extract_tb(exc.__traceback__)[-1]
                print(
                    "Source check failed",
                    key,
                    type(exc).__name__,
                    Path(last.filename).name,
                    last.lineno,
                    flush=True,
                )
                failed.append(key)
    print("Temporal evidence", json.dumps(totals, sort_keys=True))
    for tag, rows in (("historical", historical), ("selected", selected)):
        verify_temporal_counts(totals[tag], rows, tag == "historical")

    if failed:
        raise ValueError("Incomplete source checks")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - avoid propagating document content
        import traceback

        last = traceback.extract_tb(exc.__traceback__)[-1]
        print(
            "Review stopped", type(exc).__name__, Path(last.filename).name, last.lineno
        )
        raise SystemExit(1) from None
