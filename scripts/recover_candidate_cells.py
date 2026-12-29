"""Private field evidence only, from the frozen 52385071265-1 candidate cohort."""
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
from hashlib import sha256
import gzip
import io
import json
import logging
import os
import re
import traceback
from zipfile import ZipFile

import pdfplumber

import review_candidate_receipts as prior
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing.companies import valid_number
from white_list_archive.semantic.fiscal_audit import valid_cf
from white_list_archive.storage.private_observations import save_snapshot

# Exact PDF page/grid counts measured on the same bytes in job 162057742269.
GRIDS = {
    "ascoli-piceno-listed": (41, 1578, 3156),
    "gorizia-applicants": (2, 72, 478),
    "laquila-listed": (24, 420, 3360),
    "cremona-combined": (5, 190, 3230),
    "foggia-listed": (24, 486, 4374),
    "udine-listed": (2, 40, 237),
    "siracusa-listed": (91, 450, 3150),
}
IMAGE_REVIEW = {"pordenone-provincial-applicants", "parma-operational"}
# These require a separate bounded pass, never increase the live parser limit.
LONG = {"viterbo-listed", "roma-listed", "perugia-applicants"}

# Private snapshot digests from run 52411527115 / job 162124489362.
# A replay must read these immutable objects, never create new copies for them.
FIRST_REVISION = "39daee3ecd640c0b4fe31a53e10f4b855bac4a84"
RETAINED = {
    "viterbo-listed": ("a0306c1beb3f7f70f62c2fa46265b441075155999b6fcb1fc8cd9b42956f133f", 255, 2),
    "arezzo-applicants": ("ae37c0bb5dc9d620f80292d6b7c4133190f4cdc02ae85e7a6eef0c8ee199941b", 16, 5),
    "laquila-listed": ("a77e600a0fdf550347d7f17519332a86abee0b09aea11bdef988495348c8c864", 408, 11),
    "perugia-applicants": ("88b992ecf231a3678df7740f8c06c66cf9faf78c76b079e3fa0707de3cff6e31", 1035, 236),
    "roma-listed": ("a353114ae7d4884b0a9137b3c5ed77b5ab162a83ea9da3f7acfde2a95fc05d17", 1844, 363),
    "cremona-combined": ("d94b4d74277937a5e871ef94b4b0aa42ef95b465c9486e980aa4e0ec4179b2f7", 165, 23),
    "udine-listed": ("5cbcc71755065cdc1f2a711014ab2be9612ab1834af4dbcbf941559587dcb9ad", 17, 20),
    "siracusa-listed": ("995d0ec6b840421f4167b429f7a1fb5e309c4db556c71449cfad494384120e96", 356, 3),
}
RETRY = {"ascoli-piceno-listed", "gorizia-applicants", "sassari-combined", "foggia-listed"}


def retained(store, source, identity, receipt, job):
    digest, pairs, holds = RETAINED[source]
    response = store.client.get_object(
        Bucket=store.config.bucket, Key=f"history/v1/observations/{digest}.json.gz")
    with closing(response["Body"]) as stream:
        with gzip.GzipFile(fileobj=stream) as f:
            raw = f.read(10_000_001)
    if len(raw) > 10_000_000 or sha256(raw).hexdigest() != digest:
        raise ValueError("Invalid private object")
    obj = json.loads(raw)
    expected = dict(schema_version=1, method="physical_cell_review_52385071265_v1",
                    revision=FIRST_REVISION, prior_revision=prior.CODE, job=job,
                    hypothesis=source, refusal=receipt["payload_sha256"],
                    capture_manifest_sha256=receipt["capture_manifest_sha256"],
                    capture_id=receipt["capture_id"], document_sha256=identity["document_sha256"])
    if (any(obj[k] != v for k, v in expected.items())
            or any(obj[k] is not False for k in ("publication_approved", "edition_verified", "binding_approved"))
            or type(obj["cells"]) is not list or type(obj["held"]) is not list
            or len(obj["cells"]) != pairs or len(obj["held"]) != holds):
        raise ValueError("Different receipt or snapshot")
    return dict(hypothesis=source, retained_pairs=pairs, held_fields=holds, snapshot=digest, reused=True)


