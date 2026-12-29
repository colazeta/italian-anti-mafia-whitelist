"""Two frozen Word refusals of 52393971951-1. No source binding or publication."""
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
import gzip
import json
from datetime import date, datetime, timezone
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from recover_candidate_cells import Evidence, columns
from review_quarantines_914 import read
from white_list_archive.acquisition import candidate_extract as queue
from white_list_archive.acquisition import chieti_archive_preflight as legacy
from white_list_archive.acquisition import dec10_followup_review as office
from white_list_archive.acquisition.rovigo_intake import _docbook_rows
from white_list_archive.parsers import campobasso_openxml as campobasso
from white_list_archive.parsers import chieti_legacy_doc as chieti
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.semantic.fiscal_audit import CF, VAT
from white_list_archive.storage.private_observations import save_snapshot

CAMP_PROOF_REVISION = "55369265981b874faf080d2dd2cc0f81174daf95"
CHIETI_DOCUMENT = "80a0f2bbfeab09a6ce7c42082fab47dc67302d9b850302b512732a70425ba86b"
CODE = "493953deba81b05bedb43168b60266f1772e3974"
STATE = "2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a"
DAY = date(2026, 12, 28)
JOB = 162065824907
# Zero-based positions in shard 0. Twelve reused lookups precede six attempts.
TARGETS = {13: "campobasso-applicants", 16: "chieti-listed"}
PROFILES = {
    "campobasso-applicants": ("campobasso_applicants", "applicant", ".docx"),
    "chieti-listed": ("chieti_legacy_listed", "listed", ".doc"),
    "chieti-applicants": ("chieti_legacy_applicants", "applicant", ".doc"),
}
WORD_DIGEST = "b78d16fc7e7e59706ed65011981ce11e012a46e204a2ee32b64e7b2a8a34ecbb"
LOOKUP_DIGEST = "fa1a084e520bf352ae3132253aca7f4257d55ee948575528928660f5c6c9db4a"


class LayoutError(ValueError):
    """Fixed diagnostic codes only. No library or document strings."""


def cohort():
    """Reconstruct metadata only. Digests do not prove a receipt exists."""
    state = read(STATE, "state.json")
    config = read(CODE, "data/publication/multi_prefecture_pilot.json")
    catalog = read(CODE, "data/source_registry/prefecture_robots.json")
    jobs, _ = queue.select_candidate_jobs(state, config, catalog)
    profile = {key: Counter() for key in PROFILES}
    words, keys, cases = [], [], {}
    for job in jobs:
        key = job["source_key_hypothesis"]
        if key not in PROFILES:
            continue
        cfg = job["config"]
        identity = queue._identity(job, CODE)
        if ((identity["parser_hypothesis"], cfg["population_scope"], queue._suffix(job["url"]))
                != PROFILES[key] or cfg["register_key"] != job["authority_key"] + "-ordinary"):
            raise ValueError("Word route changed")
        profile[key][job["queue"]] += 1
        words.append([queue._key(identity), job["queue"], job["capture"]["capture_id"]])
    if len(jobs) != 1434 or len(words) != 88 or queue._digest(words) != WORD_DIGEST:
        raise ValueError("Word population changed")
    for shard, expected in enumerate((646, 216, 359, 213)):
        group, _ = queue.select_candidate_jobs(state, config, catalog, shard=shard, shards=4)
        if len(group) != expected:
            raise ValueError("Shard changed")
        attempts = Counter()
        sequence = queue._scheduled_jobs(group, DAY.toordinal(), attempts)
        for i in range(18):
            job = next(sequence)
            identity = queue._identity(job, CODE)
            keys.append(queue._key(identity))
            if i >= 12:
                attempts[job["queue"]] += 1
            if shard == 0 and i in TARGETS:
                if identity["source_series_hypothesis"] != TARGETS[i]:
                    raise ValueError("Different receipt target")
                cases[TARGETS[i]] = job
        if attempts != Counter(current_check=4, historical=2):
            raise ValueError("Different allocation")
    if len(set(keys)) != 72 or queue._digest(keys) != LOOKUP_DIGEST:
        raise ValueError("Frozen lookups changed")
    return profile, cases


