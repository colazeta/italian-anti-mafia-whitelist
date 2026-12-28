"""Private replay of Novara's paired XLSX originals from the 26 December check."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from hashlib import sha256
from io import BytesIO
import re
from unicodedata import normalize
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import openpyxl

import check_first_observations as previous
from white_list_archive.acquisition import new_authority_archive_probe as probe


PINS = {
    "listed": ("db8376d3a4fc4994e77f1f6261b482753eba7d2325b66513df6b04e0cd09c6e4", 37064),
    "applicant": ("7374d30bc6d5b7391bc19782b1c0890cfd9cd5a26176bda4739b335b04709edc", 32503),
}
# Separate exact current XLSX captures from robot-state 82bd96a6e05a731057e0704d8095c5672abf5c04.
CURRENT_PINS = {
    "listed": ("d3b2decb03a5ee578b380fed33dcea7820250669525557ff36ac17c2b92c260f", 36976),
    "applicant": ("34b7996473522dfddc9b7f5008a0817347720abe4c3ac6b24113f5dcbf351a92", 32566),
}
# Protected sparse-grid census, run 51869948818. Bounds refer to encoded cells.
_HEIGHT = {"listed": 380, "applicant": 246}
_SHAPE = {"listed": (20, 20, 340), "applicant": (0, 0, 246)}
_APPROVED = 244
_START = date(2012, 1, 1)
_EPOCH = datetime(1899, 12, 30)
_LISTING = ("name", "address", "identifier", "listing_date", "expiry_date")
_APPLICATION = ("name", "address", "identifier", "application_date", "status")


def _check(ok):
    if not ok:
        raise ValueError()


def _text(cell):
    return "".join(node.text or "" for node in cell.iterfind(".//{*}t"))


def _visible(element):
    return element.get("hidden", "0") in ("0", "false")


def _grid(raw, role, *, current=False):
    """Check all coordinates, independently read XML, never expand formatted tails."""
    if current:
        _check(type(raw) is bytes and (sha256(raw).hexdigest(), len(raw)) == CURRENT_PINS[role])
    stream, height = BytesIO(), None if current else _HEIGHT[role]
    paths = [f"xl/worksheets/sheet{i}.xml" for i in range(1, 4)]
    with ZipFile(BytesIO(raw)) as archive, ZipFile(stream, "w") as clean:
        names = archive.namelist()
        _check(len(names) == len(set(names)) <= 150 and sum(p.file_size for p in archive.infolist()) < 8_000_000)
        _check(sorted(k for k in names if re.fullmatch("xl/worksheets/[^/]+[.]xml", k)) == paths)
        for name in names:
            if re.fullmatch("xl/printerSettings/printerSettings[0-9]+[.]bin", name):
                continue
            _check(not name.lower().endswith(".bin") and not name.startswith("xl/externalLinks/"))
            clean.writestr(name, archive.read(name))
        strings = []
        if "xl/sharedStrings.xml" in names:
            strings = [_text(si) for si in ET.fromstring(archive.read("xl/sharedStrings.xml"))]
        for path in paths[1:]:
            spare = ET.fromstring(archive.read(path))
            _check(all(spare.find(".//{*}" + tag) is None for tag in ("is", "v", "f")))
        xml = ET.fromstring(archive.read(paths[0]))

    if current:
        # Keep the original strict complete-cell cross-reader contract. The
        # new exact workbook shape is derived from its encoded bounded rows,
        # not guessed from the previous edition or from formatted Excel tails.
        row_ids = [int(r.get("r")) for r in xml.iterfind("{*}sheetData/{*}row")]
        _check(0 < len(row_ids) <= 600 and len(row_ids) == len(set(row_ids)))
        height = max(row_ids)
        _check(1 <= height <= 600 and set(row_ids) == set(range(1, height + 1)))
    _check(all(_visible(c) and float(c.get("width", "1")) > 0 for c in xml.iterfind(".//{*}col")
               if int(c.get("min")) <= 7))
    masked, formulas, physical = set(), set(), {}
    for merged in xml.iterfind(".//{*}mergeCell"):
        x, y, _, bottom = openpyxl.utils.range_boundaries(merged.get("ref"))
        if x <= 7:
            masked.update(range(y, min(height, bottom) + 1))
    for row in xml.iterfind("{*}sheetData/{*}row"):
        i = int(row.get("r"))
        _check(1 <= i <= height)
        if not _visible(row) or float(row.get("ht", "1")) <= 0:
            masked.add(i)
        for cell in row.iterfind("{*}c"):
            col, number = re.fullmatch(r"([A-G])([1-9][0-9]*)", cell.get("r")).groups()
            position = (i, ord(col) - 65)
            _check(int(number) == i and position not in physical)
            tag, value = cell.get("t", "n"), cell.findtext("{*}v")
            if cell.find("{*}f") is not None:
                formulas.add(i)
            if tag == "s":
                value = strings[int(value)]
            elif tag == "inlineStr":
                value = _text(cell)
            elif tag == "n" and value:
                value = float(value)
            elif tag == "b":
                value = bool(int(value))
            elif tag == "d":
                value = datetime.fromisoformat(value)
            physical[position] = None if value == "" else value
    _check(len(physical) == height * 7 == len(list(xml.iterfind(".//{*}c"))))
    book = openpyxl.load_workbook(BytesIO(stream.getvalue()), read_only=True, keep_links=False, data_only=True)
    try:
        _check(book.epoch == _EPOCH and [s._worksheet_path for s in book.worksheets] == paths)
        tab = book.worksheets[0]
        _check(tab.sheet_state == "visible")
        rows = list(tab.iter_rows(min_row=1, max_row=height, max_col=7, values_only=True))
        _check(len(rows) == height)
        for i, row in enumerate(rows, 1):
            for j, value in enumerate(row):
                expected = physical[i, j]
                if isinstance(value, datetime) and isinstance(expected, float):
                    _check(expected >= 61)
                    expected = _EPOCH + timedelta(days=expected)
                _check(expected == value or (expected is None and value == ""))
    finally:
        book.close()
    shape = Counter(min(2, sum(probe.cell_shape(v) != "blank" for v in row)) for row in rows)
    if not current:
        _check(tuple(shape[i] for i in range(3)) == _SHAPE[role])
    else:
        _check(sum(shape.values()) == height)
    return rows, masked, formulas, stream.getvalue()


def _header(row, fields):
    positions = probe._header_role_columns(row)
    if set(positions) != set(fields):
        return None
    _check(all(len(cols) == 1 for cols in positions.values()))
    result = tuple(positions[field][0] for field in fields)
    _check(len(set(result)) == len(fields))
    subtype = probe.header_subtype_columns(row)
    _check(subtype.get("registered_office") == [result[1]] and subtype.get("combined_identifier") == [result[2]])
    return result


def _key(value):
    return re.sub(r"[\W_]", "", normalize("NFKC", str(value or "")).casefold())


def _ids(value):
    return {digits[i:i + 11].lstrip("0") for digits in re.findall("[0-9]{9,}", _key(value))
            for i in range(max(1, len(digits) - 10))}


def _valid(code):
    if not isinstance(code, str) or not re.fullmatch("[0-9]{11}", code) or code[:7] == "0000000":
        return False
    digits = list(map(int, code))
    return (sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])) % 10 == 0


def _date(value):
    if type(value) is datetime and value.time() == datetime.min.time():
        return value.date()
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,2}([./-])[0-9]{1,2}\1[0-9]{4}", value):
        try:
            return datetime.strptime(re.sub("[.-]", "/", value), "%d/%m/%Y").date()
        except ValueError:
            return None


def _prior(applications, clean):
    fields = _header(applications[0], _APPLICATION)
    _check(fields and fields[:2] == (0, 1) and fields[3] == 5)
    _check(not any(_header(row, _APPLICATION) for row in applications[1:]))
    old = {(previous.clean(r[0]), previous.clean(r[1]), when.date())
           for r, when in previous.sheet_rows(BytesIO(clean), 1, 1, 5)
           if _START <= when.date() <= date(2026, 12, 21)}
    new = {(previous.clean(row[0]), previous.clean(row[1]), row[5].date()) for row in applications[1:]
           if previous.clean(row[0]) and previous.clean(row[1]) and isinstance(row[5], datetime)
           and _START <= row[5].date() <= date(2026, 12, 21)}
    _check(old == new and len(old) == _APPROVED)
    return len(old)


def _screen(rows, masked, formulas, applications, prior, *, fiscal=None):
    positions, names = defaultdict(set), defaultdict(set)
    veto, labels = set(), set()
    for row in applications:
        labels.add(_key(row[0]))
        for value in row:
            veto.update(_ids(value))
    for i, row in enumerate(rows, 1):
        for value in row:
            for key in _ids(value):
                positions[key].add(i)
    counts = dict(listed_rows=len(rows), applicant_rows=len(applications), applicant=prior,
                  formulas=len(formulas), sections=0, valid_code=0, complete_dates=0, named=0, no_note=0)
    eligible = defaultdict(list)
    mapping = None
    for i, row in enumerate(rows, 1):
        header = _header(row, _LISTING)
        if header is not None:
            _check(i not in masked | formulas and mapping in (None, header))
            counts["sections"] += 1
            mapping = header
            continue
        if not mapping:
            _check(sum(probe.cell_shape(v) != "blank" for v in row) < 2)
            continue
        name, seat, code, listed, expiry = (row[j] for j in mapping)
        names[_key(name)].add(i)
        if i in masked or i in formulas or not _valid(code):
            continue
        counts["valid_code"] += 1
        start, end = _date(listed), _date(expiry)
        if not start or not end or not _START <= start <= date(2026, 12, 14) or not date(2026, 12, 26) <= end <= date(2028, 12, 14):
            continue
        counts["complete_dates"] += 1
        if not all(isinstance(s, str) and sum(c.isalpha() for c in s) >= 2 for s in (name, seat)):
            continue
        counts["named"] += 1
        if any(probe.cell_shape(value) != "blank" for j, value in enumerate(row) if j not in mapping):
            continue
        counts["no_note"] += 1
        key = code.lstrip("0")
        if key in veto or _key(name) in labels:
            continue
        eligible[key].append((i, counts["sections"], row))
    _check(counts["sections"] == 10)
    selected = accepted = 0
    for key, group in eligible.items():
        covered = {i for i, _, _ in group}
        if (len({section for _, section, _ in group}) != len(group)
                or len({row for _, _, row in group}) != 1
                or covered != positions[key] or names[_key(group[0][2][mapping[0]])] != covered):
            continue
        if fiscal is not None:
            fiscal.append((group[0][2][mapping[0]], group[0][2][mapping[2]]))
        selected += 1
        accepted += len(group)
    counts.update(listed=selected, listed_repetitions=accepted-selected, listed_excluded_rows=len(rows)-accepted)
    return counts


def diagnostics(listed: bytes, applicants: bytes) -> dict:
    try:
        for role, raw in (("listed", listed), ("applicant", applicants)):
            _check(type(raw) is bytes and (sha256(raw).hexdigest(), len(raw)) == PINS[role])
        rows, masked, formulas, _ = _grid(listed, "listed")
        requests, hidden, cached, clean = _grid(applicants, "applicant")
        _check(1 not in hidden | cached)
        return _screen(rows, masked, formulas, requests, _prior(requests, clean))
    except Exception:
        raise ValueError("Novara private review failed") from None


def review(listed: bytes, applicants: bytes) -> dict:
    values = diagnostics(listed, applicants)
    if values["listed"] < 10:
        raise ValueError("Novara private review failed")
    return {k: values[k] for k in ("listed", "applicant", "listed_rows", "applicant_rows")}
