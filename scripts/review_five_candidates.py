"""Read-only evidence for the five non-Word refusals in 52393971951-1."""
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import date, datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import traceback
from zipfile import ZipFile

import pdfplumber
import pypdfium2

import recover_candidate_cells as cells
from review_quarantines_914 import diagnose, read
from white_list_archive.acquisition import candidate_extract as queue
from white_list_archive.acquisition.first_edition import _PDFIUM
from white_list_archive.parsers import ancona_combined, candidate_pdf_tables as pdf
from white_list_archive.parsers import catania_candidate, viterbo_pages
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing import companies, source_positions

CODE = "493953deba81b05bedb43168b60266f1772e3974"
STATE = "2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a"
DAY = date(2026, 12, 28)
# Inclusive UTC seconds of the unbound extraction step.
WINDOWS = ((162065824907, "22:07:08", "22:07:29"), (162065825929, "21:58:23", "21:59:00"))
# Shard and zero-based lookup, not the ordinal among new attempts.
TARGETS = {
    (0, 12): ("bergamo-listed", "header_pdf", "candidate_pdf_tables"),
    (0, 14): ("sassari-combined", "registered_reader", "sassari_openxml"),
    (0, 15): ("catania-listed", "catania_sheet", "catania_candidate"),
    (0, 17): ("viterbo-listed", "header_pdf", "candidate_pdf_tables"),
    (1, 13): ("ancona-combined", "registered_reader", "ancona_combined"),
}
REUSES = "c98b60969b7ef0f3425e0523637884f2e7bc23c0840ca83e126579e914ffb517"
LOOKUPS = "fa1a084e520bf352ae3132253aca7f4257d55ee948575528928660f5c6c9db4a"
FIVE = "b8a8971e66d89bf8cc6b10ff5dad48f2b58be55295c38e6efc9c52a70785071d"
BERGAMO = "7e62637e02e33d30ebffb029d13a495dc8ab56161a636d6018a420548eef8eea"


def error_type(stage):
    return "RuntimeError" if stage == "registered_reader" else "ValueError"


def cohort():
    """Frozen targets only. These hashes do not prove the archive receipts."""
    state = read(STATE, "state.json")
    config = read(CODE, "data/publication/multi_prefecture_pilot.json")
    robots = read(CODE, "data/source_registry/prefecture_robots.json")
    keys, reused, cases, trace = [], [], [], []
    for shard, expected in enumerate((646, 216, 359, 213)):
        jobs, _ = queue.select_candidate_jobs(state, config, robots, shard=shard, shards=4)
        if len(jobs) != expected:
            raise ValueError("Frozen population")
        attempts = Counter()
        sequence = queue._scheduled_jobs(jobs, DAY.toordinal(), attempts)
        for index in range(18):
            job = next(sequence)
            identity = queue._identity(job, CODE)
            key = queue._key(identity)
            keys.append(key)
            if index < 12:
                reused.append(key)
                continue
            attempts[job["queue"]] += 1
            if (shard, index) not in TARGETS:
                continue
            source, stage, _ = TARGETS[shard, index]
            parser = "catania_candidate_listed" if stage == "catania_sheet" else job["config"]["parser"]
            if (identity["source_series_hypothesis"] != source or identity["parser_hypothesis"] != parser
                    or job["capture"]["http_status"] != 200 or identity["publication_approved"] is not False):
                raise ValueError("Unexpected route")
            trace.append([shard, index, key, job["capture"]["capture_id"], job["queue"],
                          source, stage, error_type(stage)])
            cases.append((shard, index, job, identity))
        if attempts != Counter(current_check=4, historical=2):
            raise ValueError("Unexpected allocation")
    if (len(set(keys)) != 72 or queue._digest(reused) != REUSES or queue._digest(keys) != LOOKUPS
            or len(cases) != 5 or queue._digest(trace) != FIVE):
        raise ValueError("Unexpected cohort")
    return cases


