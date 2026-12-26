"""Private, read-only XLSX label census. No population, status or date is assigned."""
from collections import Counter
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO
import re
from zipfile import ZipFile

from . import rotating_coverage as rotation
from . import worksheet_titles

_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_TERNI = "968ea88fe9c5f0e0d011fdb14982d703be2f2075ce21bda1162b33b72f58f494"
# The N:R layout was independently checked on these two WL MN originals.
_MANTOVA = {
    "07b9e35d02ca64910d37105edfc2ea2a400cdd694eaad2257f82243a96025a79": 106250,
    "a4ec20ad71160805c705adaa8d7eeee849d90df83c58cc37cb365f7a7c555826": 107129,
}
_HOST = "https://prefettura.interno.gov.it"
_FILES = _HOST + "/sites/default/files/"
_PATH = {
    "mantova": r"53/20[0-9]{2}-(?:0[1-9]|1[0-2])/wl[-_]mn[-_]agg[-_.a-z0-9]+\.xlsx",
    "terni": r"(?:0|88)/20[0-9]{2}-(?:0[1-9]|1[0-2])/white-list-iscritti(?:_[0-9]+)?\.xlsx",
}

# Whole labels only. Generic requests and dates are not initial application evidence.
_PREFIX = r"(?:(?:elenco|lista) (?:delle |degli |dei )?)?(?:(?:ditte|imprese|societa|fornitori) )?"
_LABELS = {
    "initial_application": re.compile(_PREFIX + (
        r"(?:(?:domand[ae]|istanz[ae]|richiest[ae]|richiedent[ei]) (?:di |per |l )?(?:prima )?iscrizion[ei]"
        r"|in (?:attesa di iscrizione|istruttoria per (?:prima )?iscrizione)"
        r"|in corso (?:di )?istruttoria per iscrizione"
        r"|che hanno (?:richiesto l|presentato domanda di) iscrizione)")),
    "applicant": re.compile(_PREFIX + r"richiedent[ei]"),
    "in_review": re.compile(_PREFIX + r"in istruttoria"),
    "new_registration_note": re.compile(r"nuova iscrizione"),
    "review_field": re.compile(r"istruttoria in corso"),
    "listing_date_field": re.compile(r"data di iscrizione"),
    "expiry_date_field": re.compile(r"data di scadenza"),
    "listed": re.compile(_PREFIX + r"iscritt[aeio]"),
    "renewal": re.compile(_PREFIX + (
        r"(?:(?:domand[ae]|istanz[ae]|richiest[ae]|richiedent[ei]) (?:di )?rinnovo"
        r"|(?:in (?:fase di |attesa di )?)?rinnov[oi](?: richiest[oi]| in corso)?)")),
    "update": re.compile(r"(?:in (?:fase di )?)?aggiornamento(?: in corso)?"),
    "application_date_field": re.compile(
        r"data (?:di )?(?:presentazione )?(?:della |dell )?(?:domanda|istanza|richiesta)(?: di iscrizione)?"),
}


def _label(value):
    if not isinstance(value, str) or len(value) > 160 or value.lstrip().startswith("="):
        return None
    normal = " ".join(re.sub(r"[-_'’.,:]+", " ", value.casefold().replace("à", "a")).split())
    return next((name for name, pattern in _LABELS.items() if pattern.fullmatch(normal)), None)


