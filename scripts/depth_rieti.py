"""Rieti, 21 December replay and isolated 26 December comparison of paired workbooks."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from hashlib import sha256
from io import BytesIO
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import openpyxl

import check_first_observations as prior
from depth_novara import _ids, _key, _text, _valid, _visible
from white_list_archive.acquisition import new_authority_archive_probe as probe


PINS = {
    "listed": ("ac66f4ef718f630bf4467714845d94c32d4f5bdbb39027b64ac6395ad2553105", 50427),
    "applicant": ("1258324a94a5f81750da4683c1fff3284c925f839cabd23b877910c46e8d996d", 47421),
}
# Protected census 50904660296, job 157133649914. These are physical shapes,
# not populations. A header may have two broad roles but distinct subtypes.
_SHAPE = {"listed": (275, 1, 6, 268, 11, 262), "applicant": (297, 3, 8, 286, 13, 280)}
# Fresh workbook census, job 160662381149. The applicant sheet has the same
# dimensions, but both workbook digests changed. Never reuse an earlier count.
PINS_26 = {
    "listed": ("63b74931f044ed3af492bb09e024710ba79d7a7372efff3d457563f5c5b3182a", 51651),
    "applicant": ("72fb741762cf987f6daae0b85a766ffa8c93ae31bd578d0862f2337786e77d15", 47365),
}
_SHAPE_26 = {"listed": (281, 1, 6, 274, 11, 268), "applicant": (297, 3, 8, 286, 13, 280)}
_FIRST_CAPTURE_26 = date(2026, 12, 24)
_OBSERVED_26 = date(2026, 12, 26)
_EPOCH = datetime(1899, 12, 30)
_OBSERVED = date(2026, 12, 21)
_FIRST_LISTED_CAPTURE = date(2026, 12, 3)
_APPROVED = 277
_HOLD = re.compile(r"\b(?:aggiornament|rinnov|in\s+corso|istruttori|sospes|sospens|cancell|revoc|dinieg|"
                   r"respin|rigett|archiviat|scadut|in\s+attesa|richiedent|rinunc|decadut)", re.I)


def _require(ok):
    if not ok:
        raise ValueError()


def _formula_flags(cells, height):
    """Only independent scalar formulas and bounded, single-column shared sets.

    Never evaluate a formula. Reject arrays and tables across their full output
    ranges so a cached spill cell cannot be mistaken for literal evidence.
    """
    flags, shared, spans = {}, defaultdict(set), {}
    for pos, cell in cells.items():
        kind, ref = cell.get("t", "normal"), cell.get("ref")
        flags[pos] = False
        if ref:
            left, top, right, bottom = openpyxl.utils.range_boundaries(ref)
            _require(1 <= top <= bottom <= height and 1 <= left <= right <= 13)
            if kind != "shared" or left != right:
                # A non-scalar spill could mask evidence outside this cell.
                _require((left, top) == (right, bottom) == (pos[1] + 1, pos[0] + 1))
                continue
        if kind == "normal" and not ref:
            flags[pos] = bool((cell.text or "").strip())
        elif kind == "shared" and (cell.get("si") or "").isdigit():
            idx = cell.get("si")
            shared[idx].add(pos)
            if ref:
                _require(idx not in spans and (top - 1, left - 1) == pos)
                if (cell.text or "").strip():
                    spans[idx] = {(i, left - 1) for i in range(top - 1, bottom)}
            elif cell.text:
                raise ValueError()
    for idx, positions in shared.items():
        if idx in spans:
            _require(positions == spans[idx])
            flags.update(dict.fromkeys(positions, True))
    return flags


def _grid(raw, role, *, current=False):
    """Compare all cached values with physical XML cells. Retain the formula mask."""
    pins, shape = (PINS_26, _SHAPE_26) if current else (PINS, _SHAPE)
    _require(type(raw) is bytes and (sha256(raw).hexdigest(), len(raw)) == pins[role])
    height, empty, single, multi, _, _ = shape[role]
    path = "xl/worksheets/sheet1.xml"
    clean = BytesIO()
    with ZipFile(BytesIO(raw)) as archive, ZipFile(clean, "w") as out:
        names = archive.namelist()
        _require(len(names) == len(set(names)) <= 150 and sum(p.file_size for p in archive.infolist()) < 8_000_000)
        _require([p for p in names if re.fullmatch("xl/worksheets/[^/]+[.]xml", p)] == [path])
        for name in names:
            if re.fullmatch("xl/printerSettings/printerSettings[0-9]+[.]bin", name):
                continue
            _require(not name.lower().endswith(".bin") and not name.startswith("xl/externalLinks/"))
            out.writestr(name, archive.read(name))
        strings = []
        if "xl/sharedStrings.xml" in names:
            strings = [_text(s) for s in ET.fromstring(archive.read("xl/sharedStrings.xml"))]
        xml = ET.fromstring(archive.read(path))
        styles = ET.fromstring(archive.read("xl/styles.xml"))
    suppressed = {x.get("numFmtId") for x in styles.findall("{*}numFmts/{*}numFmt")
                  if ";;;" in x.get("formatCode", "")}
    masked_styles = {str(i) for i, x in enumerate(styles.find("{*}cellXfs"))
                     if x.get("numFmtId") in suppressed}
    physical, formulas, hidden, errors, row_ids = {}, {}, set(), set(), set()
    for c in xml.iterfind(".//{*}col"):
        if not _visible(c) or float(c.get("width", "1")) <= 0:
            hidden.update((i, j) for j in range(int(c.get("min")) - 1, min(int(c.get("max")), 13))
                          for i in range(height))
    for merge in xml.iterfind(".//{*}mergeCell"):
        x, y, right, bottom = openpyxl.utils.range_boundaries(merge.get("ref"))
        hidden.update((i, j) for i in range(y - 1, min(height, bottom)) for j in range(x - 1, min(13, right)))
    _require(not any(d.get("zeroHeight", "0") not in ("0", "false") for d in xml.iterfind(".//{*}sheetFormatPr")))
    for row in xml.iterfind("{*}sheetData/{*}row"):
        i = int(row.get("r")) - 1
        _require(0 <= i < height and i not in row_ids)
        row_ids.add(i)
        if not _visible(row) or float(row.get("ht", "1")) <= 0:
            hidden.update((i, j) for j in range(13))
        for cell in row.iterfind("{*}c"):
            col, number = re.fullmatch(r"([A-M])([1-9][0-9]*)", cell.get("r")).groups()
            pos = (i, ord(col) - 65)
            _require(int(number) == i + 1 and pos not in physical)
            if cell.get("s", "0") in masked_styles:
                hidden.add(pos)
            formula = cell.find("{*}f")
            if formula is not None:
                formulas[pos] = formula
            tag, value = cell.get("t", "n"), cell.findtext("{*}v")
            if tag == "s":
                _require(0 <= int(value) < len(strings))
                value = strings[int(value)]
            elif tag == "inlineStr":
                value = _text(cell)
            elif tag == "n" and value:
                value = float(value)
            elif tag == "b":
                value = bool(int(value))
            elif tag == "d":
                value = datetime.fromisoformat(value)
            elif tag == "e":
                errors.add(i)
            else:
                _require(tag in ("str", "n"))
            physical[pos] = None if value == "" else value
    _require(len(physical) == len(list(xml.iterfind(".//{*}c"))))
    _require(len(formulas) == len(list(xml.iterfind(".//{*}f"))))
    book = openpyxl.load_workbook(BytesIO(clean.getvalue()), read_only=True, keep_links=False, data_only=True)
    try:
        sheet, = book.worksheets
        _require(book.epoch == _EPOCH and sheet.sheet_state == "visible" and sheet._worksheet_path == path)
        _require((sheet.max_row, sheet.max_column) == (height, 13))
        rows = list(sheet.iter_rows(min_row=1, max_row=height, max_col=13, values_only=True))
        _require(len(rows) == height)
        shapes = []
        for i, row in enumerate(rows):
            present = 0
            for j, value in enumerate(row):
                expected = physical.get((i, j))
                if isinstance(value, datetime) and isinstance(expected, float):
                    _require(expected >= 61)
                    if not expected.is_integer():
                        errors.add(i)
                    expected = _EPOCH + timedelta(milliseconds=round(expected * 86_400_000))
                _require(value == expected or (value == "" and expected is None))
                present += (i, j) in formulas or probe.cell_shape(value) != "blank"
            shapes.append(min(2, present))
        _require(tuple(shapes.count(j) for j in range(3)) == (empty, single, multi))
    finally:
        book.close()
    return rows, shapes, hidden, _formula_flags(formulas, height), errors, clean.getvalue()


def _header(rows, shapes, role, *, current=False):
    profile = _SHAPE_26 if current else _SHAPE
    anchors = []
    partial = {"address", "identifier", "expiry_date", "listing_date", "status"}
    for i, row in enumerate(rows):
        cols = probe._header_role_columns(row)
        if set(cols) == partial or probe.header_row_role(row):
            anchors.append((i, cols, probe.header_subtype_columns(row)))
    (i, cols, kinds), = anchors
    _require((sum(map(bool, shapes[:i])), sum(map(bool, shapes[i+1:]))) == profile[role][-2:])
    if role == "listed":
        _require(set(cols) == partial and set(kinds) == {"generic_address", "registered_office", "tax_code"})
        _require(len(cols["address"]) == 2 and len(cols["identifier"]) == 1)
        fields = {k: cols[k] for k in ("listing_date", "expiry_date", "status")}
    else:
        _require(set(cols) == {"address", "identifier", "name", "status"})
        _require(set(kinds) == {"registered_office", "tax_code", "vat_number"})
        _require(len(cols["identifier"]) == 2 and len(cols["address"]) == 1)
        fields = {k: cols[k] for k in ("name", "status")}
    fields.update(kinds)
    _require(all(len(v) == 1 for v in fields.values()))
    _require(len({v[0] for v in fields.values()}) == len(fields))
    return i, {k: v[0] for k, v in fields.items()}


def _applications(grid, *, current=False):
    cutoff = _FIRST_CAPTURE_26 if current else _OBSERVED
    rows, shapes, hidden, formulas, errors, clean = grid
    anchor, indices = _header(rows, shapes, "applicant", current=current)
    _require(not any(i == anchor for i, _ in formulas))
    old = {(prior.clean(r[0]), prior.clean(r[1]), day.date())
           for r, day in prior.sheet_rows(BytesIO(clean), 15, 1, 7)
           if date(2012, 1, 1) <= day.date() <= cutoff}
    new = set()
    for i, row in enumerate(rows[15:], 15):
        if (prior.clean(row[0]) and prior.clean(row[1]) and type(row[7]) is datetime
                and date(2012, 1, 1) <= row[7].date() <= cutoff):
            _require(i > anchor and i not in errors
                     and not any((i, j) in hidden or (i, j) in formulas for j in (0, 1, 7)))
            new.add((prior.clean(row[0]), prior.clean(row[1]), row[7].date()))
    _require(old == new)
    return new, indices["name"], rows[anchor]


def _prior(grid):
    keys, label, _ = _applications(grid)
    _require(len(keys) == _APPROVED)
    return len(keys), label


def _codes(row):
    # Reject possible duplicates even in mixed cells and numbers that lost leading zeroes.
    return set().union(*(_ids(int(v) if type(v) is float and v.is_integer() else v)
                         for v in row if type(v) in (str, int, float)))


def _native(v):
    return type(v) is datetime and v.time() == datetime.min.time()


def _formula_kind(value, supported, error):
    if not supported:
        return "unsupported"
    if error:
        return "error"
    if value in ("", None):
        return "empty"
    if _native(value):
        return "date"
    if type(value) in (float, int):
        return "number"
    if isinstance(value, str):
        return "text"
    return "unsupported"


def _formula_checks(rows, fields, formulas, errors, counts):
    roles = {j: k if k in {"listing_date", "expiry_date", "status"} else "identity"
             for k, j in fields.items()}
    for key in ("identity", "listing_date", "expiry_date", "status", "other",
                "empty", "date", "number", "text", "error", "unsupported"):
        counts["formula_" + key] = 0
    blocked = set()
    for (i, j), supported in formulas.items():
        value = rows[i][j]
        role = roles.get(j, "other")
        kind = _formula_kind(value, supported, i in errors)
        counts["formula_" + role] += 1
        counts["formula_" + kind] += 1
        # Treat ONLY the bound expiry column as optional. Check the cache
        # shape defensively, never use it to establish a date or a status.
        if role != "expiry_date" or not (kind in ("empty", "date") or
                (kind == "number" and 61 <= value <= 2958465 and int(value) == value)):
            blocked.add(i)
    return blocked


def _screen(grid, requests, approved, request_label, *, current=False, historical=None):
    observed = _OBSERVED_26 if current else _OBSERVED
    first = _FIRST_CAPTURE_26 if current else _FIRST_LISTED_CAPTURE
    rows, shapes, hidden, formulas, errors, _ = grid
    anchor, fields = _header(rows, shapes, "listed", current=current)
    _require(anchor not in errors and not any(i == anchor for i, _ in formulas)
             and not any((anchor, j) in hidden for j in fields.values()))
    formula_rows = {i for i, _ in formulas}
    counts = dict(listed_rows=len(rows), applicant_rows=len(requests[0]), applicant=approved,
                  formulas=len(formulas), formula_rows=len(formula_rows), applicant_formulas=len(requests[3]),
                  accepted_formula_rows=0, formula_excluded_rows=0, layout_issues=0,
                  exact_code=0, numeric_code=0, valid_code=0, complete_dates=0,
                  dated_listing_rows=0, text_listing_rows=0,
                  no_note=0, unique_code=0, listed_overlap=0, listed=0,
                  listed_identifier=0, listed_date=0, listed_unusable=0, listed_status=0, listed_collision=0)
    blocked = _formula_checks(rows, fields, formulas, errors, counts)
    veto, labels = set(), set()
    pairs = [(requests[0], request_label)]
    if historical is not None:
        pairs.append(historical)
    for workbook, label in pairs:
        for row in workbook:
            veto.update(_codes(row))
            labels.update(_key(row[j]) for j in {0, label} if _key(row[j]))
    positions = defaultdict(set)
    for i, row in enumerate(rows):
        for k in _codes(row):
            positions[k].add(i)
    for i, row in enumerate(rows):
        if i <= anchor or shapes[i] < 2:
            continue
        code = row[fields["tax_code"]]
        a, b = row[fields["listing_date"]], row[fields["expiry_date"]]
        # Independent diagnostics, including rejected rows, count literal
        # cells only. These totals are not additional eligible presences.
        literal_code = (i, fields["tax_code"]) not in formulas
        literal_date = (i, fields["listing_date"]) not in formulas
        exact = literal_code and isinstance(code, str) and bool(re.fullmatch("[0-9]{11}", code))
        valid = exact and _valid(code)
        dated = literal_date and _native(a) and date(2012, 1, 1) <= a.date() <= first
        counts["numeric_code"] += int(literal_code and type(code) in (int, float))
        counts["exact_code"] += int(exact)
        counts["valid_code"] += int(valid)
        counts["dated_listing_rows"] += int(dated)
        counts["text_listing_rows"] += int(literal_date and isinstance(a, str) and bool(a))
        if i in blocked:
            counts["formula_excluded_rows"] += 1
            continue
        if (i in errors or any((i, j) in hidden for j in fields.values())
                or any((i, j) in hidden and probe.cell_shape(x) != "blank" for j, x in enumerate(row))):
            counts["layout_issues"] += 1
            continue
        if not valid:
            counts["listed_identifier"] += 1
            continue
        # Documented inscription only. No date or validity is derived from
        # a formula. Literal conflicting dates remain grounds to withhold.
        literal_expiry = (i, fields["expiry_date"]) not in formulas
        if not dated or (literal_expiry and b not in (None, "") and
                         (not _native(b) or b.date() <= a.date())):
            counts["listed_date"] += 1
            continue
        if literal_expiry and _native(b) and observed < b.date() <= first.replace(year=first.year + 1):
            counts["complete_dates"] += 1
        seat, state = row[fields["registered_office"]], row[fields["status"]]
        if (not isinstance(seat, str) or sum(c.isalpha() for c in seat) < 2
                or _key(seat) in {"nd", "na", "nonindicato", "nondisponibile", "assente"}):
            counts["listed_unusable"] += 1
            continue
        if (state not in (None, "", "Iscritta", "ISCRITTA")
                or any(_HOLD.search(v) for v in row if isinstance(v, str))):
            counts["listed_status"] += 1
            continue
        counts["no_note"] += 1
        key = code.lstrip("0")
        if positions[key] != {i} or _codes(row) != {key}:
            counts["listed_collision"] += 1
            continue
        counts["unique_code"] += 1
        # The listed header does not bind a name. Never infer one from position.
        # Compare *every* text cell with application labels for a negative veto.
        if key in veto or any(_key(v) in labels for v in row if isinstance(v, str)):
            counts["listed_overlap"] += 1
            continue
        counts["listed"] += 1
        counts["accepted_formula_rows"] += int(i in formula_rows)
    counts["listed_excluded_rows"] = len(rows) - counts["listed"]
    return counts


def diagnostics(listed: bytes, applicants: bytes) -> dict:
    try:
        entries = _grid(listed, "listed")
        requests = _grid(applicants, "applicant")
        return _screen(entries, requests, *_prior(requests))
    except Exception:
        raise ValueError("Rieti private review failed") from None


def review(listed: bytes, applicants: bytes) -> dict:
    metrics = diagnostics(listed, applicants)
    if min(metrics["listed"], metrics["applicant"]) < 10:
        raise ValueError("Rieti private review failed")
    return {k: metrics[k] for k in ("listed", "applicant", "listed_rows", "applicant_rows")}


def _exact_requests(rows, keys):
    # Extra cross-version diagnostic. Equality of A/B/H keys does not prove
    # that the rest of the physical row (including other identifiers) agrees.
    return {row for row in rows[15:] if type(row[7]) is datetime
            and (prior.clean(row[0]), prior.clean(row[1]), row[7].date()) in keys}


def _request_header(value):
    if not isinstance(value, str):
        return False
    return bool(re.fullmatch(
        r"data (?:di )?(?:presentazione |ricezione )?(?:della |dell )?(?:prima )?"
        r"(?:domanda|istanza|richiesta)(?: (?:di |per )?(?:prima )?iscrizione)?",
        " ".join(re.sub(r"[’']", " ", value.casefold()).split())))


def diagnostics_26(listed: bytes, applicants: bytes, original_applicants: bytes | None = None) -> dict:
    """Compare the changed pair. No application role or approval follows from sheet dimensions.

    The third input is the accepted 21 December application document. Only
    with this input can we compare the previous keys and veto collisions in
    both versions. Return no text, row numbers or inferred applicant status.
    """
    try:
        entries = _grid(listed, "listed", current=True)
        requests = _grid(applicants, "applicant", current=True)
        current, label, header = _applications(requests, current=True)
        previous = None
        stats = dict(doc_date_headers=int(_request_header(header[7])))
        if original_applicants is not None:
            legacy = _grid(original_applicants, "applicant")
            before, old_label, old_header = _applications(legacy)
            _require(len(before) == _APPROVED)
            previous = (legacy[0], old_label)
            stats.update(legacy_retained=len(before & current),
                         applicant_agree_rows=len(_exact_requests(legacy[0], before)
                                                  & _exact_requests(requests[0], current)),
                         aligned_geometry=int(old_header == header and old_label == label))
        # Column H is inherited from the accepted layout, not a recognised
        # application-date header. This comparison alone is never a release.
        return dict(_screen(entries, requests, len(current), label, current=True,
                            historical=previous), **stats)
    except Exception:
        raise ValueError("Rieti comparison failed") from None