def verified_bytes(store, shard, index, job, identity):
    source, stage, _ = TARGETS[shard, index]
    if identity != queue._identity(job, CODE) or identity["source_series_hypothesis"] != source:
        raise ValueError("Different identity")
    key = queue._key(identity)
    modified = store.client.head_object(Bucket=store.config.bucket, Key=key)["LastModified"]
    if not isinstance(modified, datetime) or modified.utcoffset() is None:
        raise ValueError("Unknown receipt time")
    stamp = modified.astimezone(timezone.utc)
    _, start, end = WINDOWS[shard]
    if stamp.date() != DAY or not start <= stamp.strftime("%H:%M:%S") <= end:
        raise ValueError("Receipt window")
    proof = queue._read_existing(store, key, identity)
    if (not proof or proof["code_revision"] != CODE or proof["records"] or proof["qa_flags"]
            or proof["review_status"] != "quarantined_candidate_extraction"
            or proof["error_type"] != error_type(stage) or proof["diagnostics"] != {"stage": stage}
            or proof["publication_approved"] is not False):
        raise ValueError("Different refusal")
    capture = job["capture"]
    manifest, _, raw = queue._verified_capture(store, dict(url=job["url"], state=capture))
    captured = queue._capture_timestamp_utc(capture["captured_at"])
    if (not captured or captured > stamp or captured != queue._capture_timestamp_utc(manifest["captured_at"])
            or proof["capture_manifest_sha256"] != queue._digest(manifest)
            or proof["capture_id"] != manifest["capture_id"]
            or manifest["source_key"] != identity["capture_source_key"]
            or any(manifest[k] != capture[k] for k in ("capture_id", "content_type", "reference_date"))
            or len(raw) != identity["document_bytes"] or sha256(raw).hexdigest() != identity["document_sha256"]):
        raise ValueError("Different original")
    return raw


def reproduce(job, raw, target):
    """Emit only matching code locations, never an exception or parser payload."""
    source, stage, module = target
    suffix = queue._suffix(job["url"])
    if not 0 < len(raw) <= pdf.MAX_BYTES:
        raise ValueError("Size limit")
    if suffix == ".xlsx":
        with ZipFile(BytesIO(raw)) as archive:
            members = archive.infolist()
            if (len(members) > 500 or len(set(archive.namelist())) != len(members)
                    or sum(m.file_size for m in members) > 40_000_000):
                raise ValueError("Workbook bound")
    elif suffix != ".pdf" or not raw.startswith(b"%PDF-"):
        raise ValueError("Unexpected format")
    with TemporaryDirectory() as root:
        path = Path(root) / ("candidate" + suffix)
        path.write_bytes(raw)
        result = diagnose(job, path)
    lines = [int(loc.split("@")[1]) for loc in result.get("at", ())
             if re.fullmatch(module + r"@[0-9]{1,6}", loc)]
    if not lines or result.get("error") != error_type(stage):
        raise ValueError("Different refusal path")
    report = dict(reader=module, line=lines[-1], error=error_type(stage))
    if stage == "header_pdf":
        previous = "bergamo_positioned" if source == "bergamo-listed" else "viterbo_pages"
        prior = [int(loc.split("@")[1]) for loc in result.get("prior", {}).get("at", ())
                 if re.fullmatch(previous + r"@[0-9]{1,6}", loc)]
        if prior:
            report.update(first_reader=previous, first_line=prior[-1])
    return report


def literal_name(value):
    name = _clean(value)
    folded = companies._fold(name)
    return (source_positions.literal(name, companies) is not None
            and not source_positions.MIXED.search(folded) and not source_positions.OUTCOME.fullmatch(name)
            and not re.search(r"\b(?:IN *CORSO|ISCRIZIONE|RINNOVO|AGGIORNAMENTO|DOMANDA|ISTANZA)\b", folded))


def _hold_layout(out, parser, columns):
    """A read-only worksheet exposes the value at a merge origin as an ordinary cell."""
    hidden = {"1", "true", "on"}
    if any(v.get("hidden") in hidden and any(int(v["min"]) <= i <= int(v["max"]) for i in columns)
           for v in parser.column_dimensions.values()):
        raise ValueError("Hidden key column")
    changes = Counter()
    if parser.merged_cells:
        for area in parser.merged_cells.mergeCell:
            if any(area.min_col <= i <= area.max_col for i in columns):
                changes[area.min_row] += 1
                changes[area.max_row+1] -= 1
    active = 0
    holds = set()
    for i in range(1, max((pos[1] for pos in out.seen), default=0)+1):
        active += changes[i]
        if active or parser.row_dimensions.get(str(i), {}).get("hidden") in hidden:
            holds.add(i)
    out.held.extend((r["position"], "hidden_or_merged") for r in out.rows if r["position"][1] in holds)
    out.rows = [r for r in out.rows if r["position"][1] not in holds]


def sassari(raw):
    from openpyxl import load_workbook
    from openpyxl.worksheet._reader import WorkSheetParser
    out = cells.Evidence()
    book = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        cells.workbook_cells(book, out)
        if out.rows:
            sheet = book.worksheets[out.rows[0]["position"][0]-1]
            with sheet._get_source() as stream:
                parser = WorkSheetParser(stream, sheet._shared_strings, data_only=False, epoch=book.epoch)
                for _ in parser.parse():
                    pass  # Merge ranges follow physical rows.
            _hold_layout(out, parser, (1, 2, 3))
    finally:
        book.close()
    return out


