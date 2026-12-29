"""Read-only evidence on the 13 new refusals of 52421045221-1.

Never call the worker or a publishing route. Only counts, fixed diagnostic
codes and reviewed hypotheses may leave this process.
"""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timezone
from hashlib import sha256
from io import BytesIO, StringIO
import json
import logging
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import recover_candidate_cells as cells
from review_quarantines_914 import diagnose, read
from white_list_archive.acquisition import candidate_extract as queue
from white_list_archive.parsers import candidate_pdf_tables as pdf
from white_list_archive.parsers.multi_prefecture_tables import _clean

CODE = "04fa147cfc248882edd99177442c2d353bc51614"
STATE = "506e681e4b7ac85ac57ede4c2845612c982216d1"
DAY = date(2026, 12, 29)
# Inclusive UTC seconds from the unbound extraction step of each job.
WINDOWS = (
    (162157141905, "01:06:12", "01:06:32"),
    (162157141952, "00:59:34", "01:00:01"),
    (162157142053, "01:03:49", "01:04:12"),
    (162157142020, "01:05:04", "01:05:33"),
)
# Files, current files, reads, and zero-based indices of uncached outcomes.
# Reuses interleave with attempts and never increment either queue counter.
SCHEDULE = (
    (629, 268, 12, (2, 4, 6, 8, 10, 11)),
    (218, 23, 12, (0, 2, 4, 5, 6, 11)),
    (331, 17, 7, (0, 2, 3, 4, 5, 6)),
    (213, 19, 16, (2, 5, 11, 13, 14, 15)),
)
HOLDS = (
    {2: ("sassari-combined", "registered_reader"), 4: ("viterbo-applicants", "header_pdf"),
     10: ("cosenza-combined", "record_contract")},
    {0: ("firenze-listed", "header_sheet"), 2: ("perugia-applicants", "header_pdf"),
     5: ("roma-applicants", "header_pdf"), 6: ("perugia-listed", "header_pdf")},
    {0: ("fermo-applicants", "header_sheet"), 2: ("trento-listed", "header_pdf"),
     4: ("udine-listed", "header_pdf"), 5: ("udine-listed", "header_pdf"),
     6: ("avellino-listed", "header_pdf")},
    {15: ("parma-operational", "record_contract")},
)
LOOKUPS = "331b00f323da502b60fe90a4ac67317732f4f9228cde4304192c1f007df7e3c9"


def cohort():
    """Identify lookup targets, not evidence that the private receipts exist."""
    state = read(STATE, "state.json")
    config = read(CODE, "data/publication/multi_prefecture_pilot.json")
    catalog = read(CODE, "data/source_registry/prefecture_robots.json")
    cases, keys = [], []
    for shard, (total, current, reads, fresh) in enumerate(SCHEDULE):
        jobs, _ = queue.select_candidate_jobs(state, config, catalog, shard=shard, shards=4)
        if (len(jobs) != total or sum(j["queue"] == "current_check" for j in jobs) != current
                or not HOLDS[shard].keys() <= set(fresh) or fresh[-1] != reads - 1):
            raise ValueError("Frozen shard drift")
        attempts = Counter()
        sequence = queue._scheduled_jobs(jobs, DAY.toordinal(), attempts)
        for index in range(reads):
            job = next(sequence)
            identity = queue._identity(job, CODE)
            held = index in HOLDS[shard]
            keys.append([queue._key(identity), job["capture"]["capture_id"], job["queue"], index in fresh, held])
            if index in fresh:
                attempts[job["queue"]] += 1
            if held:
                source, stage = HOLDS[shard][index]
                if (identity["source_series_hypothesis"] != source or job["capture"]["http_status"] != 200
                        or identity["parser_hypothesis"] != job["config"]["parser"]):
                    raise ValueError("Different hypothesis")
                cases.append((shard, index, job, identity, stage))
        if attempts != Counter(current_check=4, historical=2):
            raise ValueError("Attempt allocation changed")
    if len(cases) != 13 or len({v[0] for v in keys}) != 47 or queue._digest(keys) != LOOKUPS:
        raise ValueError("Frozen lookup drift")
    return cases