def verified_input(store, job):
    identity = queue._identity(job, CODE)
    key = queue._key(identity)
    when = store.client.head_object(Bucket=store.config.bucket, Key=key)["LastModified"]
    if not isinstance(when, datetime) or when.utcoffset() is None:
        raise ValueError("Missing UTC time")
    utc = when.astimezone(timezone.utc)
    if utc.date() != DAY or not "22:07:08" <= utc.strftime("%H:%M:%S") <= "22:07:29":
        raise ValueError("Outside step 62")
    proof = queue._read_existing(store, key, identity)
    if (not proof or proof["code_revision"] != CODE or proof["records"]
            or proof["review_status"] != "quarantined_candidate_extraction"
            or proof["publication_approved"] is not False or proof["error_type"] != "RuntimeError"
            or proof["diagnostics"] != {"stage": "registered_reader"}):
        raise ValueError("Different refusal")
    manifest, _, raw = queue._verified_capture(store, dict(url=job["url"], state=job["capture"]))
    if (proof["capture_id"] != manifest["capture_id"]
            or proof["capture_manifest_sha256"] != queue._digest(manifest)
            or manifest["source_key"] != identity["capture_source_key"]
            or queue._capture_timestamp_utc(manifest["captured_at"])
            != queue._capture_timestamp_utc(job["capture"]["captured_at"])
            or len(raw) != identity["document_bytes"]
            or sha256(raw).hexdigest() != identity["document_sha256"]):
        raise ValueError("Different original")
    return raw, proof


def _literal(cell):
    """Preserve run adjacency and explicit separators without joining split tokens."""
    w = office.W
    pieces = []
    for p in cell.findall(w + "p"):
        text = []
        for element in p.iter():
            if element.tag == w + "t":
                text.append(element.text or "")
            elif element.tag in (w + "br", w + "cr", w + "tab"):
                text.append("\t" if element.tag == w + "tab" else "\n")
        pieces.append("".join(text))
    if list(cell.iter(w + "p")) != cell.findall(w + "p"):
        raise LayoutError("docx_nested")
    return "\n".join(pieces)


def campobasso_table(raw):
    """Use the bounded DOCX physical census before reading literal cells."""
    profile = office.docx_table_profile(raw)
    if profile["tables"] != 1:
        raise LayoutError("docx_table_count")
    with ZipFile(BytesIO(raw)) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    w = office.W
    rows = root.findall(f"{w}body/{w}tbl/{w}tr")
    if len(rows) != profile["counts"]["physical_rows"]:
        raise LayoutError("docx_census")
    # Reject explicit merges, hidden text, revisions and fields.
    table = []
    for row in rows:
        if any(row.find(".//" + w + tag) is not None for tag in (
                "gridSpan", "vMerge", "hMerge", "gridBefore", "gridAfter", "vanish", "del",
                "ins", "moveFrom", "moveTo", "instrText", "fldSimple", "fldChar", "drawing")):
            raise LayoutError("docx_geometry")
        table.append(tuple(_literal(cell) for cell in row.findall(w + "tc")))
    return [table]


def chieti_tables(raw):
    """Keep the original DocBook table and row boundaries across repeated sectors."""
    if not raw.startswith(legacy.OLE) or len(raw) > legacy.MAX_BYTES:
        raise LayoutError("doc_type")
    with TemporaryDirectory() as work, TemporaryFile() as output:
        path = Path(work) / "candidate.doc"
        path.write_bytes(raw)
        proc = subprocess.run(["antiword", "-x", "db", str(path)], stdout=output,
                              stderr=subprocess.DEVNULL, env={"HOME": work, "LANG": "C.UTF-8"},
                              timeout=30, check=False)
        if proc.returncode or not 0 < output.tell() <= legacy.MAX_XML:
            raise LayoutError("doc_conversion")
        output.seek(0)
        return docbook_tables(output.read(legacy.MAX_XML + 1))


def docbook_tables(xml):
    # Reject unreviewed declarations, nested rows and out-of-bound XML first.
    checked, _ = _docbook_rows(xml)
    profile = legacy.profile_docbook(xml.decode("utf-8"), "listed")
    if "review_code" in profile or profile["counts"]["physical_rows"] != len(checked):
        raise LayoutError("doc_census")
    root = ET.fromstring(xml)
    tables = []
    for table in root.findall(".//informaltable"):
        groups = table.findall(".//tgroup")
        if len(groups) != 1 or groups[0].get("cols") != "6":
            raise LayoutError("doc_columns")
        rows = []
        for row in table.findall(".//row"):
            cells = row.findall("./entry")
            if any(set(cell.attrib) & {"namest", "nameend", "morerows", "spanname"} for cell in cells):
                raise LayoutError("doc_geometry")
            rows.append(tuple(" ".join(cell.itertext()) for cell in cells))
        tables.append(rows)
    if [row for table in tables for row in table] != checked:
        raise LayoutError("doc_boundaries")
    return tables


def _label(text):
    return re.sub(r"[\s.,’'/:_-]", "", text.casefold())


def _header(row, applicant):
    labels = [_label(cell) for cell in row]
    if columns(row) != (len(row), 0, 3 if applicant else 2) or not labels[1].startswith("sede"):
        return False
    if applicant:
        return (labels[4].startswith("attivit") and labels[5].startswith("datadipresentazione")
                and (len(row) == 6 or labels[6] == "esito"))
    return "iscrizione" in labels[3] and "scadenz" in labels[4]