class Evidence:
    """One literal pair per physical anchor. No inference across rows or fields."""
    def __init__(self):
        self.seen = set()
        self.rows = []
        self.held = []
        self.counts = Counter()

    def add(self, loc, name, code, reason=None):
        if (len(self.seen) >= 12000 or not loc
                or any(type(n) is not int or n <= 0 for n in loc) or loc in self.seen):
            raise ValueError("Invalid physical position")
        self.seen.add(loc)
        if not reason:
            if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 500
                    or "@" in name or not any(c.isalpha() for c in name)
                    or _clean(name).casefold() in {"ragione sociale", "denominazione", "impresa"}):
                reason = "name"
            elif (not isinstance(code, str) or not code.isascii()
                  or not (valid_number(code.strip()) or valid_cf(code.strip().upper()))):
                reason = "fiscal"
        if reason:
            self.held.append((loc, reason))
        else:
            self.rows.append(dict(position=loc, name_cell=name, fiscal_cell=code))


def columns(row):
    """Two distinct explicit labels, even when the administrative dates are absent."""
    labels = [re.sub(r"[\s.’'/:_-]", "", _clean(cell).casefold()) for cell in row]
    names = [i for i, v in enumerate(labels) if v in
             {"ragionesociale", "denominazione", "denominazionesociale", "impresa", "ditta"}]
    fiscal = [i for i, v in enumerate(labels) if re.fullmatch(
        r"(?:codicefiscale|cf|partitaiva|piva)(?:(?:o|e|eo)?(?:codicefiscale|cf|partitaiva|piva))?", v)]
    if len(names) == len(fiscal) == 1 and names[0] != fiscal[0]:
        return len(row), names[0], fiscal[0]
    return None


def label(value):
    return re.sub(r"[\s.:/'’_\-]", "", _clean(value).casefold())


def vertical_labels(evidence, page, table_no, rows):
    """Two-column forms. Require labelled cells in one physically adjacent group."""
    if any(len(row) != 2 for row in rows):
        raise ValueError("Unexpected form")
    names = {"ragionesociale", "azienda", "denominazione", "denominazionesociale", "impresa"}
    fiscal = {"codicefiscale", "cf", "codicefiscalepartitaiva", "cfpiva"}
    roles = [label(row[0]) for row in rows]
    for row in rows:
        for value in row:
            key = label(value)
            if key.startswith(("ragionesociale", "azienda", "denominazione")):
                evidence.counts["name_prefix_cells"] += 1
            if key.startswith("codicefiscale"):
                evidence.counts["fiscal_prefix_cells"] += 1
    for i, role in enumerate(roles):
        if role in fiscal:
            evidence.counts["fiscal_labels"] += 1
        if role not in names:
            continue
        evidence.counts["name_labels"] += 1
        j = i + 1
        if j < len(rows) and roles[j] in {"sedelegale", "indirizzo"}:
            j += 1
        if j == len(rows) or roles[j] not in fiscal or (j+1 < len(rows) and roles[j+1] in fiscal):
            evidence.add((page, table_no, i+1, 2), None, None, "adjacent_labels")
        else:
            evidence.add((page, table_no, i+1, 2, j+1, 2), rows[i][1], rows[j][1])


def split_header(evidence, rows):
    """A two-row explicit header at the top only. Never guess column offsets."""
    for row in rows:
        if len(row) > 24:
            raise ValueError("Unexpected width")
        evidence.counts[f"width_{len(row)}"] += 1
        for index, value in enumerate(row, 1):
            token = label(value)
            if token in {"ragionesociale", "denominazione", "ditta", "impresa"}:
                evidence.counts[f"name_label_{index}"] += 1
            if token in {"codicefiscale", "cf", "codicefiscalepartitaiva", "cfpiva"}:
                evidence.counts[f"fiscal_label_{index}"] += 1
            if isinstance(value, str) and valid_number(value.strip()):
                evidence.counts[f"valid_number_{index}"] += 1
    limit = min(5, len(rows))
    for j in range(limit):
        if not any(_clean(c) for c in rows[j]):
            continue
        for height in (1, 2):
            block = rows[j:j+height]
            if len(block) != height or any(len(row) != len(block[0]) for row in block):
                continue
            joined = [" ".join(_clean(c) for c in col) for col in zip(*block, strict=True)]
            header = prior.pdf.explicit_header(joined, "applicant")
            if header:
                evidence.counts["headers"] += height
                evidence.counts["blank"] += j
                return j+height, header[:3]
        break
    return 0, None