def verified_bytes(store, shard, index, job, identity, stage):
    if (identity != queue._identity(job, CODE)
            or HOLDS[shard][index] != (identity["source_series_hypothesis"], stage)):
        raise ValueError("Unexpected lookup")
    key = queue._key(identity)
    when = store.client.head_object(Bucket=store.config.bucket, Key=key)["LastModified"]
    if not isinstance(when, datetime) or when.utcoffset() is None:
        raise ValueError("Missing UTC time")
    utc = when.astimezone(timezone.utc)
    _, start, end = WINDOWS[shard]
    if utc.date() != DAY or not start <= utc.strftime("%H:%M:%S") <= end:
        raise ValueError("Receipt outside job window")
    proof = queue._read_existing(store, key, identity)
    error = "RuntimeError" if stage == "registered_reader" else "ValueError"
    if (not proof or proof["code_revision"] != CODE or proof["records"]
            or proof["review_status"] != "quarantined_candidate_extraction"
            or proof["diagnostics"] != {"stage": stage} or proof["error_type"] != error
            or proof["publication_approved"] is not False or proof["qa_flags"]):
        raise ValueError("Different refusal")
    capture = job["capture"]
    manifest, _, raw = queue._verified_capture(store, dict(url=job["url"], state=capture))
    stamp = queue._capture_timestamp_utc(capture["captured_at"])
    if (not stamp or stamp > utc or stamp != queue._capture_timestamp_utc(manifest["captured_at"])
            or proof["capture_id"] != manifest["capture_id"] or manifest["capture_id"] != capture["capture_id"]
            or manifest["source_key"] != identity["capture_source_key"]
            or manifest["content_type"] != capture["content_type"]
            or manifest["reference_date"] != capture["reference_date"]
            or proof["capture_manifest_sha256"] != queue._digest(manifest)
            or len(raw) != identity["document_bytes"] or sha256(raw).hexdigest() != identity["document_sha256"]):
        raise ValueError("Different original")
    return raw


def _check_archive(raw):
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        if len(members) > 500 or sum(m.file_size for m in members) > 40_000_000:
            raise ValueError("Workbook bound")


def reproduce(job, raw, stage):
    """Reuse the diagnostic reader, then require the actual failed stage."""
    suffix = queue._suffix(job["url"])
    if not 0 < len(raw) <= 8_000_000:
        raise ValueError("Unreviewed size")
    if suffix == ".xlsx":
        _check_archive(raw)
    elif suffix != ".pdf" or not raw.startswith(b"%PDF-"):
        raise ValueError("Unexpected input")
    with TemporaryDirectory() as root:
        path = Path(root) / ("candidate" + suffix)
        path.write_bytes(raw)
        result = diagnose(job, path)
    if stage == "record_contract":
        if result != {"reason": "empty_batch"}:
            raise ValueError("Unconfirmed contract failure")
    else:
        module = {"header_pdf": "candidate_pdf_tables", "header_sheet": "candidate_sheet_headers",
                  "registered_reader": "sassari_openxml"}[stage]
        expected = "RuntimeError" if stage == "registered_reader" else "ValueError"
        if result.get("error") != expected or not any(x.startswith(module + "@") for x in result.get("at", ())):
            raise ValueError("Refusal not reproduced")
    return result


def _sheet_rows(sheet):
    """Scan real cells, ignoring trailing formatting but never clipping values."""
    from openpyxl.worksheet._reader import WorkSheetParser
    rows = {}
    previous = 0
    with sheet._get_source() as stream:
        parser = WorkSheetParser(stream, sheet._shared_strings, data_only=False, epoch=sheet.parent.epoch)
        for number, row in parser.parse():
            if number <= previous:
                raise ValueError("Invalid row order")
            previous = number
            used = [c for c in row if c["value"] is not None]
            if not used:
                continue
            cols = [c["column"] for c in used]
            if (number > 12000 or min(cols) < 1 or max(cols) > 64 or cols != sorted(set(cols))
                    or any(c["row"] != number for c in used)):
                raise ValueError("Cell outside table bounds")
            values = [None] * max(7, max(cols))
            for c in used:
                values[c["column"] - 1] = c["value"]
            rows[number] = (values, any(c["data_type"] in ("f", "e") for c in used))
    return rows