def _dates(row, applicant):
    if applicant:
        try:
            return bool(campobasso._source_date(row[5]))
        except RuntimeError:
            return False
    start, end = (chieti._source_date(cell) for cell in row[3:5])
    return bool(start and end and start <= end)


def _cell_profile(tables):
    """Fixed aggregate bins only. A matching cell is never a substitute header."""
    counts = Counter()
    for table in tables:
        has_header = False
        for row in table:
            if len(row) != 6:
                counts["width_errors"] += 1
                continue
            if not any(map(_clean, row)):
                counts["blank"] += 1
            elif _header(row, False):
                counts["headers"] += 1
                has_header = True
            elif (_label(row[0]).startswith("ragionesociale") or columns(row) is not None
                  or any("iscrizione" in _label(x) or "scadenz" in _label(x) for x in row[3:5])):
                counts["unresolved_labels"] += 1
                counts["matched_name_label"] += _label(row[0]) in ("ragionesociale", "denominazione")
                counts["matched_fiscal_label"] += columns(row) == (6, 0, 2)
                counts["matched_seat_label"] += _label(row[1]).startswith("sede")
                counts["matched_date_labels"] += ("iscrizione" in _label(row[3])
                                                  and "scadenz" in _label(row[4]))
                has_header = False
            else:
                counts["below_header" if has_header else "without_header"] += 1
                counts["ordered_dates"] += _dates(row, False)
        counts["tables"] += 1
    return dict(counts)


def extract(key, raw, *, partition=False, layout=None):
    if key not in TARGETS.values():
        raise ValueError("No frozen refusal")
    applicant = key == "campobasso-applicants"
    tables = campobasso_table(raw) if applicant else chieti_tables(raw)
    if partition:
        if applicant:
            raise ValueError("No DOCX partition")
        if layout is not None:
            layout.update(_cell_profile(tables))
    result = Evidence()
    for t, table in enumerate(tables, 1):
        active = None
        for n, row in enumerate(table, 1):
            result.counts["physical_rows"] += 1
            if len(row) not in ((6, 7) if applicant else (6,)):
                raise LayoutError("row_width")
            if not any(map(_clean, row)):
                result.counts["blank"] += 1
                continue
            if (_label(row[0]).startswith("ragionesociale") or columns(row) is not None
                    or (partition and any("iscrizione" in _label(x) or "scadenz" in _label(x)
                                          for x in row[3:5]))):
                if not _header(row, applicant):
                    if partition:
                        active = None
                        result.add((t, n), None, None, "unresolved_label")
                        continue
                    raise LayoutError("header")
                result.counts["headers"] += 1
                active = len(row)
                continue
            if len(row) != active:
                if partition:
                    result.add((t, n), None, None, "no_local_header")
                    continue
                raise LayoutError("missing_header")
            name, code = row[0], row[3 if applicant else 2]
            # Permit just one contiguous, labelled or bare identifier. Preserve
            # the full cell separately. The label never establishes ownership.
            token = re.fullmatch(rf"(?:(?:{CF}|{VAT})\s*[:=-]?\s*)?([0-9]{{11}}|[A-Z0-9]{{16}})",
                                 code.strip(), re.I | re.ASCII) if code.isascii() else None
            reason = None
            if not _clean(row[1]) or not _dates(row, applicant):
                reason = "structure"
            elif any(char in name for char in "\ufffd\t\n\r"):
                reason = "name"
            before = len(result.rows)
            result.add((t, n), name, token[1] if token else None, reason)
            if len(result.rows) > before:
                result.rows[-1].update(fiscal_cell=code, identifier_literal=token[1])
    counts = result.counts
    counts.update(tables=len(tables), data_rows=len(result.rows) + len(result.held))
    if (not counts["data_rows"] or not counts["headers"]
            or counts["physical_rows"] != counts["data_rows"] + counts["headers"] + counts["blank"]):
        raise LayoutError("row_balance")
    return result


def _reuse_campobasso(store, snapshot):
    """Prove byte equality with the 36 retained pairs, including prior revision."""
    if (len(snapshot["cells"]) != 36 or snapshot["held"]
            or snapshot["hypothesis"] != "campobasso-applicants"
            or snapshot["counts"] != dict(tables=1, physical_rows=40, data_rows=36, headers=4)):
        raise ValueError("Different Campobasso cohort")
    previous = dict(snapshot, revision=CAMP_PROOF_REVISION)
    digest = queue._digest(previous)
    obj = store.client.get_object(Bucket=store.config.bucket,
                                  Key=f"history/v1/observations/{digest}.json.gz")
    with closing(obj["Body"]) as stream, gzip.GzipFile(fileobj=stream) as f:
        content = f.read(1_000_001)
    if len(content) > 1_000_000 or sha256(content).hexdigest() != digest:
        raise ValueError("Previous snapshot mismatch")
    return digest