def grid(evidence, key, page, table, table_no=1):
    """Check every header. Carry across pages only for the two pinned continuous tables."""
    active = None
    if key == "cremona-combined":
        if page == 1:
            if (len(table) < 2 or [_clean(c) for c in table[0][:7]] !=
                    ["N.", "Ragione Sociale", "Sede legale", "Codice Fiscale", "Data iscrizione", "", "N O T E"]
                    or [_clean(c) for c in table[1][:7]] != ["", "", "", "Partita IVA", "", "", ""]):
                raise ValueError("Cremona header")
            evidence.counts["headers"] += 2
        active = (17, 1, 3)
    elif key == "siracusa-listed":
        from white_list_archive.parsers.siracusa_tables import _validate_header
        _validate_header([_clean(c) for c in table[0]], population="listed")
        active = (7, 0, 3)
        evidence.counts["headers"] += 1
    elif key == "perugia-applicants" and page > 1 and evidence.counts["headers"] == 1:
        active = (7, 0, 3)
    elif key == "laquila-listed" and page > 1 and evidence.counts["headers"] == 1:
        active = (8, 0, 3)
    skip = 2 if key == "cremona-combined" and page == 1 else int(key == "siracusa-listed")
    if key == "ascoli-piceno-listed":
        vertical_labels(evidence, page, table_no, table)
        return
    if key == "gorizia-applicants":
        skip, active = split_header(evidence, table)
    foggia_header = False
    for number, row in enumerate(table[skip:], skip + 1):
        if not any(_clean(c) for c in row):
            evidence.counts["blank"] += 1
            continue
        header = columns(row)
        if key in {"laquila-listed", "foggia-listed"}:
            full = prior.pdf.explicit_header([_clean(c) for c in row], "listed")
            if full:
                header = full[:3]
            elif header:
                raise ValueError("Incomplete header")
        if header:
            if key == "perugia-applicants" and (page != 1 or number != 1 or header != (7, 0, 3)):
                raise ValueError("Perugia header")
            if key == "laquila-listed" and (page != 1 or number != 1 or header != (8, 0, 3)):
                raise ValueError("L'Aquila header")
            if key == "foggia-listed":
                if len(row) != 9 or foggia_header or getattr(evidence, "foggia_columns", full) != full:
                    raise ValueError("Foggia header")
                # No credit before an explicit complete header on this page.
                evidence.foggia_columns = full
                foggia_header = True
                evidence.counts["prefix_rows"] += number-1
            if key in {"cremona-combined", "siracusa-listed"}:
                raise ValueError("Additional header")
            active = header
            evidence.counts["headers"] += 1
            continue
        if key == "cremona-combined" and _clean(row[0]) != str(len(evidence.seen) + 1):
            raise ValueError("Cremona sequence")
        if not active or len(row) != active[0]:
            active = None
            evidence.add((page, table_no, number), None, None, "layout")
        else:
            # For continuous tables also require a populated seat and a
            # calendar anchor in the expected column. Never join fragments.
            if key in {"laquila-listed", "perugia-applicants"} and (
                    not _clean(row[1]) or not prior.pdf._calendar(_clean(row[5]), key.split("-")[0])):
                evidence.add((page, table_no, number), None, None, "anchor")
            else:
                evidence.add((page, table_no, number), row[active[1]], row[active[2]])


def text_page(evidence, key, page, p, pages):
    if key == "viterbo-listed":
        from white_list_archive.parsers import viterbo_pages as v
        text = page.extract_text(layout=True, x_tolerance=1, y_tolerance=2) or ""
        words = v._words(page)
        codes = re.findall(r"Codice\s+Fiscale(?:\s+o\s+P\.I:|/pIVA)\s+([A-Z0-9]+)\b", text, re.I)
        if text.count(f"Ditta/Società {p} di {pages}") != 1 or len(codes) != 1:
            evidence.add((p,), None, None, "labels")
            return
        start = v._unique(words, "RagioneSociale", p)
        end = v._unique(words, "Indirizzo", p)
        name = v._band(words, x_min=start["x1"] + 5, x_max=450,
                       y_min=start["top"] - 4, y_max=end["top"] - 5)
        evidence.add((p,), name, codes[0])
    elif key == "roma-listed":
        from white_list_archive.parsers import roma_positioned as r
        words = page.extract_words(x_tolerance=1, y_tolerance=2, keep_blank_chars=False, use_text_flow=False)
        starts, _ = r._row_starts(words, listed=True)
        for i, top in enumerate(starts):
            end = starts[i+1] - 3 if i+1 < len(starts) else 540
            name = r._text_in_band(words, 0, 168, top-3, end)
            code = r._text_in_band(words, 325, 426, top-3, end)
            office = r._text_in_band(words, 168, 264, top-3, end)
            dated = r._text_in_band(words, 426, 486, top-3, end)
            valid = office and code == r._aligned_identifier(words, top) and prior.pdf._calendar(dated, "roma")
            evidence.add((p, i+1), name, code, None if valid else "anchor")


