"""Undated physical candidates only. Never assign administrative status or merge sectors."""
from hashlib import sha256
import re
from zipfile import ZipFile

from .multi_prefecture_tables import ParsedBatch, _clean, _record

NAME = "private_successor_positions"
ROUTES = {
    "frosinone-listed": ".pdf", "ferrara-provincial-listed": ".pdf",
    "belluno-combined": ".pdf", "lecco-applicants": ".pdf",
    "forli-cesena-combined": ".pdf", "asti-listed": ".pdf",
    "palermo-applicants": ".pdf", "cuneo-applicants": ".pdf",
    "imperia-listed": ".xlsx", "bolzano-bozen-listed": ".docx",
    "pescara-applicants": ".doc", "imperia-applicants": ".doc", "prato-applicants": ".doc",
}


ADDITIONAL = {"lucca-listed": ".pdf", "lucca-applicants": ".pdf",
              "napoli-applicants": ".pdf", "firenze-applicants": ".pdf",
              "matera-listed": ".xlsx", "matera-applicants": ".xlsx"}


def literal(cell):
    if cell.data_type == "s":
        return _clean(cell.value)
    if cell.data_type == "f" and isinstance(cell.value, str):
        match = re.fullmatch(r'="([^"]*)"', cell.value)
        if match:
            return _clean(match[1])
    return ""


def matera_layout(labels):
    columns = []
    for options in ({"prefetturacompetente", "prefettura"}, {"codicefiscale", "cf", "codicefiscalepartitaiva"},
                    {"ragionesociale", "denominazione", "denominazionesociale"}):
        indices = [i for i, label in enumerate(labels) if label in options]
        if len(indices) != 1:
            return None
        columns.append(indices[0])
    return tuple(columns)


def matera(path, role):
    import openpyxl
    with ZipFile(path) as book:
        if len(book.infolist()) > 500 or sum(x.file_size for x in book.infolist()) > 40_000_000:
            raise ValueError("Office bounds")
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        if len(workbook.worksheets) > 10:
            raise ValueError("Sheet bound")
        for t, sheet in enumerate(workbook.worksheets, 1):
            if sheet.sheet_state != "visible" or not 1 <= (sheet.max_row or 0) <= 12000:
                continue
            layout = None
            for i, row in enumerate(sheet.iter_rows(max_col=16), 1):
                values = [literal(c) for c in row]
                labels = [re.sub("[^a-z]", "", v.casefold()) for v in values]
                if any(x in labels for x in ("codicefiscale", "ragionesociale", "prefetturacompetente")):
                    layout = matera_layout(labels)
                    continue
                if layout:
                    authority, fiscal, company = layout
                    if labels[authority] in {"mt", "matera", "prefetturadimatera"}:
                        yield [t, i], values[company], [values[fiscal]]
    finally:
        workbook.close()


def additional(path, cfg):
    area, role = cfg["authority_key"], cfg["population_scope"]
    if area == "matera":
        yield from matera(path, role)
        return
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        if not 1 <= len(pdf.pages) <= (500 if area == "napoli" else 150):
            raise ValueError("Page bound")
        for p, page in enumerate(pdf.pages, 1):
            try:
                if area == "firenze":
                    from . import firenze_sources as f
                    words = page.extract_words(x_tolerance=2, y_tolerance=2, keep_blank_chars=False)
                    office, code, day, outcome = f._header_x(words, p)
                    for i, word in enumerate(words, 1):
                        if (f._DATE.fullmatch(str(word.get("text", "")))
                                and day-5 <= float(word["x0"]) < outcome):
                            line = f._words_in_source_row(words, word)
                            if f._column_text(line, day, outcome) == word["text"]:
                                yield [p, i], f._column_text(line, 0, office), [f._column_text(line, code, day)]
                    continue
                for t, table in enumerate(page.extract_tables(), 1):
                    for i, row in enumerate(table, 1):
                        cells = [_clean(x) for x in row]
                        if area == "napoli":
                            if len(cells) == 8 and cells[0].isdigit():
                                yield [p, t, i], cells[1], [cells[4]]
                        elif len(cells) == (6 if role == "listed" else 5) and cells[1]:
                            yield [p, t, i], cells[0], [cells[2]]
            finally:
                page.close()