def catania(raw):
    """Inspect actual cells even if the workbook advertises a different extent."""
    from openpyxl import load_workbook
    from openpyxl.worksheet._reader import WorkSheetParser
    out = cells.Evidence()
    book = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        if len(book.worksheets) != 1 or book.worksheets[0].sheet_state != "visible":
            raise ValueError("Worksheet identity")
        sheet = book.worksheets[0]
        out.counts.update(title_matches=int(sheet.title == "Foglio1"),
                          oversized_extent=int((sheet.max_row or 0) > catania_candidate.MAX_ROWS
                                               or (sheet.max_column or 0) > catania_candidate.MAX_COLS))
        header = previous = 0
        with sheet._get_source() as stream:
            parser = WorkSheetParser(stream, sheet._shared_strings, data_only=False, epoch=sheet.parent.epoch)
            for i, row in parser.parse():
                if i <= previous:
                    raise ValueError("Row order")
                previous = i
                used = [c for c in row if c["value"] is not None]
                if not used:
                    continue
                cols = [c["column"] for c in used]
                if (i > catania_candidate.MAX_ROWS or min(cols) < 1 or max(cols) > catania_candidate.MAX_COLS
                        or cols != sorted(set(cols)) or any(c["row"] != i for c in used)):
                    raise ValueError("Cell outside bounds")
                by_col = {c["column"]: c for c in used}
                out.counts["nonempty"] += 1
                out.counts["formula_cells"] += sum(c["data_type"] == "f" for c in used)
                if _clean(by_col.get(1, {}).get("value")).upper() == "RAGIONE SOCIALE":
                    if (header or i > 10 or any(_clean(by_col.get(j+1, {}).get("value")).upper() != label
                                              for j, label in catania_candidate.HEADERS["listed"].items())):
                        raise ValueError("Missing or repeated heading")
                    header = i
                    out.counts["headers"] += 1
                elif not header:
                    out.counts["prefix"] += 1
                elif 5 not in by_col:
                    out.add((1, i), None, None, "missing_identifier")
                elif 4 not in by_col:
                    out.add((1, i), None, None, "missing_sector")
                elif any(by_col.get(j, {}).get("data_type") != "s" for j in (1, 2, 5)):
                    out.add((1, i), None, None, "missing_or_nonliteral")
                elif (not _clean(by_col[2]["value"]) or max(cols) > 8
                      or by_col[4]["data_type"] not in ("s", "n")
                      or catania_candidate._sectors(by_col[4]["value"])[1]):
                    out.add((1, i), None, None, "outside_contract")
                else:
                    out.add((1, i), by_col[1]["value"], by_col[5]["value"])
        if not header or out.counts["nonempty"] != out.counts["prefix"] + 1 + len(out.seen):
            raise ValueError("Workbook balance")
        _hold_layout(out, parser, (1, 2, 4, 5))
    finally:
        book.close()
    return out


def _bounded(text, box, page):
    x, top, right, bottom = box
    if not (0 <= x < right <= page.width and 0 <= top < bottom <= page.height):
        raise ValueError("Rectangle bounds")
    value = text.get_text_bounded(x, page.height-bottom, right, page.height-top, errors="strict")
    if len(value) > 10000:
        raise ValueError("Cell limit")
    return _clean(value)


def _listed_markers(value, p, pages):
    value = _clean(value)
    if (value.count("Ditta/Società") != 1
            or re.findall(r"Ditta/Società (\d+) di (\d+)\b", value) != [(str(p), str(pages))]):
        return "page_marker"
    if re.search("Data Richiesta Iscrizione", value, re.I):
        return "request_marker"
    codes = re.findall(r"Codice Fiscale(?: o P\.I:|/pIVA) ([A-Z0-9]+)\b", value, re.I)
    if len(codes) != 1 or len(re.findall(r"Codice Fiscale", value, re.I)) != 1:
        return "fiscal_label"
    tokens = re.findall(r"[0-9]{11}|" + source_positions.PERSONAL.pattern, value, re.I)
    if tokens != codes:
        return "multiple_identifiers" if len(tokens) > 1 else "identifier_shape"
    starts = re.findall(r"Data Prima Iscrizione (\d{2}/\d{2}/\d{4})\b", value, re.I)
    ends = re.findall(r"Scadenza (\d{2}/\d{2}/\d{4})\b", value, re.I)
    if not len(starts) == len(ends) == 1:
        return "date_labels"
    begin, end = [pdf._calendar(v, "viterbo") for v in (starts[0], ends[0])]
    if not begin or not end or end < begin:
        return "invalid_dates"
    return codes[0], starts[0], ends[0]


