"""Read-only replay of the exact 24 attempts in run 52311623179."""
from collections import Counter
from contextlib import redirect_stdout, redirect_stderr
from datetime import date
import io
import json
import logging
from pathlib import Path
import re
import subprocess
import tempfile

from white_list_archive.acquisition import candidate_extract as queue
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

CODE = "0927c53fc66479e7998689b863870486b1134271"
STATE = "a0fbefb8276fd1eb502f3fe4c0656c6615c9e3e9"
TOTALS = (646, 216, 359, 175)
HELD = (6, 6, 3, 2)


def read(revision, path):
    return json.loads(subprocess.check_output(["git", "show", revision+":"+path], timeout=60))


def cohort(store):
    state = read(STATE, "state.json")
    config = read(CODE, "data/publication/multi_prefecture_pilot.json")
    robots = read(CODE, "data/source_registry/prefecture_robots.json")
    selected = []
    for shard, expected in enumerate(TOTALS):
        jobs, _ = queue.select_candidate_jobs(state, config, robots, shard=shard, shards=4)
        if len(jobs) != expected:
            raise ValueError("Frozen population drift")
        attempts = Counter()
        held = 0
        for job in queue._scheduled_jobs(jobs, date(2026, 12, 28).toordinal(), attempts):
            if attempts.total() == 6:
                break
            attempts[job["queue"]] += 1
            identity = queue._identity(job, CODE)
            proof = queue._read_existing(store, queue._key(identity), identity)
            if not proof or proof["code_revision"] != CODE:
                raise ValueError("Attempt receipt mismatch")
            if proof["review_status"] == "quarantined_candidate_extraction":
                held += 1
                selected.append((shard, attempts.total(), job, proof))
        if attempts.total() != 6 or held != HELD[shard]:
            raise ValueError("Mismatch with prior run")
    return selected


def refusal(exc):
    # Only module names, line numbers and fixed counters, never exception text.
    locations = []
    tb = exc.__traceback__
    details = {}
    while tb:
        frame = tb.tb_frame
        module = frame.f_globals.get("__name__", "")
        if module.startswith("white_list_archive."):
            locations.append(module.split(".")[-1] + "@" + str(tb.tb_lineno))
        if module.endswith((".candidate_pdf_tables", ".candidate_sheet_headers")):
            local = frame.f_locals
            counts = local.get("counts", {})
            for key in ("headers", "physical_rows", "tableless_pages", "pages", "blank"):
                if isinstance(counts.get(key), int):
                    details[key] = counts[key]
            if isinstance(local.get("held"), list):
                causes = Counter(x[1] for x in local["held"] if x[1] in {
                    "formula_or_error", "header", "fields", "identity", "calendar", "unconfirmed_layout"})
                details.update(causes)
        tb = tb.tb_next
    return dict(error=type(exc).__name__, at=locations[-3:], **details)


def diagnose(job, path):
    from white_list_archive.publishing import public_national_registry as registry
    from white_list_archive.parsers import candidate_pdf_tables as pdf
    parser = queue._parser_hypothesis(job)
    cfg = dict(job["config"], reference_date="", resource_url=job["url"],
               sha256=job["capture"]["sha256"])
    try:
        if parser == pdf.NAME:
            batch = pdf.parse(path, cfg)
        else:
            cfg["parser"] = parser
            if parser.startswith("catania_candidate_"):
                from white_list_archive.parsers.catania_candidate import parse_candidate_xlsx
                batch = parse_candidate_xlsx(path, cfg)
            else:
                try:
                    batch = registry._parse_source(path, cfg)
                except (ValueError, RuntimeError):
                    if (path.suffix not in {".pdf", ".xlsx"} or cfg["authority_key"] != job["authority_key"]
                            or not pdf.eligible_header_review(cfg)):
                        raise
                    if path.suffix == ".xlsx":
                        from white_list_archive.parsers import candidate_sheet_headers as sheets
                        batch = sheets.parse(path, cfg)
                        parser = sheets.NAME
                    else:
                        batch = pdf.parse(path, cfg, by_header=True)
                        parser = pdf.NAME
        if not batch.records:
            return dict(reason="empty_batch")
        queue._parser_revision(batch, parser)
        return dict(reason="review_output_contract", rows=len(batch.records))
    except Exception as exc:
        result = refusal(exc)
        if exc.__context__ is not None:
            result["prior"] = refusal(exc.__context__)
        return result


def review(store, item):
    shard, slot, job, proof = item
    suffix = queue._suffix(job["url"])
    area = job["authority_key"]
    if suffix not in queue.SUPPORTED or not re.fullmatch("[a-z0-9-]+", area):
        raise ValueError("Unexpected routing")
    manifest, _, data = queue._verified_capture(store, dict(url=job["url"], state=job["capture"]))
    if (queue._digest(manifest) != proof["capture_manifest_sha256"]
            or manifest["capture_id"] != proof["capture_id"]):
        raise ValueError("Capture drift")
    with tempfile.TemporaryDirectory() as root:
        path = Path(root) / ("candidate" + suffix)
        path.write_bytes(data)
        return dict(slot=f"{shard}.{slot}", area=area, kind=suffix, queue=job["queue"],
                    scope=job["config"]["population_scope"], prior_error=proof["error_type"],
                    diagnosis=diagnose(job, path))


def main():
    logging.disable(logging.CRITICAL)
    cfg = StoreConfig.from_env()
    store = EvidenceStore(client_for(cfg), cfg)
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        cases = cohort(store)
    failures = 0
    for item in cases:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                result = review(store, item)
        except Exception as exc:
            failures += 1
            result = dict(slot=list(item[:2]), unavailable=type(exc).__name__)
        print("quarantine_914", json.dumps(result, sort_keys=True))
    return int(failures > 0 or len(cases) != 17)


if __name__ == "__main__":
    raise SystemExit(main())