def office_rows(path):
    if path.suffix == ".doc":
        from . import pescara_legacy_doc as doc
        root = doc._antiword_docbook(path)
        active = False
        for n, row in enumerate(root.findall(".//informaltable//tgroup//row"), 1):
            values = [_clean("".join(e.itertext())) for e in row.findall("./entry")]
            if doc._is_header(values):
                active = tuple(values) == doc._EXPECTED_APPLICANT_HEADER
            elif active and len(values) == 6:
                yield [n], values[0], [values[3]]
        return
    with ZipFile(path) as book:
        if len(book.infolist()) > 1000 or sum(m.file_size for m in book.infolist()) > 60_000_000:
            raise ValueError("Office bounds")
    if path.suffix == ".docx":
        from . import bolzano_docx as doc
        for t, table in enumerate(doc.Document(path).tables, 1):
            if len(table.rows) < 3:
                continue
            try:
                doc._validate_listed_header(doc._physical_cells(table.rows[0]), t)
            except RuntimeError:
                continue
            for n, row in enumerate(table.rows, 1):
                values = doc._physical_cells(row)
                if n > 2 and len(values) >= 7:
                    yield [t, n], values[0], [values[3]]
        return
    import openpyxl
    book = openpyxl.load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        if len(book.worksheets) > 30:
            raise ValueError("Sheet bound")
        for t, sheet in enumerate(book.worksheets, 1):
            if sheet.sheet_state != "visible":
                continue
            active = False
            for n, cells in enumerate(sheet.iter_rows(max_col=7, max_row=5000), 1):
                values = [_clean(c.value) if c.data_type == "s" else "" for c in cells]
                if "ragione sociale" in values[0].casefold():
                    active = "codice fiscale" in values[3].casefold()
                elif active and values[0] and values[3]:
                    yield [t, n], values[0], [values[3]]
    finally:
        book.close()


def valid_number(token):
    if not re.fullmatch("[0-9]{11}", token) or len(set(token)) < 3:
        return False
    return sum(int(c) if i % 2 == 0 else (0, 2, 4, 6, 8, 1, 3, 5, 7, 9)[int(c)]
               for i, c in enumerate(token)) % 10 == 0


def checked_cell(value):
    """One explicit fiscal token in its own cell. No guessed or padded digits."""
    from white_list_archive.semantic.fiscal_audit import valid_cf
    text = _clean(value).upper()
    plain = "".join(text.split())
    if len(plain) == 16 and plain.isascii() and valid_cf(plain):
        return plain
    text = re.sub(r"^(?:C\.?\s*F\.?|CODICE FISCALE|P\.?\s*I\.?\s*(?:VA)?|PARTITA IVA)\s*[:=-]?\s*",
                  "", text)
    token = "".join(text.split())
    if token.isascii() and (valid_number(token) or (len(token) == 16 and valid_cf(token))):
        return token
    return ""


def ruled(table):
    """Infer a fiscal column only with repeated, independent checksum evidence."""
    from collections import defaultdict
    from white_list_archive.semantic.fiscal_audit import valid_cf
    groups = defaultdict(set)
    rows = []
    for n, raw in enumerate(table, 1):
        cells = [_clean(x) for x in raw]
        if not 3 <= len(cells) <= 16:
            continue
        name = 1 if not cells[0] or re.fullmatch(r"\d{1,5}[.)]?", cells[0]) else 0
        if not any(c.isalpha() for c in cells[name]):
            continue
        codes = []
        for i, cell in enumerate(cells[name+1:], name+1):
            token = "".join(cell.upper().split())
            if not token.isascii():
                continue
            if ((re.fullmatch("[0-9]{11}", token) and valid_number(token))
                    or (len(token) == 16 and valid_cf(token))):
                groups[len(raw), name, i].add(token)
                codes.append(i)
        rows.append((n, name, cells, codes))
    for n, name, cells, codes in rows:
        accepted = [cells[i] for i in codes if len(groups[len(cells), name, i]) >= 2]
        if accepted:
            yield n, cells[name], accepted


def palermo_grid(tables):
    # The source keeps CF and IVA in adjacent cells. Never overwrite one
    # with the other, including when a single value fails its checksum.
    from white_list_archive.semantic.fiscal_audit import valid_cf
    evidence = set()
    rows = []
    for page, t, table in tables:
        for i, raw in enumerate(table, 1):
            if len(raw) != 18:
                continue
            cells = [_clean(x) for x in raw]
            if not any(c.isalpha() for c in cells[1]) or not cells[2]:
                continue
            for value in cells[5:7]:
                token = "".join(value.upper().split())
                if token.isascii() and (valid_number(token) or valid_cf(token)):
                    evidence.add(token)
            rows.append(([page, t, i], cells[1], cells[5:7]))
    if len(evidence) >= 2:
        yield from rows


