"""Read-only proof of the 14 candidate holds in 52385071265, attempt 1."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timezone
import io
import json
import logging
from pathlib import Path
import tempfile

from review_quarantines_914 import read, refusal
from white_list_archive.acquisition import candidate_extract as queue
from white_list_archive.parsers import candidate_pdf_tables as pdf
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

CODE = "69d99b93ad7499525ad8d17519c96ac8c60b3f63"
STATE = "49baf598c1d10170594a22b1ae75ba4ef6533f33"
DAY = date(2026, 12, 28)
# Job id and inclusive UTC seconds for step 62, extracted from the attempt API.
WINDOWS = (
    (162035580503, "21:12:30", "21:12:51"),
    (162035580594, "21:05:28", "21:05:48"),
    (162035580422, "21:09:02", "21:09:19"),
    (162035580470, "21:10:01", "21:10:26"),
)
# Zero-based index among the six new attempts, after the six verified reuses.
HOLDS = (
    {0: ("sassari-combined", "registered_reader", "RuntimeError"),
     1: ("viterbo-listed", "header_pdf", "ValueError"),
     3: ("arezzo-applicants", "registered_reader", "ValueError"),
     4: ("ascoli-piceno-listed", "header_pdf", "ValueError")},
    {0: ("gorizia-applicants", "header_pdf", "ValueError"),
     1: ("laquila-listed", "pdf_table", "ValueError"),
     3: ("perugia-applicants", "header_pdf", "ValueError"),
     4: ("roma-listed", "header_pdf", "ValueError"),
     5: ("cremona-combined", "registered_reader", "RuntimeError")},
    {1: ("pordenone-provincial-applicants", "registered_reader", "RuntimeError"),
     2: ("foggia-listed", "pdf_table", "ValueError"),
     4: ("udine-listed", "header_pdf", "ValueError")},
    {0: ("parma-operational", "record_contract", "ValueError"),
     2: ("siracusa-listed", "header_pdf", "ValueError")},
)


def cohort():
    state = read(STATE, "state.json")
    config = read(CODE, "data/publication/multi_prefecture_pilot.json")
    catalog = read(CODE, "data/source_registry/prefecture_robots.json")
    cases, keys = [], []
    for shard, expected in enumerate((646, 216, 359, 213)):
        jobs, _ = queue.select_candidate_jobs(state, config, catalog, shard=shard, shards=4)
        if len(jobs) != expected:
            raise ValueError("Frozen population drift")
        attempts = Counter()
        sequence = queue._scheduled_jobs(jobs, DAY.toordinal(), attempts)
        for index in range(12):
            job = next(sequence)
            identity = queue._identity(job, CODE)
            keys.append(queue._key(identity))
            if index < 6:
                continue
            attempts[job["queue"]] += 1
            if index - 6 in HOLDS[shard]:
                source, stage, error = HOLDS[shard][index - 6]
                if source != identity["source_series_hypothesis"]:
                    raise ValueError("Candidate hypothesis changed")
                cases.append((shard, job, identity, stage, error))
        if attempts != Counter(current_check=4, historical=2):
            raise ValueError("Attempt allocation changed")
    # Bind all 48 ordered receipt keys, including reuses and successes. This
    # only identifies the lookup targets. It cannot prove a private receipt.
    if len(cases) != 14 or queue._digest(keys) != "c98b60969b7ef0f3425e0523637884f2e7bc23c0840ca83e126579e914ffb517":
        raise ValueError("Candidate inputs changed")
    return cases


def verified_input(store, shard, job, identity, stage, error):
    key = queue._key(identity)
    _, start, end = WINDOWS[shard]
    modified = store.client.head_object(Bucket=store.config.bucket, Key=key)["LastModified"]
    if not isinstance(modified, datetime) or modified.utcoffset() is None:
        raise ValueError("Missing receipt time")
    utc = modified.astimezone(timezone.utc)
    if utc.date() != DAY or not start <= utc.strftime("%H:%M:%S") <= end:
        raise ValueError("Receipt outside job window")
    receipt = queue._read_existing(store, key, identity)
    if (not receipt or receipt["code_revision"] != CODE
            or receipt["review_status"] != "quarantined_candidate_extraction"
            or receipt["diagnostics"] != {"stage": stage} or receipt["error_type"] != error
            or receipt["records"] or receipt["publication_approved"] is not False):
        raise ValueError("Refusal not confirmed")
    manifest, _, content = queue._verified_capture(store, dict(url=job["url"], state=job["capture"]))
    if (receipt["capture_id"] != manifest["capture_id"]
            or manifest["source_key"] != identity["capture_source_key"]
            or receipt["capture_manifest_sha256"] != queue._digest(manifest)):
        raise ValueError("Different capture")
    return content, receipt


def verified_bytes(store, *case):
    return verified_input(store, *case)[0]


def grid_probe(path, cfg):
    """Count evidence for a strict header pass without publishing or retaining rows."""
    import pdfplumber
    from white_list_archive.parsers.multi_prefecture_tables import _clean

    if path.stat().st_size > pdf.MAX_BYTES:
        return {"over_byte_bound": True}
    counts = Counter()
    with pdfplumber.open(path) as document:
        if not 0 < len(document.pages) <= pdf.MAX_PAGES:
            return {"outside_page_bound": True}
        for page in document.pages:
            if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
                return {"outside_geometry_bound": True}
            tables = page.extract_tables()
            counts["pages"] += 1
            counts["text_pages"] += bool(page.chars)
            counts["image_pages"] += bool(page.images)
            counts["tableless_pages"] += not tables
            for table in tables:
                for raw in table:
                    counts["rows"] += 1
                    counts["cells"] += len(raw)
                    if counts["rows"] > 12000 or counts["cells"] > 120000:
                        return {"over_grid_bound": True}
                    row = [_clean(x) for x in raw]
                    for role in ("applicant", "listed"):
                        if pdf.explicit_header(row, role):
                            counts[role + "_headers"] += 1
            page.close()
    role = cfg["population_scope"]
    if (role not in ("applicant", "listed") or not counts[role + "_headers"]
            or counts["applicant_headers"] and counts["listed_headers"]):
        return dict(counts)
    # Diagnostic only. In particular a known fixed layout may not silently
    # switch to a different contract. Do not feed this batch to the worker.
    with pdfplumber.open(path) as document:
        try:
            batch = pdf._read(document.pages, cfg, by_header=True)
        except ValueError:
            counts["strict_grid_refused"] += 1
        else:
            counts["strict_grid_candidates"] = len(batch.records)
            counts["strict_grid_held"] = len(batch.diagnostics["held_positions"])
    return dict(counts)


def diagnose(job, content, stage):
    from white_list_archive.publishing import public_national_registry as registry
    cfg = dict(job["config"], reference_date="", resource_url=job["url"],
               sha256=job["capture"]["sha256"])
    suffix = queue._suffix(job["url"])
    if suffix not in (".pdf", ".docx", ".xlsx"):
        raise ValueError("Unexpected type")
    with tempfile.TemporaryDirectory() as root:
        path = Path(root) / ("candidate" + suffix)
        path.write_bytes(content)
        result = {}
        try:
            if stage in ("pdf_table", "header_pdf"):
                batch = pdf.parse(path, cfg, by_header=stage == "header_pdf")
            else:
                batch = registry._parse_source(path, cfg)
            if stage == "record_contract" and not batch.records:
                result["empty_batch"] = True
            else:
                result["reader_rows"] = len(batch.records)
        except (ValueError, RuntimeError) as exc:
            # Fixed parser locations and counts only. Never log exception text.
            result["reader"] = refusal(exc)
        if suffix == ".pdf":
            result["grid"] = grid_probe(path, cfg)
        return result


def audit(store, cases):
    verified = inspected = 0
    outcomes = []
    for shard, job, identity, stage, error in cases:
        row = dict(job=WINDOWS[shard][0], stage=stage)
        try:
            content = verified_bytes(store, shard, job, identity, stage, error)
            verified += 1
            row["hypothesis"] = identity["source_series_hypothesis"]
            row["diagnosis"] = diagnose(job, content, stage)
            inspected += 1
        except Exception:
            row["hold"] = "reader" if "hypothesis" in row else "receipt_or_original"
        outcomes.append(row)
    return dict(verified=verified, inspected=inspected, outcomes=outcomes, promotions=0)


def main():
    logging.disable(logging.CRITICAL)
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            cfg = StoreConfig.from_env()
            result = audit(EvidenceStore(client_for(cfg), cfg), cohort())
    except Exception:
        print("candidate_review_52385071265 unavailable")
        return 1
    print("candidate_review_52385071265", json.dumps(result, sort_keys=True))
    return int(result["inspected"] != 14)


if __name__ == "__main__":
    raise SystemExit(main())
