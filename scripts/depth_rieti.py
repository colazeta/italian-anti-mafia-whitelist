"""Private, read-only replay of the paired Rieti originals observed on 21 December."""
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
_EPOCH = datetime(1899, 12, 30)
_OBSERVED = date(2026, 12, 21)
_FIRST_LISTED_CAPTURE = date(2026, 12, 3)
_APPROVED = 277
_HOLD = re.compile(r"\b(?:aggiornament|rinnov|in\s+corso|istruttori|sospes|sospens|cancell|revoc|dinieg|"
                   r"respin|rigett|archiviat|scadut|in\s+attesa|richiedent|rinunc|decadut)", re.I)


def _require(ok):
    if not ok:
        raise ValueError()


def _grid(raw, role):
    """Compare every cached value with its physical XML cell. Keep a separate formula veto."""
    _require(type(raw) is bytes and (sha256(raw).hexdigest(), len(raw)) == PINS[role])
    height, empty, single, multi, _, _ = _SHAPE[role]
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
    physical, formulas, hidden, errors, row_ids = {}, set(), set(), set(), set()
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
            if cell.find("{*}f") is not None:
                formulas.add(pos)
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
    return rows, shapes, hidden, formulas, errors, clean.getvalue()


def _header(rows, shapes, role):
    anchors = []
    partial = {"address", "identifier", "expiry_date", "listing_date", "status"}
    for i, row in enumerate(rows):
        cols = probe._header_role_columns(row)
        if set(cols) == partial or probe.header_row_role(row):
            anchors.append((i, cols, probe.header_subtype_columns(row)))
    (i, cols, kinds), = anchors
    _require((sum(map(bool, shapes[:i])), sum(map(bool, shapes[i+1:]))) == _SHAPE[role][-2:])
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


def _prior(grid):
    rows, shapes, hidden, formulas, errors, clean = grid
    anchor, indices = _header(rows, shapes, "applicant")
    old = {(prior.clean(r[0]), prior.clean(r[1]), day.date())
           for r, day in prior.sheet_rows(BytesIO(clean), 15, 1, 7)
           if date(2012, 1, 1) <= day.date() <= _OBSERVED}
    new = set()
    for i, row in enumerate(rows[15:], 15):
        if (prior.clean(row[0]) and prior.clean(row[1]) and type(row[7]) is datetime
                and date(2012, 1, 1) <= row[7].date() <= _OBSERVED):
            _require(i > anchor and i not in errors and not any((i, j) in hidden | formulas for j in (0, 1, 7)))
            new.add((prior.clean(row[0]), prior.clean(row[1]), row[7].date()))
    _require(old == new and len(new) == _APPROVED)
    return len(new), indices["name"]


def _codes(row):
    # Reject possible duplicates even in mixed cells and numbers that lost leading zeroes.
    return set().union(*(_ids(int(v) if type(v) is float and v.is_integer() else v)
                         for v in row if type(v) in (str, int, float)))


def _native(v):
    return type(v) is datetime and v.time() == datetime.min.time()


def _screen(grid, requests, approved, request_label):
    rows, shapes, hidden, formulas, errors, _ = grid
    anchor, fields = _header(rows, shapes, "listed")
    _require(anchor not in errors and not any((anchor, j) in hidden | formulas for j in fields.values()))
    blocked = {i for i, _ in formulas} | errors
    counts = dict(listed_rows=len(rows), applicant_rows=len(requests), applicant=approved,
                  formulas=len(formulas), layout_issues=0, exact_code=0, valid_code=0, complete_dates=0,
                  no_note=0, unique_code=0, listed_overlap=0, listed=0)
    veto, labels = set(), set()
    for row in requests:
        veto.update(_codes(row))
        labels.update(_key(row[j]) for j in {0, request_label} if _key(row[j]))
    positions = defaultdict(set)
    for i, row in enumerate(rows):
        for k in _codes(row):
            positions[k].add(i)
    for i, row in enumerate(rows):
        if i <= anchor or shapes[i] < 2:
            continue
        if (i in blocked or any((i, j) in hidden for j in fields.values())
                or any((i, j) in hidden and probe.cell_shape(x) != "blank" for j, x in enumerate(row))):
            counts["layout_issues"] += 1
            continue
        code = row[fields["tax_code"]]
        if not isinstance(code, str) or not re.fullmatch("[0-9]{11}", code):
            continue
        counts["exact_code"] += 1
        if not _valid(code):
            continue
        counts["valid_code"] += 1
        a, b = row[fields["listing_date"]], row[fields["expiry_date"]]
        if not (_native(a) and _native(b) and date(2012, 1, 1) <= a.date() <= _FIRST_LISTED_CAPTURE
                and _OBSERVED < b.date() <= date(2027, 12, 3)):
            continue
        counts["complete_dates"] += 1
        seat, state = row[fields["registered_office"]], row[fields["status"]]
        if (not isinstance(seat, str) or sum(c.isalpha() for c in seat) < 2
                or state not in (None, "", "Iscritta", "ISCRITTA")
                or any(_HOLD.search(v) for v in row if isinstance(v, str))):
            continue
        counts["no_note"] += 1
        key = code.lstrip("0")
        if positions[key] != {i} or _codes(row) != {key}:
            continue
        counts["unique_code"] += 1
        # The listed header does not bind a name. Never infer one from position.
        # Compare *every* text cell with application labels for a negative veto.
        if key in veto or any(_key(v) in labels for v in row if isinstance(v, str)):
            counts["listed_overlap"] += 1
            continue
        counts["listed"] += 1
    counts["listed_excluded_rows"] = len(rows) - counts["listed"]
    return counts


def diagnostics(listed: bytes, applicants: bytes) -> dict:
    try:
        entries = _grid(listed, "listed")
        requests = _grid(applicants, "applicant")
        return _screen(entries, requests[0], *_prior(requests))
    except Exception:
        raise ValueError("Rieti private review failed") from None


def review(listed: bytes, applicants: bytes) -> dict:
    metrics = diagnostics(listed, applicants)
    if min(metrics["listed"], metrics["applicant"]) < 10:
        raise ValueError("Rieti private review failed")
    return {k: metrics[k] for k in ("listed", "applicant", "listed_rows", "applicant_rows")}
