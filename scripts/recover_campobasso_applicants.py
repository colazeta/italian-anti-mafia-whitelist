"""Private, undated application cells from the frozen Campobasso DOCX originals."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace

from docx import Document

from recover_five_cells import REPOSITORY, _require, _retain
from review_current_holds import _trusted
import review_word_candidates as word
from white_list_archive.acquisition import candidate_extract as queue

MARKER = "[campobasso-applicant-history]"
SOURCE = "campobasso-applicants"
JOBS = "c7e67ba350627f88cad0290e6431187383ec3a57aeef50d5f3fe40be234576b0"
PREVIOUS = "3fbfba730ad1dfa44362cae2f19793de26ea2abb666e308f5a96234477f952db"
LAYOUT_HOLDS = ("docx_nested", "docx_table_count", "docx_census", "docx_geometry", "row_width",
                "header", "missing_header", "row_balance", "secondary_census", "secondary_width", "secondary_header")
SCOPE = dict(schema_version=1, hypothesis=SOURCE, population_scope="applicant",
             robot_state=word.STATE, prior_revision=word.CODE, source_reference_date=None,
             edition_verified=False, binding_approved=False, publication_approved=False)


def cohort():
    """Freeze the capture, route and position of every distinct candidate, before storage."""
    state, _, _, jobs = word._jobs()
    cases = [j for j in jobs if j["source_key_hypothesis"] == SOURCE]
    versions = {j["capture"]["sha256"]: j for j in cases}
    _require(len(jobs) == 1434 and len(cases) == len(versions) == 48 and queue._digest(cases) == JOBS)
    resources = state["robots"]["campobasso"]["resources"]
    history = {c["sha256"] for url, r in resources.items()
               if r.get("role") == "candidate" and queue._suffix(url) == ".docx"
               for c in r.get("capture_history", [])}
    _require(history == versions.keys() and sum(j["capture"]["byte_size"] for j in cases) == 1_420_172)
    for j in cases:
        cfg = j["config"]
        _require(j["authority_key"] == "campobasso" and cfg["register_key"] == "campobasso-ordinary"
                 and (cfg["parser"], cfg["population_scope"], queue._suffix(j["url"])) == word.PROFILES[SOURCE]
                 and cfg["sha256"] not in versions)
    return versions.pop(PREVIOUS), list(versions.values())


def _prior(store, job):
    """The one former refusal must reproduce the existing 36 pairs without a write."""
    raw, proof = word.verified_input(store, job)
    pairs = word.extract(SOURCE, raw)
    snapshot = word._snapshot(SOURCE, raw, proof, pairs, word.CAMP_PROOF_REVISION)
    _require(word._reuse_campobasso(store, snapshot) == word.CAMP_SNAPSHOT)
    return dict(document_sha256=PREVIOUS, capture_id=proof["capture_id"],
                snapshot=word.CAMP_SNAPSHOT, pairs=len(pairs.rows))


def _scheme(header, pair):
    """An unlabelled number under a mixed heading remains untyped."""
    token = pair["identifier_literal"]
    prefix = pair["fiscal_cell"].strip().removesuffix(token).strip().rstrip(":=-").strip()
    roles = set()
    for label in (header, prefix):
        if re.fullmatch(word.CF, label.strip(), re.I):
            roles.add("cf")
        elif re.fullmatch(word.VAT, label.strip(), re.I):
            roles.add("vat")
    if len(token) == 16:
        roles.add("cf")
    if len(roles) > 1:
        return "conflict"
    return next(iter(roles), "untyped")


def _confirm(raw):
    """Check the same physical anchors with python-docx after the bounded XML reader."""
    headings = {}
    evidence = word.extract(SOURCE, raw, headings=headings)
    tables = Document(BytesIO(raw)).tables
    if len(tables) != 1 or len(tables[0].rows) != evidence.counts["physical_rows"]:
        raise word.LayoutError("secondary_census")
    pairs = {p["position"]: p for p in evidence.rows}
    evidence.rows = []
    header = None
    for n, line in enumerate(tables[0].rows, 1):
        row = tuple(cell.text for cell in line.cells)
        if len(row) not in (6, 7):
            raise word.LayoutError("secondary_width")
        if (1, n) in headings:
            if row != headings[1, n]:
                raise word.LayoutError("secondary_header")
            header = (n, len(row), row[3])
            continue
        if word._header(row, True):
            raise word.LayoutError("secondary_header")
        pair = pairs.get((1, n))
        if pair is None:
            continue
        if (not header or header[1] != len(row)
                or (row[0], row[3]) != (pair["name_cell"], pair["fiscal_cell"])
                or not word._clean(row[1]) or not word._dates(row, True)):
            evidence.held.append(((1, n), "disagreement"))
            continue
        scheme = _scheme(header[2], pair)
        if scheme == "conflict":
            evidence.held.append(((1, n), "conflict"))
            continue
        evidence.rows.append(dict(pair, header_row=header[0], fiscal_header=header[2], scheme=scheme))
    _require(len(evidence.rows) + len(evidence.held) == evidence.counts["data_rows"])
    evidence.held.sort()
    return evidence


def _original(store, job):
    capture = job["capture"]
    manifest, receipt, raw = queue._verified_capture(store, dict(url=job["url"], state=capture))
    when = queue._capture_timestamp_utc(manifest["captured_at"])
    _require(when is not None and when == queue._capture_timestamp_utc(capture["captured_at"])
             and manifest["sha256"] != PREVIOUS)
    return raw, dict(document_sha256=manifest["sha256"], document_bytes=manifest["byte_size"],
                     capture_id=manifest["capture_id"], capture_source_key=manifest["source_key"],
                     captured_at=manifest["captured_at"], capture_manifest_sha256=queue._digest(manifest),
                     catalogue_record_sha256=receipt["catalogue_record_sha256"])


def _masked(counts):
    """Suppress complementary categories as a group when a positive cell is small."""
    return dict.fromkeys(counts) if any(0 < v < 10 for v in counts.values()) else counts


def _keep(store, payload):
    """A competing conditional create counts as a reuse even on the first read."""
    created = False

    def create(**kwargs):
        nonlocal created
        response = store.client.put_object(**kwargs)
        created = True
        return response

    client = SimpleNamespace(put_object=create, get_object=store.client.get_object)
    digest, _ = _retain(SimpleNamespace(client=client, config=store.config), payload)
    return digest, created


def audit(store, cases, *, retain=False):
    previous, jobs = cases
    prior = _prior(store, previous)
    versions, failures, totals = [], Counter(), Counter()
    layouts, held = Counter(), Counter()
    for job in jobs:
        stage = "capture"
        try:
            raw, reference = _original(store, job)
            totals["verified"] += 1
            stage = "reader"
            try:
                evidence = _confirm(raw)
            except word.LayoutError as exc:
                _require(exc.args[0] in LAYOUT_HOLDS)
                versions.append(dict(reference, layout_hold=exc.args[0]))
                layouts[exc.args[0]] += 1
                continue
            count = len(evidence.rows)
            entry = dict(reference, pairs=count, counts=dict(evidence.counts), held=evidence.held)
            if count and retain:
                stage = "readback"
                payload = dict(SCOPE, **entry, method="campobasso_docx_cells_v1",
                               columns={"name": 1, "fiscal": 4}, cells=evidence.rows)
                entry["snapshot"], created = _keep(store, payload)
                totals["snapshots"] += 1
                totals["new_versions" if created else "reused_versions"] += 1
                totals["new_pairs" if created else "reused_pairs"] += count
                totals.update(pair["scheme"] for pair in evidence.rows)
            totals["eligible_pairs"] += count
            held.update(reason for _, reason in evidence.held)
            totals["without_pairs"] += not count
            versions.append(entry)
        except Exception:
            failures[stage] += 1
    retained = totals["reused_pairs"] + totals["new_pairs"]
    _require(len(versions) + failures.total() == len(jobs)
             and (not retain or (retained == totals["eligible_pairs"]
                                  and totals["snapshots"] + totals["without_pairs"] +
                                  layouts.total() == len(versions))))
    index = None
    if retain and not failures and retained:
        try:
            index, _ = _retain(store, dict(SCOPE, method="campobasso_docx_index_v1", jobs_sha256=JOBS,
                                           prior=prior, versions=versions))
        except Exception:
            failures["index"] += 1
    return dict(prior_pairs=prior["pairs"], verified=totals["verified"], snapshots=totals["snapshots"],
                new_versions=totals["new_versions"], reused_versions=totals["reused_versions"],
                layout_holds=layouts.total(), layout_reasons=dict(layouts), without_pairs=totals["without_pairs"],
                **_masked(dict(held_rows=held.total())),
                held_reasons=_masked({k: held[k] for k in ("name", "fiscal", "structure", "disagreement", "conflict")}),
                **_masked(dict(eligible_pairs=totals["eligible_pairs"], retained_pairs=retained)),
                **_masked(dict(new_pairs=totals["new_pairs"], reused_pairs=totals["reused_pairs"])),
                **_masked({k: totals[k] for k in ("cf", "vat", "untyped")}),
                index=index, failures=dict(failures), bindings=0, promotions=0)


def _revision():
    _require(_trusted(MARKER) and os.environ["GITHUB_REPOSITORY"] == REPOSITORY)
    sha = os.environ["GITHUB_SHA"]
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    message = event["head_commit"]["message"]
    _require(event["ref"] == "refs/heads/main" and event["repository"]["full_name"] == REPOSITORY
             and event["after"] == sha and message.split().count(MARKER) == message.count(MARKER) == 1
             and "[word-52393971951]" not in message)
    revs = subprocess.check_output(["git", "rev-parse", "HEAD", "refs/remotes/origin/main"],
                                   timeout=10, stderr=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin"})
    _require(revs.decode("ascii").splitlines() == [sha, sha])
    return sha


def main():
    label = "campobasso_applicant_history"
    stage = "authorization"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
            revision = _revision()
            stage = "cohort"
            cases = cohort()
            stage = "archive"
            config = StoreConfig.from_env()
            store = EvidenceStore(client_for(config), config)
            stage = "audit"
            result = audit(store, cases, retain=True)
            result["revision"] = revision
            message = json.dumps(result, sort_keys=True)
            _require(len(message) < 4000)
    except Exception:
        print(label, "unavailable", stage)
        return 1
    finally:
        logging.disable(previous)
    print(label, message)
    return int(bool(result["failures"]) or result["verified"] != 47 or not result["index"]
               or result["prior_pairs"] != 36 or not result["snapshots"])


if __name__ == "__main__":
    raise SystemExit(main() if not sys.argv[1:] else 1)