def positioned(path, area):
    if area == "palermo":
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            tables = []
            for n, page in enumerate(pdf.pages, 1):
                for t, table in enumerate(page.extract_tables(), 1):
                    tables.append((n, t, table))
                page.close()
            yield from palermo_grid(tables)
    else:
        from . import cuneo_positioned as c
        lines, texts = c._lines(path)
        anchors = [l for l in lines if "Data presentazione" in l.text and "istanza" in l.text]
        for i, a in enumerate(anchors):
            end = anchors[i+1].pos if i+1 < len(anchors) else len(lines)
            head = []
            for line in lines[a.pos:end]:
                if line.page != a.page or any(c._DATE_DASH.fullmatch(str(w["text"])) and
                                               c._centre(w) >= 700 for w in line.words):
                    break
                if "Attività" not in line.text:
                    head.append(line)
            name = _clean(" ".join(c._band(l, 0, 196) for l in head))
            context = " ".join(c._band(l, 420, 600) for l in head)
            ids = re.findall(r"(?<!\d)\d{11}(?!\d)", context)
            if len(ids) == 1:
                yield [a.page, a.pos+1], name, ids


def page_rows(page, area):
    if area == "forli-cesena":
        from . import forli_cesena_combined as f
        lines = (page.extract_text(layout=True, x_tolerance=1, y_tolerance=3) or "").splitlines()
        starts = [(i, f._record_start(line)) for i, line in enumerate(lines, 1)]
        if any(start and start[0] for _, start in starts):
            for i, start in starts:
                if start:
                    yield [i], start[1], [start[0]]
            return
        grids = list(page.extract_tables())
        found = False
        for t, table in enumerate(grids, 1):
            for i, name, codes in ruled(table):
                found = True
                yield [t, i], name, codes
        if found:
            return
        for i, line in enumerate((page.extract_text() or "").splitlines(), 1):
            match = re.fullmatch(r"\s*(?:\d{1,4}[.)]?\s+)?([0-9]{11})\s+(.+)", line)
            if match and valid_number(match[1]):
                yield [i], match[2], [match[1]]
    elif area == "lecco":
        from . import lecco_rect_tables as l
        for i, rect in enumerate(page.rects, 1):
            if (l._is_white_rect(rect) and 442.5 <= rect["x0"] <= 443.5
                    and 52.6 <= rect["width"] <= 53.2 and rect["height"] > 20
                    and l._DATE.fullmatch(l._rect_text(page, rect))):
                y = (rect["top"] + rect["bottom"])/2
                try:
                    cells = [l._full_cell(page, y=y, spec=spec, locator=str(i), column=j)[0]
                             for j, spec in enumerate(l._APPLICANT_SPECS)]
                except RuntimeError:
                    continue
                yield [i], cells[0], [cells[3]]
    elif area == "asti":
        from . import asti_positioned as a
        words = page.extract_words(use_text_flow=False, keep_blank_chars=False, x_tolerance=1, y_tolerance=2)
        dates = a._date_spans(words)
        for t, table in enumerate(page.find_tables(), 1):
            if not a._section_info(table):
                continue
            anchors = sorted((s for s in dates if 510 <= s["x0"] < 610 and
                              table.bbox[1] <= (s["top"]+s["bottom"])/2 <= table.bbox[3]),
                             key=lambda s: s["top"])
            if not anchors or any(y["top"]-x["top"] < 4 for x,y in zip(anchors, anchors[1:])):
                continue
            bounds = a._row_bounds(anchors, a._header_bottom(table), table.bbox[3])
            for i, (lo, hi) in enumerate(bounds, 1):
                yield [t, i], a._text_in_band(words, 20, 145, lo, hi), [a._text_in_band(words, 380, 510, lo, hi)]
    else:
        width, fiscal = {"belluno": (8, 2), "ferrara": (7, 3), "frosinone": (7, 2)}[area]
        for t, table in enumerate(page.extract_tables(), 1):
            for i, raw in enumerate(table, 1):
                if len(raw) == width or (area == "frosinone" and len(raw) > width):
                    if area == "belluno":
                        from .belluno_combined import _fold_row, _HEADER
                        # Preserve every locator, including headings. Only an
                        # exact same-table heading permits an alternative proof.
                        if i > 1 and len(table[0]) == width and _fold_row(table[0]) == _HEADER:
                            yield [t, i], _clean(raw[0]), tuple(map(_clean, raw))
                            continue
                    yield [t, i], _clean(raw[0]), [_clean(raw[fiscal])]