def workbook(source, raw):
    from openpyxl import load_workbook
    from white_list_archive.parsers import arezzo_openxml as arezzo, fermo_openxml as fermo
    from white_list_archive.acquisition import fermo_successor_profile as successor
    if source == "sassari-combined":
        return cells.extract(source, raw)
    if source not in ("firenze-listed", "fermo-applicants"):
        raise ValueError("Unreviewed sheet")
    _check_archive(raw)
    out = cells.Evidence()
    book = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        if not 1 <= len(book.worksheets) <= 24:
            raise ValueError("Sheet count")
        for number, sheet in enumerate(book.worksheets, 1):
            if sheet.sheet_state != "visible":
                raise ValueError("Hidden sheet")
            rows = _sheet_rows(sheet)
            out.counts["sheets"] += 1
            if not rows:
                continue
            out.counts["populated_rows"] += len(rows)
            out.counts["cells"] += sum(len(v) for v, _ in rows.values())
            if out.counts["populated_rows"] > 12000 or out.counts["cells"] > 150000:
                raise ValueError("Sheet bounds")
            applicant = source == "fermo-applicants"
            header = 9 if applicant else 5
            if header not in rows or any(bad for i, (_, bad) in rows.items() if i <= header):
                raise ValueError("Missing or nonliteral header")
            if applicant:
                fermo._validate_title_and_header([(i, v) for i, (v, _) in rows.items() if i <= header],
                                                 population="applicant")
            else:
                arezzo._validate_listed_header([rows.get(i, ([], False))[0] for i in range(1, 6)], "")
                labels = [_clean(x).casefold() for x in rows[5][0]]
                for label, slot in (("denominazione", 0), ("sede legale", 1), ("codice fiscale", 3),
                                    ("data iscrizione", 4), ("data scadenza", 5)):
                    if [i for i, v in enumerate(labels) if label in v] != [slot]:
                        raise ValueError("Ambiguous sheet labels")
            out.counts["headers"] += 1
            for i, (v, formula) in rows.items():
                if i <= header:
                    continue
                if applicant:
                    kind = successor._row_class(v, 7)
                    out.counts[kind] += 1
                    if kind in ("blank", "ordinal_only") and not formula:
                        continue
                    if kind != "candidate":
                        out.add((number, i), None, None, "outside_or_unresolved")
                        continue
                name, seat = (1, 2) if applicant else (0, 1)
                if formula or not isinstance(v[seat], str) or not _clean(v[seat]):
                    out.add((number, i), None, None, "nonliteral_or_missing")
                else:
                    out.add((number, i), v[name], v[3])
    finally:
        book.close()
    # The independent successor check saw 160 ordinal-only slots. They
    # are not failed fields. The formula outside the contract stays held.
    if sha256(raw).hexdigest() == "b30dc4e8bd6ff8c8559196009751d09b64c0f9bec566ea6a18049251fd0bf640":
        previous = successor.profile(raw, "applicant")
        expected = dict(blank=1, candidate=68, ordinal_only=160, outside_contract=1, unresolved=0)
        if (previous["physical"] != expected or previous["body_slots"] != 230 or previous["formula_cells"] != 1
                or not previous["title_header_match"] or previous["extraction_reconciled"] is not False
                or any(out.counts[k] != expected[k] for k in expected if k != "blank") or len(out.seen) != 69):
            raise ValueError("Fermo physical profile changed")
        out.counts.update(body_slots=230, blank=1, formula_cells=1)
    return out


