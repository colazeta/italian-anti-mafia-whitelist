"""Private diagnostics for Terni's 18 December workbook. No new population is approved."""
from collections import defaultdict
from datetime import datetime, timedelta
from hashlib import sha256
from io import BytesIO
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import openpyxl


SIZE = 68633
DIGEST = "968ea88fe9c5f0e0d011fdb14982d703be2f2075ce21bda1162b33b72f58f494"
_LAST = 794
_PREVIOUS = 383
_EPOCH = datetime(1899, 12, 30)
_DAY = datetime(2026, 12, 18)
_FIRST = datetime(2012, 1, 1)


def _require(ok):
    if not ok:
        raise ValueError()


def _clean(value):
    return "".join(str(value or "").upper().split())


def _text(cell):
    return "".join(item.text or "" for item in cell.iterfind(".//{*}t"))


def _grid(raw, *, earlier=False):
    """Independently check the seven columns against OOXML, including rejected rows."""
    limit = _LAST
    if earlier:
        _require(len(raw) == 68774 and sha256(raw).hexdigest() ==
                 "4f17418efbfb97d0f962118ecd3178804099d7c88f586bc972c39355dfa1ae2a")
        limit = 1000
    stream = BytesIO()
    with ZipFile(BytesIO(raw)) as archive, ZipFile(stream, "w") as clean:
        names = archive.namelist()
        _require(len(names) == len(set(names)) <= 150 and sum(p.file_size for p in archive.infolist()) < 8_000_000)
        _require([n for n in names if re.fullmatch("xl/worksheets/[^/]+[.]xml", n)] == ["xl/worksheets/sheet1.xml"])
        for name in names:
            if re.fullmatch(r"xl/printerSettings/printerSettings[0-9]+[.]bin", name):
                continue
            _require(not name.casefold().endswith(".bin"))
            clean.writestr(name, archive.read(name))
        strings = []
        if "xl/sharedStrings.xml" in names:
            strings = [_text(si) for si in ET.fromstring(archive.read("xl/sharedStrings.xml"))]
        xml = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))

    physical, formulas, markers = {}, set(), set()
    for row in xml.iterfind("{*}sheetData/{*}row"):
        i = int(row.get("r"))
        for cell in row.iterfind("{*}c"):
            col, number = re.fullmatch(r"([A-Z]+)([1-9][0-9]*)", cell.get("r")).groups()
            _require(int(number) == i)
            value = cell.findtext("{*}v")
            if value is None and cell.find("{*}is") is None and cell.find("{*}f") is None:
                continue
            j = openpyxl.utils.column_index_from_string(col)
            _require(1 <= i <= limit and j <= 256)
            markers.add(i)
            if j > 7:
                continue
            coord = (i, j)
            _require(coord not in physical)
            if cell.find("{*}f") is not None:
                formulas.add(coord)
            kind = cell.get("t", "n")
            if kind == "s":
                value = strings[int(value)]
            elif kind == "inlineStr":
                value = _text(cell)
            elif kind == "n" and value:
                value = float(value)
            elif kind == "b":
                value = bool(int(value))
            physical[coord] = value if value != "" else None
    _require(max(markers) == _LAST or earlier and 775 <= max(markers) <= limit)

    rows = {}
    book = openpyxl.load_workbook(BytesIO(stream.getvalue()), read_only=True, keep_links=False, data_only=True)
    try:
        sheet, = book.worksheets
        _require(sheet.sheet_state == "visible" and book.epoch == _EPOCH)
        for i, row in enumerate(sheet.iter_rows(min_row=1, max_row=max(markers), max_col=7, values_only=True), 1):
            for j, value in enumerate(row, 1):
                expected = physical.get((i, j))
                if isinstance(value, datetime):
                    expected = _EPOCH + timedelta(days=expected)
                _require(value == expected or (value == "" and expected is None))
            if i >= 12:
                rows[i] = row
    finally:
        book.close()
    return rows, formulas, physical


def _legacy(rows, physical):
    """Apply the exact prior A/B/date grouping. A formula cache is never a new candidate."""
    found = set()
    for i, (name, seat, _, _, start, _, _) in rows.items():
        if (_clean(name) and _clean(seat) and isinstance(start, datetime)
                and all(physical.get((i, j)) is not None for j in (1, 2))
                and _FIRST.date() <= start.date() <= datetime(2026, 12, 21).date()):
            found.add((_clean(name), _clean(seat), start.date()))
    _require(len(found) == _PREVIOUS)
    return found


def _day(value):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,2}([./-])[0-9]{1,2}\1[0-9]{4}", value):
        try:
            return datetime.strptime(re.sub("[.-]", "/", value), "%d/%m/%Y")
        except ValueError:
            return None
    if isinstance(value, datetime) and value.time() == datetime.min.time():
        return value


def _valid(code):
    if not isinstance(code, str) or not re.fullmatch("[0-9]{11}", code) or code[:7] == "0000000":
        return False
    digits = list(map(int, code))
    return (sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])) % 10 == 0


def _counts(rows, formulas, previous):
    # These are signals for further inspection. An undated pending procedure is
    # never evidence of a first application, its submission date or its outcome.
    dated, pending, literal = set(), set(), set()
    keys, names = defaultdict(set), defaultdict(set)
    formula_rows = {i for i, _ in formulas}
    for i, (name, seat, _, code, start, end, status) in rows.items():
        if _clean(name):
            names[_clean(name)].add(i)
        for digits in re.findall("[0-9]{9,}", re.sub(r"[\W_]", "", str(code))):
            for j in range(max(1, len(digits) - 10)):
                keys[digits[j:j + 11].lstrip("0")].add(i)
        if not all(map(_clean, (name, seat, code))):
            continue
        if start is None and end is None and _clean(status) == "INISTRUTTORIA" and i not in formula_rows:
            pending.add(i)
        elif ((_clean(start) or (i, 5) in formulas) and (_clean(end) or (i, 6) in formulas)
              and "ISCRIZ" not in _clean(start) and "SCADEN" not in _clean(end)):
            dated.add(i)
            if i not in formula_rows and isinstance(start, str) and _day(start):
                literal.add(i)
    extra, reviews = set(), set()
    for i in pending | literal:
        row = rows[i]
        name, seat, _, code, start, end, status = row
        if not _valid(code) or not all(isinstance(s, str) and any(c.isalpha() for c in s) for s in (name, seat)):
            continue
        group = keys[code.lstrip("0")]
        if (group != names[_clean(name)] or group & formula_rows
                or any(rows[j] != row for j in group)):
            continue
        if i in pending:
            reviews.add(code)
            continue
        start, end = _day(start), _day(end)
        if (status is not None or not end or not _FIRST <= start <= _DAY <= end
                or (_clean(name), _clean(seat), start.date()) in previous):
            continue
        try:
            if end == start.replace(year=start.year + 1):
                extra.add(code)
        except ValueError:
            continue
    return dict(listed=len(previous), listed_rows=len(dated), applicant_rows=len(pending),
                review_distinct=len(reviews), extra_listing_candidates=len(extra),
                text_listing_rows=len(literal), formula_rows=len(dated & formula_rows))


def diagnostics(raw: bytes) -> dict:
    """Return only closed integer aggregates. No applicant group is released."""
    try:
        _require(type(raw) is bytes and len(raw) == SIZE and sha256(raw).hexdigest() == DIGEST)
        rows, formulas, physical = _grid(raw)
        return _counts(rows, formulas, _legacy(rows, physical))
    except Exception:
        raise ValueError("Terni private review failed") from None