def _mantova_counts(ws, height):
    """Compare fields on one physical row. Never emit cell values or infer dates."""
    from .new_authority_archive_probe import cached_shape, header_clues
    rows = ws.iter_rows(min_row=16, max_row=height, min_col=14, max_col=18, values_only=True)
    header = next(rows, ())
    if len(header) != 5 or not all(isinstance(v, str) for v in header):
        return {}
    note, identifier, listed, expiry, review = (" ".join(v.casefold().split()) for v in header)
    if (note not in {"n o t e", "note"}
            or "identifier" not in header_clues((re.sub(r"\s*[/–-]\s*", " / ", identifier),))
            or (listed, expiry, review) != ("data di iscrizione", "data di scadenza", "istruttoria in corso")):
        return {}

    counts = Counter(mantova_header_matches=1, mantova_date_pair_rows=0,
                     mantova_date_pair_with_review_rows=0, mantova_review_only_rows=0,
                     mantova_new_review_only_rows=0, mantova_new_review_typed_rows=0,
                     mantova_new_review_unique_id_rows=0, mantova_formula_rows=0)
    identifiers = Counter()
    candidates = set()
    for note, identifier, listed, expiry, review in rows:
        fields = (note, identifier, listed, expiry, review)
        if any(isinstance(v, str) and v.startswith("=") for v in fields):
            counts["mantova_formula_rows"] += 1
        # Multiplicity is across the entire table, including non-candidate rows.
        shape = cached_shape(identifier)
        key = None
        if shape == "eleven_digit_shape":
            key = identifier.strip()
        elif shape == "eleven_digit_numeric_shape":
            key = str(int(identifier))
        if key is not None:
            identifiers[key] += 1
        if isinstance(listed, date) and isinstance(expiry, date):
            if review is None:
                counts["mantova_date_pair_rows"] += 1
            elif isinstance(review, date):
                counts["mantova_date_pair_with_review_rows"] += 1
        if listed is not None or expiry is not None:
            continue
        # Keep calendar-valid literal dates distinct from native spreadsheet dates.
        typed = isinstance(review, date)
        if not typed:
            if not isinstance(review, str) or not re.fullmatch(r"[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}", review.strip()):
                continue
            try:
                datetime.strptime(review.strip(), "%d/%m/%Y")
            except ValueError:
                continue
        counts["mantova_review_only_rows"] += 1
        if _label(note) != "new_registration_note":
            continue
        counts["mantova_new_review_only_rows"] += 1
        if typed:
            counts["mantova_new_review_typed_rows"] += 1
            if key is not None:
                candidates.add(key)
    counts["mantova_new_review_unique_id_rows"] = sum(identifiers[k] == 1 for k in candidates)
    return counts


def _geometry(raw, key):
    from . import new_authority_archive_probe as probe
    # Retain exactly the existing Terni exception in worksheet_titles. Its
    # formatted tail at row 1048576 must never be expanded or accepted as a grid.
    if key == "terni" and sha256(raw).hexdigest() == _TERNI:
        part, = worksheet_titles.coordinate_counts(raw)
        if (part["greatest_payload_marker_row"] != 794 or part["greatest_payload_marker_column"] != 256
                or part["cell_row_coordinate_conflicts"] or part["cells_outside_row"]):
            raise ValueError("Unexpected Terni geometry")
        return {"xl/worksheets/sheet1.xml": (794, 256)}
    parts = probe._sparse_review_geometry(raw)
    if any(p["cell_row_coordinate_conflicts"] or p["cells_outside_row"] for p in parts.values()):
        raise ValueError("Inconsistent coordinates")
    return {path: (p["greatest_encoded_row"], p["greatest_encoded_column"]) for path, p in parts.items()}