def _viterbo(out, page, p, pages):
    from white_list_archive.parsers import viterbo_pages as v
    text = page.extract_text(layout=True, x_tolerance=1, y_tolerance=2) or ""
    words = v._words(page)
    codes = re.findall(r"Codice\s+Fiscale(?:\s+o\s+P\.I:|/pIVA)\s+([A-Z0-9]+)\b", text, re.I)
    dates = re.findall(r"Data\s+Richiesta\s+Iscrizione\s+(\d{2}/\d{2}/\d{4})", text, re.I)
    if (text.count(f"Ditta/Società {p} di {pages}") != 1 or len(codes) != 1 or len(dates) != 1
            or not pdf._calendar(dates[0], "viterbo") or re.search(r"Prima\s+Iscrizione|Scadenza", text, re.I)):
        out.add((p,), None, None, "applicant_labels")
        return
    start, end = (v._unique(words, key, p) for key in ("RagioneSociale", "Indirizzo"))
    name = v._band(words, x_min=start["x1"] + 5, x_max=450, y_min=start["top"] - 4, y_max=end["top"] - 5)
    out.add((p,), name, codes[0])


def _positioned(out, source, page, p):
    from white_list_archive.parsers import roma_positioned as r, udine_positioned as u
    words = page.extract_words(x_tolerance=1, y_tolerance=2, keep_blank_chars=False, use_text_flow=False)
    if source == "roma-applicants":
        starts, excluded = r._row_starts(words, listed=False)
        out.counts["excluded_anchors"] += sum(excluded.values())
        for i, top in enumerate(starts):
            lo = top - 3
            hi = starts[i+1] - 3 if i+1 < len(starts) else 540
            name = r._text_in_band(words, 0, 168, lo, hi)
            office = r._text_in_band(words, 168, 264, lo, hi)
            code = r._text_in_band(words, 325, 426, lo, hi)
            stamp = r._text_in_band(words, 426, 492, lo, hi)
            valid = office and code == r._aligned_identifier(words, top) and pdf._calendar(stamp, "roma")
            out.add((p, i+1), name, code, None if valid else "anchor")
        return
    headings = u._section_headings(words)
    starts = u._listed_identifier_anchors(words)
    for i, y in enumerate(starts):
        lo, hi = u._row_bounds(y, starts, i, headings, float(page.height))
        name = u._text_in_band(words, 45, 235, lo, hi)
        seat = u._text_in_band(words, 235, 470, lo, hi)
        try:
            code = u._row_identifier(words, lo, hi, page=p, row=i+1, source_key=source)
            dates = u._row_dates(words, lo, hi, expected=2, page=p, row=i+1, source_key=source)
        except RuntimeError:
            out.add((p, i+1), None, None, "anchor")
            continue
        a, b = [pdf._calendar(x, "udine") for x in dates]
        out.add((p, i+1), name, code, None if seat and a and b and a <= b else "anchor")


def _avellino(out, page, p):
    from white_list_archive.parsers import avellino_positioned as a
    layout = a._LISTED
    words = page.extract_words(use_text_flow=False, keep_blank_chars=False, x_tolerance=2, y_tolerance=3)
    dates = sorted((s for s in a._date_spans(words) if layout.anchor_x_min <= s["x0"] < layout.anchor_x_max),
                   key=lambda s: s["top"])
    if any(n["top"] - d["top"] < 4 for d, n in zip(dates, dates[1:])):
        raise ValueError("Ambiguous dates")
    for i, (anchor, (lo, hi)) in enumerate(zip(dates, a._row_bounds(dates, page.height), strict=True), 1):
        row = {k: a._text_in_band(words, x, y, lo, hi) for k, x, y in layout.columns}
        valid = row["office"] and row["activities"] and pdf._calendar(anchor["value"], "avellino")
        out.add((p, i), row["name"], row["identifier"], None if valid else "anchor")