def run(store, revision=None, *, partition=False):
    """Read-only by default. An explicit trusted SHA enables private proof retention."""
    if revision is not None and not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("Missing revision")
    profile, cases = cohort()
    report = dict(profile=profile, verified_receipts=0, inspected=0, retained_pairs=0,
                  promotions=0, outcomes=[], failed=[])
    for key, job in cases.items():
        outcome = {"hypothesis": key}
        report["outcomes"].append(outcome)
        stage = "receipt"
        try:
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                raw, proof = verified_input(store, job)
                report["verified_receipts"] += 1
                outcome.update(previous_rows=len(proof["records"]))
                stage = "layout"
                chieti_retry = partition and key == "chieti-listed"
                if chieti_retry:
                    if sha256(raw).hexdigest() != CHIETI_DOCUMENT:
                        raise LayoutError("different_chieti_document")
                    outcome["layout"] = {}
                    evidence = extract(key, raw, partition=True, layout=outcome["layout"])
                else:
                    evidence = extract(key, raw)
                report["inspected"] += 1
                outcome.update(counts=dict(evidence.counts), eligible_pairs=len(evidence.rows),
                               held=Counter(reason for _, reason in evidence.held))
                if not evidence.rows:
                    stage = "no_pair"
                    raise ValueError("No field evidence")
                if revision is not None:
                    stage = "retention"
                    snapshot = dict(schema_version=1, method="word_cells_52393971951_v1",
                                    revision=revision, prior_revision=CODE, robot_state=STATE,
                                    run=52393971951, attempt=1, job=JOB, hypothesis=key,
                                    refusal=proof["payload_sha256"], capture_id=proof["capture_id"],
                                    capture_manifest_sha256=proof["capture_manifest_sha256"],
                                    document_sha256=sha256(raw).hexdigest(),
                                    columns={"name": 1, "fiscal": 4 if key == "campobasso-applicants" else 3},
                                    counts=dict(evidence.counts), cells=evidence.rows, held=evidence.held,
                                    publication_approved=False, edition_verified=False, binding_approved=False)
                    if partition and key == "campobasso-applicants":
                        outcome["snapshot"] = _reuse_campobasso(store, snapshot)
                        outcome["reused"] = True
                    else:
                        if chieti_retry:
                            snapshot.update(method="word_cells_52393971951_v2")
                        if save_snapshot(store, snapshot) != queue._digest(snapshot):
                            raise ValueError("Readback identity")
                        outcome["snapshot"] = queue._digest(snapshot)
                    report["retained_pairs"] += len(evidence.rows)
                    outcome["retained_pairs"] = len(evidence.rows)
        except LayoutError as exc:
            report["failed"].append(dict(hypothesis=key, stage=stage, reason=exc.args[0]))
        except Exception:
            report["failed"].append(dict(hypothesis=key, stage=stage))
    return report


def main():
    """Only an explicit push on protected main can retain this aggregate proof."""
    import logging
    import os
    import review_candidate_receipts as prior

    revision = os.getenv("GITHUB_SHA", "")
    if (os.getenv("GITHUB_REF") != "refs/heads/main" or os.getenv("GITHUB_JOB") != "replay-916"
            or os.getenv("GITHUB_EVENT_NAME") != "push" or not re.fullmatch("[a-f0-9]{40}", revision)):
        return 1
    logging.disable(logging.CRITICAL)
    try:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        head = event["head_commit"]
        if head["id"] != revision or "[word-52393971951]" not in head["message"]:
            return 1
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            config = prior.StoreConfig.from_env()
            store = prior.EvidenceStore(prior.client_for(config), config)
            if "[word-sectors]" in head["message"]:
                result = run(store, revision, partition=True)
                retained = [v for v in result["outcomes"] if v.get("reused")]
                if (len(retained) != 1 or retained[0]["hypothesis"] != "campobasso-applicants"
                        or retained[0].get("retained_pairs") != 36):
                    result["failed"].append(dict(hypothesis="campobasso-applicants", stage="reuse"))
            else:
                result = run(store, revision)
            message = json.dumps(result, sort_keys=True)
            if len(message) > 6000:
                raise ValueError("Aggregate limit")
    except Exception:
        print("candidate_word_evidence unavailable")
        return 1
    print("candidate_word_evidence", message)
    return int(bool(result["failed"]) or result["inspected"] != 2 or result["verified_receipts"] != 2
               or result["retained_pairs"] <= 0 or result["promotions"] != 0
               or {r["hypothesis"] for r in result["outcomes"]} != set(TARGETS.values())
               or any(r.get("retained_pairs", 0) <= 0 for r in result["outcomes"])
               or sum(r["retained_pairs"] for r in result["outcomes"]) != result["retained_pairs"])


if __name__ == "__main__":
    raise SystemExit(main())