def pdf_evidence(key, content, evidence):
    with pdfplumber.open(io.BytesIO(content)) as doc:
        pages = len(doc.pages)
        if key in LONG:
            if not 150 < pages <= 400:
                raise ValueError("Large PDF bounds")
        elif key not in GRIDS or pages != GRIDS[key][0]:
            raise ValueError("PDF bounds")
        evidence.counts["pages"] = pages
        for p, page in enumerate(doc.pages, 1):
            if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
                raise ValueError("Page bounds")
            if key in {"viterbo-listed", "roma-listed"}:
                text_page(evidence, key, page, p, pages)
            else:
                tables = page.extract_tables()
                if len(tables) != 1 and not (key in {"gorizia-applicants", "udine-listed", "ascoli-piceno-listed"} and 1 < len(tables) <= 32):
                    if key == "perugia-applicants" and not tables:
                        evidence.counts["tableless"] += 1
                    else:
                        raise ValueError("Table count")
                for table_no, table in enumerate(tables, 1):
                    evidence.counts["physical"] += len(table)
                    evidence.counts["cells"] += sum(map(len, table))
                    if evidence.counts["physical"] > 12000 or evidence.counts["cells"] > 120000:
                        raise ValueError("Grid bounds")
                    grid(evidence, key, p, table, table_no)
            page.close()
        if key == "foggia-listed" and evidence.counts["headers"] != pages:
            raise ValueError("Foggia header denominator")
        if key in GRIDS:
            if (pages, evidence.counts["physical"], evidence.counts["cells"]) != GRIDS[key]:
                raise ValueError("Frozen grid changed")


def bounded_sheet(sheet):
    """Ignore formatting-only extents, never populated cells outside the limits.

    OpenPyXL's bounded iter_rows by itself would silently clip actual cells.
    Read the physical row stream first, using the same read-only decoding.
    """
    from openpyxl.worksheet._reader import WorkSheetParser
    from white_list_archive.parsers import sassari_openxml as s
    previous = 0
    last = 0
    prefix = []
    with sheet._get_source() as stream:
        parser = WorkSheetParser(stream, sheet._shared_strings, data_only=False, epoch=sheet.parent.epoch)
        for i, row in parser.parse():
            if i <= previous:
                raise ValueError("Invalid row order")
            previous = i
            active = [c for c in row if c["value"] is not None]
            if not active:
                continue
            cols = [c["column"] for c in active]
            if (i > 12000 or min(cols) < 1 or max(cols) > 64 or cols != sorted(set(cols))
                    or any(c["row"] != i for c in active)):
                raise ValueError("Cell outside table bounds")
            last = i
            if i <= 25:
                values = [None] * 18
                for c in active:
                    if c["column"] <= 18 and c["data_type"] == "s":
                        values[c["column"]-1] = c["value"]
                prefix.extend([()] * (i - 1 - len(prefix)))
                prefix.append(tuple(values))
    try:
        index, _ = s._find_header(prefix)
    except ValueError:
        return None
    return index+1, last


def workbook_cells(book, evidence):
    if not 1 <= len(book.worksheets) <= 10:
        raise ValueError("Workbook bounds")
    matches = []
    for number, sheet in enumerate(book.worksheets, 1):
        region = bounded_sheet(sheet)
        if region:
            matches.append((number, sheet, *region))
    if len(matches) != 1 or matches[0][1].sheet_state != "visible":
        raise ValueError("Missing or ambiguous visible sheet")
    number, sheet, header, last = matches[0]
    evidence.counts["sheets"] = len(book.worksheets)
    evidence.counts["headers"] = 1
    sheet.reset_dimensions()
    rows = sheet.iter_rows(min_row=header+1, max_row=last, max_col=18)
    for i, row in enumerate(rows, header+1):
        if not any(c.value is not None for c in row):
            continue
        if any(c.data_type != "s" for c in row[:3]) or not _clean(row[1].value):
            evidence.add((number, i), None, None, "nonliteral_or_missing")
        else:
            evidence.add((number, i), row[0].value, row[2].value)