def viterbo(out, page, text, p, pages):
    evidence = _listed_markers(page.extract_text(layout=True, x_tolerance=1, y_tolerance=2), p, pages)
    if evidence != _listed_markers(text.get_text_bounded(errors="strict"), p, pages):
        out.add((p,), None, None, "marker_disagreement")
        return
    if isinstance(evidence, str):
        out.add((p,), None, None, evidence)
        return
    words = viterbo_pages._words(page)
    try:
        start, end = [viterbo_pages._unique(words, key, p) for key in ("RagioneSociale", "Indirizzo")]
    except RuntimeError:
        out.add((p,), None, None, "name_boundary")
        return
    left, top, right, bottom = start["x1"]+5, start["top"]-4, 450, end["top"]-5
    if not (0 <= left < right <= page.width and 0 <= top < bottom <= page.height):
        out.add((p,), None, None, "name_boundary")
        return
    name = viterbo_pages._band(words, x_min=left, x_max=right, y_min=top, y_max=bottom)
    if name != _bounded(text, (left, top, right, bottom), page):
        out.add((p,), None, None, "reader_conflict")
    else:
        out.add((p,), name, evidence[0])


def ancona(out, page, text, p):
    matches = []
    for table in page.find_tables():
        rows = table.extract()
        out.counts["physical_rows"] += len(rows)
        out.counts["physical_cells"] += sum(map(len, rows))
        if out.counts["physical_rows"] > 12000 or out.counts["physical_cells"] > 120000:
            raise ValueError("Grid limits")
        if rows and tuple(_clean(c).casefold() for c in rows[0]) == ancona_combined._HEADER:
            matches.append((rows, [r.cells for r in table.rows]))
    if len(matches) != 1:
        raise ValueError("Ambiguous table")
    (rows, boxes), = matches
    header = boxes[0]
    if (len(boxes) != len(rows) or len(header) != 9 or not all(header)
            or tuple(_bounded(text, b, page).casefold() for b in header) != ancona_combined._HEADER):
        raise ValueError("Header disagreement")
    out.counts["headers"] += 1
    out.counts["table_rows"] += len(rows)
    for i, row in enumerate(rows[1:], 1):
        loc = p, i+1
        if tuple(_clean(c).casefold() for c in row) == ancona_combined._HEADER:
            raise ValueError("Repeated header")
        if not any(map(_clean, row)):
            out.counts["blank"] += 1
            continue
        if len(row) != 9 or len(boxes[i]) != 9 or any(not b for b in boxes[i]):
            out.add(loc, None, None, "layout")
            continue
        if (any(b[::2] != h[::2] or b[1::2] != boxes[i][0][1::2] for h, b in zip(header, boxes[i], strict=True))
                or any(_bounded(text, boxes[i][j], page) != _clean(row[j]) for j in (0, 3))):
            out.add(loc, None, None, "reader_or_grid")
            continue
        if not _clean(row[1]) or _clean(row[0]).casefold() == ancona_combined._HEADER[0]:
            out.add(loc, None, None, "unconfirmed_row")
            continue
        # Count the physical context without assigning an administrative status.
        listing = bool(_clean(row[4]) or _clean(row[5]) or _clean(row[7]))
        request = bool(_clean(row[8]))
        out.counts["both_fields" if listing and request else
                   "listing_fields" if listing else "request_field" if request else "neither_field"] += 1
        out.add(loc, row[0], row[3])


