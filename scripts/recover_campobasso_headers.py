"""Private increments only for the Campobasso DOCX holds in job 162377900610."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import subprocess

from docx import Document

import recover_campobasso_applicants as prior
from fiscal_word_cells import W, _xml_cell
from recover_five_cells import _read, _require
from review_word_continuations import _fiscal

word = prior.word
MARKER = "[campobasso-headers]"
INDEX = "ec0dce2da76684ece726844b7f11257f731cf52cc7a12b6e9399e53e077a5ebc"
COLUMNS = dict(name=1, fiscal=4)
REFERENCE = ("document_sha256", "document_bytes", "capture_id", "capture_source_key",
             "captured_at", "capture_manifest_sha256", "catalogue_record_sha256")
BALANCE = dict(snapshots=46, pairs=1177, held=17, layout=1)


def _proof(store, digest):
    obj = json.loads(_read(store, digest))
    _require(prior.queue._digest(obj) == digest)
    return obj


def _population(obj):
    counts, cells, held = obj["counts"], obj["cells"], obj["held"]
    positions = [item["position"] for item in cells] + [loc for loc, _ in held]
    _require(counts["tables"] == 1 and counts["headers"] > 0
             and counts["physical_rows"] == counts["headers"] + counts.get("blank", 0) + len(positions)
             and counts["data_rows"] == len(positions) == len(set(map(tuple, positions)))
             and all(t == 1 and 1 <= r <= counts["physical_rows"] for t, r in positions)
             and obj["columns"] == COLUMNS and obj["publication_approved"] is False
             and obj["binding_approved"] is False and obj["edition_verified"] is False)


def _targets(store):
    """Read the fixed index and every prior pair object, without reopening successful originals."""
    previous, jobs = prior.cohort()
    index = _proof(store, INDEX)
    first = dict(document_sha256=prior.PREVIOUS, capture_id=previous["capture"]["capture_id"],
                 snapshot=word.CAMP_SNAPSHOT, pairs=36)
    _require(index == dict(prior.SCOPE, method="campobasso_docx_index_v1", jobs_sha256=prior.JOBS,
                           prior=first, versions=index["versions"]))
    proof = _proof(store, first["snapshot"])
    _population(proof)
    _require(proof["revision"] == word.CAMP_PROOF_REVISION and proof["hypothesis"] == prior.SOURCE
             and proof["document_sha256"] == prior.PREVIOUS and proof["capture_id"] == first["capture_id"]
             and len(proof["cells"]) == 36 and not proof["held"]
             and proof["counts"] == dict(tables=1, physical_rows=40, data_rows=36, headers=4))
    totals, targets = Counter(), []
    seen = {word.CAMP_SNAPSHOT}
    for job, entry in zip(jobs, index["versions"], strict=True):
        capture = job["capture"]
        _require(entry["document_sha256"] == capture["sha256"]
                 and entry["document_bytes"] == capture["byte_size"]
                 and entry["capture_id"] == capture["capture_id"]
                 and entry["capture_source_key"] == capture["source_key"]
                 and prior.queue._capture_timestamp_utc(entry["captured_at"])
                 == prior.queue._capture_timestamp_utc(capture["captured_at"]))
        if "layout_hold" in entry:
            _require(entry["layout_hold"] == "header" and entry.keys() == {*REFERENCE, "layout_hold"})
            totals["layout"] += 1
            targets.insert(0, (job, entry, None))
            continue
        digest = entry["snapshot"]
        _require(digest not in seen and entry.keys() == {*REFERENCE, "snapshot", "pairs", "counts", "held"})
        seen.add(digest)
        saved = _proof(store, digest)
        _population(saved)
        _require(saved == dict(prior.SCOPE, method="campobasso_docx_cells_v1", columns=COLUMNS,
                               cells=saved["cells"], **{k: v for k, v in entry.items() if k != "snapshot"})
                 and 0 < len(saved["cells"]) == entry["pairs"]
                 and all(item["scheme"] == "untyped" for item in saved["cells"]))
        totals.update(snapshots=1, pairs=entry["pairs"], held=len(entry["held"]))
        # A joint label can explain a fiscal refusal. Never retry a missing
        # name, date, office, contradictory label or reader disagreement.
        positions = {r for (_, r), reason in entry["held"] if reason == "fiscal"}
        if positions:
            targets.append((job, entry, positions))
    _require(totals == BALANCE)
    return targets


def _segment(rows):
    """A blank, unconfirmed heading or change of width ends the local block."""
    current = None
    for n, row in enumerate(rows, 1):
        _require(len(row) in (6, 7))
        if not any(map(word._clean, row)):
            current = None
            yield "blank", None
        elif word._header(row, True):
            current = n
            yield "header", n
        elif (word._label(row[0]).startswith("ragionesociale") or word.columns(row) is not None
              or word._label(row[5]).startswith("data")
              or word._label(row[4]).startswith(("attivitàpercui", "attivitapercui"))
              or any(word._label(text) in {"sedelegale", "sedesecondaria", "codicefiscale",
                                          "partitaiva", "esito"} for text in row)
              or not any(map(word._clean, row[:6]))):
            current = None
            yield "label_hold", None
        else:
            if current and len(rows[current - 1]) != len(row):
                current = None
            yield "body", current


def _pair(row, line, n, header, label, retry):
    """One exact literal in a single visible text run, in its own physical field."""
    name, code = row[0], row[3]
    if (not word._clean(row[1]) or not word._dates(row, True)
            or any(c in name for c in "\ufffd\t\n\r") or any(c in code for c in "\t\r\n")):
        return None
    token, _ = _fiscal(code)
    if not token or sum(token in (node.text or "") for node in line.cells[3]._tc.iter(W + "t")) != 1:
        return None
    if retry and code.isascii() and re.fullmatch(
            rf"(?:(?:{word.CF}|{word.VAT})\s*[:=-]?\s*)?([0-9]{{11}}|[A-Z0-9]{{16}})",
            code.strip(), re.I | re.ASCII):
        return None
    evidence = word.Evidence()
    evidence.add((1, n), name, token)
    if not evidence.rows:
        return None
    pair = dict(evidence.rows[0], identifier_literal=token, fiscal_cell=code,
                header_row=header, fiscal_header=label)
    scheme = prior._scheme(label, pair)
    if scheme != "conflict":
        return dict(pair, scheme=scheme)
    return None


def _increment(raw, positions):
    """Segment the two readings independently. Never borrow another block's heading."""
    primary, = word.campobasso_table(raw)
    table, = Document(BytesIO(raw)).tables
    lines = list(table.rows)
    secondary = [tuple(cell.text for cell in line.cells) for line in lines]
    labels, cells, counts = {}, [], Counter()
    for n, (row, other, line, first, second) in enumerate(zip(
            primary, secondary, lines, _segment(primary), _segment(secondary), strict=True), 1):
        kind, anchor = first
        counts[kind] += 1
        if row != other or first != second or not anchor:
            continue
        if not all(_xml_cell(cell._tc) == (value, True)
                   for cell, value in zip(line.cells, row, strict=True)):
            continue
        if kind == "header":
            labels[n] = row
        elif kind == "body" and anchor in labels and (positions is None or n in positions):
            pair = _pair(row, line, n, anchor, labels[anchor][3], positions is not None)
            if pair:
                cells.append(pair)
    _require(counts.total() == len(lines) and len(cells) <= counts["body"])
    if positions is None:
        _require(counts["label_hold"] > 0)
    else:
        _require(all(1 <= n <= len(lines) for n in positions) and len(cells) <= len(positions))
    return dict(counts=dict(counts), physical_rows=len(lines), cells=cells,
                headers=[[i, labels[i]] for i in sorted({p["header_row"] for p in cells})])