def _table(out, cfg, p, t, rows):
    """Never carry an unverified header over a page, blank or change in width."""
    active = None
    for i, row in enumerate(rows, 1):
        out.counts["rows"] += 1
        out.counts["cells"] += len(row)
        if out.counts["rows"] > 12000 or out.counts["cells"] > 120000:
            raise ValueError("Grid bounds")
        labels = [_clean(c) for c in row]
        if not any(labels):
            active = None
            out.counts["blank"] += 1
            continue
        header = pdf.explicit_header(labels, cfg["population_scope"])
        if header:
            active = header
            out.counts["headers"] += 1
            continue
        if (not active or len(row) != active[0] or cells.columns(row)
                or pdf.explicit_header(labels, "applicant" if cfg["population_scope"] == "listed" else "listed")):
            active = None
            out.add((p, t, i), None, None, "layout")
            continue
        _, name, code, start, end = active
        primary = pdf._calendar(labels[start], cfg["authority_key"])
        expiry = pdf._calendar(labels[end], cfg["authority_key"]) if end is not None else None
        valid = primary and (end is None or expiry and expiry >= primary)
        out.add((p, t, i), row[name], row[code], None if valid else "calendar")


def _perugia_profile(raw):
    """The November applicant is a different version from the paired listed hold."""
    from white_list_archive.acquisition import late_november_pdf_preflight as prior
    _, sha, size = next(p for p in prior.PINS["perugia"] if p[0] == "applicant")
    if len(raw) != size or sha256(raw).hexdigest() != sha:
        raise ValueError("Different Perugia document")
    measured = prior.scan_pdf(raw, "perugia", "applicant")
    expected = dict(pages=187, population_header_clue_pages=187, tables=186, tableless_pages=1,
                    multiple_table_pages=0, physical_rows=1300, physical_cells=9100, header_shape_rows=1,
                    blank_rows=22, single_cell_rows=43, multicell_identifier_shape_rows=1064,
                    unresolved_multicell_rows=170)
    if (measured["physical_widths"] != {"7": 1300}
            or any(measured["counts"][key] != value for key, value in expected.items())):
        raise ValueError("Perugia physical profile changed")


def pdf_evidence(cfg, raw):
    import pdfplumber
    out = cells.Evidence()
    key = cfg["source_key"]
    if not raw.startswith(b"%PDF-") or len(raw) > 8_000_000:
        raise ValueError("Unreviewed PDF size")
    if key == "perugia-applicants":
        _perugia_profile(raw)
    with pdfplumber.open(BytesIO(raw)) as document:
        pages = len(document.pages)
        if not 0 < pages <= 400:
            raise ValueError("Unreviewed PDF length")
        out.counts.update(pages=pages, over_reader_bytes=int(len(raw) > pdf.MAX_BYTES),
                          over_reader_pages=int(pages > pdf.MAX_PAGES))
        for p, page in enumerate(document.pages, 1):
            try:
                if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
                    raise ValueError("Page geometry")
                out.counts["text_pages"] += bool(page.chars)
                out.counts["image_pages"] += bool(page.images)
                before = len(out.rows)
                if key == "viterbo-applicants":
                    _viterbo(out, page, p, pages)
                elif key in ("roma-applicants", "udine-listed"):
                    _positioned(out, key, page, p)
                elif key == "avellino-listed":
                    from white_list_archive.acquisition.avellino_livorno_grid_census import grid_page, positioned
                    geometry, _ = grid_page(page, positioned._LISTED)
                    out.counts.update(geometry)
                    _avellino(out, page, p)
                else:
                    tables = page.extract_tables()
                    out.counts["tableless_pages"] += not tables
                    for t, rows in enumerate(tables, 1):
                        if key == "perugia-applicants":
                            # This helper validates the first header, then requires seven
                            # cells, a seat and a calendar anchor on the very same row.
                            cells.grid(out, key, p, rows, t)
                        else:
                            _table(out, cfg, p, t, rows)
                out.counts["pages_without_pairs"] += len(out.rows) == before
            finally:
                page.close()
    if key == "perugia-applicants":
        if (out.counts["headers"] != 1 or out.counts["blank"] != 22 or len(out.seen) != 1277
                or out.counts["tableless_pages"] != 1):
            raise ValueError("Incomplete applicant grid")
        out.counts.update(rows=1300, cells=9100)
    if key == "avellino-listed" and out.counts["legacy_anchors"] != len(out.seen):
        raise ValueError("Unreconciled anchor totals")
    return out