def physical(path, area):
    if path.suffix != ".pdf":
        yield from office_rows(path)
        return
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        if not 1 <= len(pdf.pages) <= 200:
            raise ValueError("Page bound")
        if area not in {"palermo", "cuneo"}:
            for n, page in enumerate(pdf.pages, 1):
                try:
                    for loc, name, codes in page_rows(page, area):
                        yield [n, *loc], name, codes
                finally:
                    page.close()
            return
    yield from positioned(path, area)


def parse(path, cfg):
    key, area = cfg["source_key"], cfg["authority_key"]
    scope = {"listed": "listed", "combined": "listed_and_applicant", "applicants": "applicant"}
    if ((ROUTES | ADDITIONAL).get(key) != path.suffix or area != key.removesuffix("-provincial-listed").removesuffix("-combined").removesuffix("-applicants").removesuffix("-listed")
            or cfg["population_scope"] != scope[key.split("-")[-1]] or cfg.get("reference_date") != ""
            or not 0 < path.stat().st_size <= (35_000_000 if area == "napoli" else 12_000_000)
            or sha256(path.read_bytes()).hexdigest() != cfg["sha256"]):
        raise ValueError("Unbound candidate")
    if key in {"imperia-applicants", "prato-applicants"}:
        from . import legacy_applicant_candidates
        return legacy_applicant_candidates.parse(path, cfg, NAME)
    rows, held = [], []
    source = additional(path, cfg) if key in ADDITIONAL else physical(path, area)
    for loc, name, codes in source:
        if len(rows)+len(held) >= 15000:
            raise ValueError("Physical row bound")
        evidence = {}
        if area == "belluno" and len(codes) == 8:
            from .belluno_combined import _parse_row
            raw, codes = codes, [codes[2]]
            if raw[1]:
                try:
                    _parse_row(list(raw), cfg, 1)
                except (ValueError, RuntimeError):
                    pass
                else:
                    evidence = {"document_cells": list(raw), "layout_checked": True}
        probes = codes
        if area == "belluno":
            probes = codes + [checked_cell(code) for code in codes]
        if area == "lucca":
            from .lucca_tables import _source_identifiers
            probes = _source_identifiers(codes[0])
        if (not name or len(name) > 500 or "@" in name or not any(c.isalpha() for c in name)
                or not evidence and not any(re.fullmatch(r"[0-9]{11}|[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]",
                                        "".join(code.upper().split())) for code in probes)):
            held.append((loc, "missing_name" if not name else "missing_code" if not any(codes) else "unconfirmed"))
            continue
        row = _record(cfg, len(rows)+1, name=name, identifier_raw=" / ".join(codes),
                      status="other_or_unknown", source_fields=dict(physical_position=loc, fiscal_cells=codes, **evidence))
        row.update(parser_name=NAME, parser_version="5", identifiers=[])
        rows.append(row)
    if not rows:
        raise ValueError("No provisional identities")
    return ParsedBatch(rows, dict(held_positions=held, candidate_quality_flags=[
        "physical_candidates_only", "incomplete_physical_coverage", "successor_review"],
        publication_approved=False, edition_verified=False))


def form_clues(text):
    """Route to manual document review only, never decide an edition."""
    flat = " ".join(text.casefold().split())
    if (not 40 <= len(flat.split()) <= 500 or "fiscale" not in flat and "partita iva" not in flat
            or not re.search(r"firma|sottoscrizione", flat)
            or not re.search(r"_{4,}|\.{6,}", flat)
            or len(re.findall(r"sottoscritt[oa]|dichiara di|chiede|richiede", flat)) < 2
            or re.search(r"sezion|elenco delle (?:imprese|ditte)|provv\.|scadenza", flat)
            or re.search(r"\d{11}|[a-z]{6}\d\d[a-z]\d\d[a-z]\d{3}[a-z]", flat.replace(" ", ""))):
        return False
    return True


def review_attachment(raw):
    import io
    import pdfplumber
    if not raw.startswith(b"%PDF-") or len(raw) > 2_500_000:
        return False
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        if len(pdf.pages) != 1:
            return False
        page = pdf.pages[0]
        return not page.images and not page.find_tables() and form_clues(page.extract_text() or "")