def office_evidence(key, content, evidence):
    with ZipFile(io.BytesIO(content)) as book:
        if len(book.infolist()) > 500 or sum(x.file_size for x in book.infolist()) > 40_000_000:
            raise ValueError("Office bounds")
    if key == "arezzo-applicants":
        from white_list_archive.parsers import arezzo_openxml as a
        doc = a.Document(io.BytesIO(content))
        if len(doc.tables) != 1 or not 1 < len(doc.tables[0].rows) <= 12000:
            raise ValueError("DOCX table count")
        table = doc.tables[0]
        labels = [_clean(c.text).casefold() for c in table.rows[0].cells]
        if len(labels) != 6 or not all(token in labels[i] for i, token in (
                (0, "ragione sociale"), (1, "sede legale"), (3, "codice fiscale"),
                (4, "attività"), (5, "data di presentazione"))):
            raise ValueError("DOCX columns")
        for i, row in enumerate(table.rows[1:], 2):
            cells = row.cells
            if (len(cells) != 6 or len({c._tc for c in cells}) != 6
                    or not _clean(cells[1].text) or not a._source_date(cells[5].text)):
                evidence.add((1, i), None, None, "structure")
                continue
            try:
                a._applicant_activities(cells[4].text)
            except ValueError:
                evidence.counts["unclassified_activities"] += 1
            evidence.add((1, i), cells[0].text, cells[3].text)
    elif key == "sassari-combined":
        from white_list_archive.parsers import sassari_openxml as s
        book = s.openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=False, keep_links=False)
        try:
            workbook_cells(book, evidence)
        finally:
            book.close()
    else:
        raise ValueError("Unexpected Office input")


def extract(key, content):
    evidence = Evidence()
    if key in IMAGE_REVIEW:
        evidence.counts["image_review_required"] = 1
    elif key in GRIDS or key in LONG:
        if not content.startswith(b"%PDF-"):
            raise ValueError("Not a PDF")
        pdf_evidence(key, content, evidence)
    else:
        office_evidence(key, content, evidence)
    return evidence


def recover(store, case, revision):
    shard, job, identity, stage, error = case
    source = identity["source_series_hypothesis"]
    content, receipt = prior.verified_input(store, *case)
    if (len(content) != identity["document_bytes"]
            or sha256(content).hexdigest() != identity["document_sha256"]):
        raise ValueError("Different capture")
    if source in RETAINED:
        return retained(store, source, identity, receipt, prior.WINDOWS[shard][0])
    if source not in RETRY | IMAGE_REVIEW:
        raise ValueError("Unrecognised document")
    evidence = extract(source, content)
    result = dict(hypothesis=source, counts=dict(evidence.counts),
                  held_fields=len(evidence.held), retained_pairs=0)
    if evidence.rows:
        snapshot = dict(schema_version=1, method="physical_cell_review_52385071265_v2",
                        revision=revision, prior_revision=prior.CODE, job=prior.WINDOWS[shard][0],
                        hypothesis=source, refusal=receipt["payload_sha256"],
                        capture_manifest_sha256=receipt["capture_manifest_sha256"],
                        capture_id=receipt["capture_id"], document_sha256=identity["document_sha256"],
                        counts=dict(evidence.counts), cells=evidence.rows, held=evidence.held,
                        publication_approved=False, edition_verified=False, binding_approved=False)
        if len(json.dumps(snapshot, ensure_ascii=False).encode()) > 10_000_000:
            raise ValueError("Evidence bound")
        result["snapshot"] = save_snapshot(store, snapshot)
        result["retained_pairs"] = len(evidence.rows)
    return result


def main():
    logging.disable(logging.CRITICAL)
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            revision = os.environ["GITHUB_SHA"]
            if not re.fullmatch("[a-f0-9]{40}", revision):
                raise ValueError("Missing revision")
            cfg = prior.StoreConfig.from_env()
            store = prior.EvidenceStore(prior.client_for(cfg), cfg)
            cases = prior.cohort()
            if (len(cases) != 14 or {c[2]["source_series_hypothesis"] for c in cases}
                    != RETAINED.keys() | RETRY | IMAGE_REVIEW):
                raise ValueError("Unexpected cohort")
    except Exception:
        print("candidate_cells unavailable")
        return 1
    failures = reused = added = 0
    for case in cases:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                result = recover(store, case, revision)
                if result.get("reused"):
                    reused += result["retained_pairs"]
                else:
                    added += result["retained_pairs"]
        except Exception as exc:
            failures += 1
            frames = traceback.extract_tb(exc.__traceback__)
            result = dict(job=prior.WINDOWS[case[0]][0], blocked=True,
                          hypothesis=case[2]["source_series_hypothesis"],
                          local_lines=[f.lineno for f in frames if f.filename == __file__],
                          location=prior.refusal(exc)["at"])
        print("candidate_cells", json.dumps(result, sort_keys=True), flush=True)
    print("candidate_cells_summary", json.dumps(dict(attempted=len(cases), failures=failures, promotions=0,
                                                     reused_pairs=reused, new_pairs=added)))
    return int(bool(failures) or reused != 4096)


if __name__ == "__main__":
    raise SystemExit(main())