def assess(job, raw, stage):
    diagnosis = reproduce(job, raw, stage)
    cfg = job["config"]
    counts = dict(diagnosis=diagnosis, pairs=0)
    try:
        out = workbook(cfg["source_key"], raw) if queue._suffix(job["url"]) == ".xlsx" else pdf_evidence(cfg, raw)
    except (ValueError, RuntimeError):
        counts["inspection"] = "unconfirmed_layout"
        return counts
    if len(out.seen) != len(out.rows) + len(out.held):
        raise ValueError("Unbalanced evidence")
    counts.update(inspection="measured", pairs=len(out.rows), held=len(out.held),
                  reasons=dict(Counter(reason for _, reason in out.held)), profile=dict(out.counts))
    return counts


def audit(store, cases):
    outcomes = []
    verified = reproduced = measured = 0
    for case in cases:
        shard, index, job, _, stage = case
        record = dict(job=WINDOWS[shard][0], lookup=index, stage=stage)
        try:
            raw = verified_bytes(store, *case)
            verified += 1
            record.update(hypothesis=HOLDS[shard][index][0], queue=job["queue"])
            result = assess(job, raw, stage)
            reproduced += 1
            measured += result["inspection"] == "measured"
            record.update(result)
        except Exception:
            record["hold"] = "reader" if "hypothesis" in record else "receipt_or_original"
        outcomes.append(record)
    return dict(run=52421045221, attempt=1, verified=verified, reproduced=reproduced, measured=measured,
                outcomes=outcomes, promotions=0, writes=0)


def run(store):
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return audit(store, cohort())
    finally:
        logging.disable(previous)


def _trusted(marker):
    revision = os.getenv("GITHUB_SHA", "")
    if (os.getenv("GITHUB_REF") != "refs/heads/main" or os.getenv("GITHUB_JOB") != "review-914"
            or os.getenv("GITHUB_EVENT_NAME") != "push" or not re.fullmatch("[a-f0-9]{40}", revision)):
        return False
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    head = event["head_commit"]
    return head["id"] == revision and marker in head["message"]


def main(args):
    """Run each frozen inspection independently, including failure reporting."""
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    if args not in ([], ["--alignment"]):
        return 1
    align = bool(args)
    marker = "[compare-52418353699]" if align else "[review-52421045221]"
    label = "paired_edition_alignment" if align else "candidate_review_52421045221"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        if not _trusted(marker):
            return 1
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            cfg = StoreConfig.from_env()
            store = EvidenceStore(client_for(cfg), cfg)
            if align:
                import paired_edition_alignment as pairs
                result = pairs.run(store)
                complete = (result["scope"] == label and result["state_revision"] == pairs.STATE
                            and result["approvals"] == result["publications"] == 0
                            and result["completed_reads"] == 4 and result["results"].keys() == pairs.PINS.keys()
                            and all("comparison" in row for row in result["results"].values()))
            else:
                result = run(store)
                complete = (result["run"] == 52421045221 and result["attempt"] == 1
                            and result["verified"] == result["reproduced"] == result["measured"] == 13
                            and result["promotions"] == result["writes"] == 0
                            and len(result["outcomes"]) == 13
                            and all(r.get("inspection") == "measured" for r in result["outcomes"]))
            message = json.dumps(result, sort_keys=True)
            if len(message) > 16000:
                raise ValueError("Aggregate limit")
    except Exception:
        print(label, "unavailable")
        return 1
    finally:
        logging.disable(previous)
    print(label, message)
    return int(not complete)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