def inspect_pdf(source, raw):
    if source == "bergamo-listed" and sha256(raw).hexdigest() != BERGAMO:
        raise ValueError("Different Bergamo pin")
    out = cells.Evidence()
    with _PDFIUM, pdfplumber.open(BytesIO(raw)) as doc, closing(pypdfium2.PdfDocument(raw)) as other:
        pages = len(doc.pages)
        if not 0 < pages == len(other) <= 400:
            raise ValueError("Page limit")
        out.counts["pages"] = pages
        out.counts["over_table_limit"] = int(pages > pdf.MAX_PAGES)
        for p, page in enumerate(doc.pages, 1):
            try:
                if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
                    raise ValueError("Page bounds")
                if source == "bergamo-listed":
                    if pages != 139 or page.find_tables():
                        raise ValueError("Unexpected Bergamo layout")
                    out.counts["tableless_pages"] += 1
                    continue
                with closing(other[p-1]) as rendered, closing(rendered.get_textpage()) as text:
                    width, height = rendered.get_size()
                    if (page.rotation or rendered.get_rotation() or tuple(page.bbox) != (0, 0, page.width, page.height)
                            or abs(width-page.width) > .25 or abs(height-page.height) > .25
                            or not 0 <= text.count_chars() <= 250_000):
                        raise ValueError("Coordinate mismatch")
                    if source == "viterbo-listed":
                        viterbo(out, page, text, p, pages)
                    elif source == "ancona-combined":
                        ancona(out, page, text, p)
                    else:
                        raise ValueError("Unknown PDF")
            finally:
                page.close()
    c = out.counts
    if ((source == "ancona-combined" and (c["headers"] != pages or
            c["table_rows"] != len(out.seen) + c["headers"] + c["blank"]))
            or (source == "viterbo-listed" and len(out.seen) != pages)):
        raise ValueError("Physical balance")
    return out


def measure(source, raw):
    if source == "sassari-combined":
        out = sassari(raw)
    elif source == "catania-listed":
        out = catania(raw)
    else:
        out = inspect_pdf(source, raw)
    if source == "bergamo-listed":
        return dict(profile=dict(out.counts), pairs=None, held=None, reader_review=990)
    positions = [r["position"] for r in out.rows] + [loc for loc, _ in out.held]
    if not out.seen or len(out.seen) != len(positions) or out.seen != set(positions):
        raise ValueError("Unbalanced candidate pairs")
    reasons = Counter(reason for _, reason in out.held)
    reasons["mixed_name"] += sum(not literal_name(r["name_cell"]) for r in out.rows)
    return dict(profile=dict(out.counts), pairs=len(out.rows)-reasons["mixed_name"],
                held=reasons.total(), examined=len(out.seen), reasons=dict(+reasons))


def audit(store, cases):
    if [(s, i) for s, i, _, _ in cases] != list(TARGETS):
        raise ValueError("Missing or repeated targets")
    result = dict(run=52393971951, attempt=1, verified=0, reproduced=0, measured=0,
                  promotions=0, writes=0, outcomes=[])
    for case in cases:
        shard, index, job, _ = case
        target = TARGETS[shard, index]
        row = dict(job=WINDOWS[shard][0], lookup=index, stage=target[1], hypothesis=target[0])
        step = "receipt_or_original"
        try:
            raw = verified_bytes(store, *case)
            result["verified"] += 1
            step = "reproduction"
            row["diagnosis"] = reproduce(job, raw, target)
            result["reproduced"] += 1
            step = "physical_review"
            row.update(measure(target[0], raw))
            result["measured"] += 1
        except Exception as exc:
            row["hold"] = step
            row["local_lines"] = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                                  if f.filename == __file__][-3:]
        result["outcomes"].append(row)
    return result


def main():
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        if (os.getenv("GITHUB_REF") != "refs/heads/main" or os.getenv("GITHUB_JOB") != "review-914"
                or os.getenv("GITHUB_EVENT_NAME") != "push"):
            return 1
        head = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())["head_commit"]
        if (head["id"] != os.environ["GITHUB_SHA"] or not re.fullmatch("[a-f0-9]{40}", head["id"])
                or "[five-52393971951]" not in head["message"]):
            return 1
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
            check_readers()
            cases = cohort()
            cfg = StoreConfig.from_env()
            result = audit(EvidenceStore(client_for(cfg), cfg), cases)
            message = json.dumps(result, sort_keys=True)
            if len(message) > 6000:
                raise ValueError("Aggregate limit")
    except Exception:
        print("candidate_five_review unavailable")
        return 1
    finally:
        logging.disable(previous)
    print("candidate_five_review", message)
    return int(result["verified"] != 5 or result["reproduced"] != 5 or result["measured"] != 5
               or result["promotions"] or result["writes"])


def check_readers():
    """Compare Git objects only. Never run old code or require the unrelated #990 reader."""
    names = ("ancona_combined", "bergamo_positioned", "candidate_pdf_tables", "catania_candidate", "catania_openxml",
             "multi_prefecture_tables", "sassari_openxml", "viterbo_pages")
    subprocess.run(["git", "diff", "--quiet", CODE, "--", "scripts/review_quarantines_914.py",
                    "src/white_list_archive/acquisition/candidate_extract.py",
                    "src/white_list_archive/publishing/public_national_registry.py",
                    *(f"src/white_list_archive/parsers/{n}.py" for n in names)], check=True, timeout=30)


if __name__ == "__main__":
    raise SystemExit(main())