def label_counts(raw, key):
    """Count complete literal labels on visible tabs and in separate visible-sheet cells."""
    from openpyxl import load_workbook
    if key not in _PATH or not isinstance(raw, bytes) or not 0 < len(raw) <= 2_500_000:
        raise ValueError("Unexpected workbook")
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        if (not 0 < len(members) <= 150 or len({m.filename for m in members}) != len(members)
                or sum(m.file_size for m in members) > 8_000_000
                or any(m.flag_bits & 1 or (m.filename.casefold().endswith(".bin")
                       and not worksheet_titles._settings(m)) for m in members)):
            raise ValueError("Unsupported workbook")
        # Match worksheet_titles: retain the original in evidence but never
        # pass even known print settings to the workbook reader.
        stream = BytesIO(raw)
        if any(worksheet_titles._settings(m) for m in members):
            stream = BytesIO()
            with ZipFile(stream, "w") as xml_parts:
                for m in members:
                    if not worksheet_titles._settings(m):
                        xml_parts.writestr(m.filename, archive.read(m))
            stream.seek(0)
    geometry = _geometry(raw, key)
    book = load_workbook(stream, read_only=True, keep_links=False, data_only=False)
    try:
        paths = [ws._worksheet_path for ws in book.worksheets]
        if (not 1 <= len(paths) <= 12 or len(set(paths)) != len(paths) or set(paths) != set(geometry)):
            raise ValueError("Unbound worksheet")
        counts = Counter({role + suffix: 0 for role in _LABELS for suffix in ("_tabs", "_cells")})
        counts.update(visible_sheets=0, hidden_sheets=0, formula_cells=0)
        if key == "mantova":
            counts["mantova_reviewed_original"] = int(_MANTOVA.get(sha256(raw).hexdigest()) == len(raw))
            counts["mantova_header_matches"] = 0
        text_size = 0
        for ws in book.worksheets:
            if ws.sheet_state != "visible":
                counts["hidden_sheets"] += 1
                continue
            counts["visible_sheets"] += 1
            label = _label(ws.title)
            if label:
                counts[label + "_tabs"] += 1
            height, width = geometry[ws._worksheet_path]
            if not height or not width:
                continue
            if (counts["mantova_reviewed_original"] and ws._worksheet_path == "xl/worksheets/sheet1.xml"
                    and height >= 16 and width >= 18):
                counts.update(_mantova_counts(ws, height))
            for row in ws.iter_rows(min_row=1, min_col=1, max_row=height, max_col=width):
                for cell in row:
                    if cell.data_type == "f":
                        counts["formula_cells"] += 1
                    elif cell.data_type in ("s", "inlineStr") and isinstance(cell.value, str):
                        text_size += len(cell.value)
                        if text_size > 5_000_000:
                            raise ValueError("Text limit")
                        label = _label(cell.value)
                        if label:
                            counts[label + "_cells"] += 1
        if not counts["visible_sheets"]:
            raise ValueError("No visible worksheet")
        return dict(counts)
    finally:
        book.close()


def inspect_labels(robot, report, store, proofs, verified_pages):
    """Reuse the census's verified landing links and recheck the complete archive receipt."""
    key = robot["authority_key"]
    page = f"{_HOST}/it/prefetture/{key}/evidenza/white-list"
    start = rotation.transform._capture_timestamp_utc(report.get("checked_at"))
    if (key not in _PATH or report.get("authority_key") != key or start is None
            or report.get("status") not in ("baseline", "changed", "unchanged")
            or report.get("last_successful_check_at") != report["checked_at"]
            or set(verified_pages) != set(robot["landing_pages"]) or page not in verified_pages):
        return {"status": "incomplete_check"}
    urls = {u for docs in verified_pages.values() for u in docs if u.lower().endswith(".xlsx")}
    if len(urls) != 1:
        return {"status": "review_document_links"}
    url, = urls
    if (url not in verified_pages[page] or not rotation.robots.allowed(url, robot["allowed_hosts"])
            or not url.startswith(_FILES) or ".." in url
            or not re.fullmatch(_PATH[key], url[len(_FILES):], re.I)
            or url not in report["discovered_documents"] or url not in report["captured_urls"]):
        return {"status": "review_document_links"}
    entry = rotation._entry(report, url, "candidate", start)
    meta = report["resources"].get(url, {})
    if (not entry or meta.get("resolved_url") != url or any(
            str(m.get("content_type", "")).split(";")[0].strip().lower() != _MIME
            for m in (entry["state"], meta))):
        return {"status": "check_original"}
    raw, receipt = rotation._verify(store, entry)
    if (len(raw) != meta["byte_size"] or sha256(raw).hexdigest() != meta["sha256"]
            or any(receipt[k] != entry["state"][k] for k in ("byte_size", "sha256", "capture_id"))):
        return {"status": "check_original"}
    proofs["worksheet_labels"] = receipt
    return {"status": "diagnostic_only", "signals": label_counts(raw, key)}