def audit(store, *, retain=False):
    """The only write is a read-back-verified delta, conditional on its content address."""
    targets = _targets(store)
    changes, total, layout = [], 0, 0
    schemes = Counter()
    for job, entry, positions in targets:
        raw, reference = prior._original(store, job)
        _require(reference == {k: entry[k] for k in REFERENCE})
        change = _increment(raw, positions)
        if change["cells"]:
            changes.append(dict(reference, previous=entry.get("snapshot"), **change))
            total += len(change["cells"])
            schemes.update(item["scheme"] for item in change["cells"])
            if positions is None:
                layout = len(change["cells"])
    digest, created = None, False
    if retain and total:
        payload = dict(prior.SCOPE, method="campobasso_docx_increments_v1", index_sha256=INDEX,
                       jobs_sha256=prior.JOBS, baseline=BALANCE, columns=COLUMNS, versions=changes)
        digest, created = prior._keep(store, payload)
        _require(digest == prior.queue._digest(payload))
    # Keep one aggregate for all increments. The 17 former holds must not be
    # separable from their small complements or the previously unread table.
    return dict(index=INDEX, prior_pairs=36 + BALANCE["pairs"], prior_held=BALANCE["held"],
                prior_snapshots=1 + BALANCE["snapshots"], layout_reviewed=1, delta=digest,
                **prior._masked(dict(eligible_pairs=total, retained_pairs=total if digest else 0,
                                     new_pairs=total if created else 0,
                                     reused_pairs=total if digest and not created else 0)),
                **prior._masked({k: schemes[k] for k in ("cf", "vat", "untyped")}),
                **prior._masked(dict(layout_pairs=layout, previous_increments=total-layout,
                                     previous_unresolved=BALANCE["held"] - (total-layout))),
                bindings=0, promotions=0, publication_approved=False)


def _revision():
    _require(prior._trusted(MARKER) and os.environ["GITHUB_REPOSITORY"] == prior.REPOSITORY)
    sha = os.environ["GITHUB_SHA"]
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    message = event["head_commit"]["message"]
    _require(event["ref"] == "refs/heads/main" and event["repository"]["full_name"] == prior.REPOSITORY
             and event["after"] == sha and message.split().count(MARKER) == message.count(MARKER) == 1
             and prior.MARKER not in message and "[word-52393971951]" not in message)
    revs = subprocess.check_output(["git", "rev-parse", "HEAD", "refs/remotes/origin/main"],
                                   timeout=10, stderr=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin"})
    _require(revs.decode("ascii").splitlines() == [sha, sha])
    return sha


def main():
    stage = "authorization"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
            revision = _revision()
            stage = "archive"
            config = StoreConfig.from_env()
            result = audit(EvidenceStore(client_for(config), config), retain=True)
            result["revision"] = revision
            message = json.dumps(result, sort_keys=True, allow_nan=False)
            _require(len(message) < 4000)
    except Exception:
        print("campobasso_headers unavailable", stage)
        return 1
    finally:
        logging.disable(previous)
    print("campobasso_headers", message)
    return int(not result["delta"])


if __name__ == "__main__":
    raise SystemExit(main())
