"""Private paired reading of Mantova's joint October worksheet, observed 26 December."""
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import re
import unicodedata
from xml.etree import ElementTree
from zipfile import ZipFile

from openpyxl.utils.cell import range_boundaries

import check_mantova_observation as base


_OBSERVED = datetime.fromisoformat(base.OBSERVED)
_FIRST = datetime(2012, 1, 1)
_LIMIT = datetime(2027, 12, 26)
_FORMULAS = 104
_NEW = 72
_APPROVED = 44


def _require(ok):
    if not ok:
        raise ValueError()


def _layout(raw):
    """Check physical visibility and absence of ambiguous spans in reviewed cells."""
    with ZipFile(BytesIO(raw)) as archive:
        sheets = [p for p in archive.namelist() if re.fullmatch(r"xl/worksheets/[^/]+\.xml", p)]
        _require(sheets == ["xl/worksheets/sheet1.xml"])
        xml = ElementTree.fromstring(archive.read(sheets[0]))
        styles = ElementTree.fromstring(archive.read("xl/styles.xml"))
    suppressed = {x.get("numFmtId") for x in styles.findall("{*}numFmts/{*}numFmt")
                  if ";;;" in x.get("formatCode", "")}
    masked = {str(i) for i, x in enumerate(styles.find("{*}cellXfs"))
              if x.get("numFmtId") in suppressed}
    columns = {ord(c) - 64 for c in base._COLUMNS}

    def overlap(lo, hi):
        return any(int(lo) <= c <= int(hi) for c in columns)

    issues = 0
    for col in xml.iterfind(".//{*}col"):
        if overlap(col.get("min"), col.get("max")):
            issues += col.get("hidden", "0") not in ("0", "false") or float(col.get("width", "1")) <= 0
    for merge in xml.iterfind(".//{*}mergeCell"):
        left, top, right, bottom = range_boundaries(merge.get("ref"))
        issues += bottom >= 16 and top <= base._LAST and overlap(left, right)
    issues += len(list(xml.iterfind(".//{*}filterColumn")))
    issues += sum(d.get("zeroHeight", "0") not in ("0", "false") for d in xml.iterfind(".//{*}sheetFormatPr"))
    formulas = set()
    for row in xml.iterfind("{*}sheetData/{*}row"):
        i = int(row.get("r"))
        if i >= 16:
            issues += float(row.get("ht", "1")) <= 0
        for cell in row.iterfind("{*}c"):
            coordinate = cell.get("r")
            if i >= 16 and coordinate in {c + str(i) for c in base._COLUMNS}:
                issues += cell.get("s", "0") in masked
            if cell.find("{*}f") is not None:
                _require(17 <= i <= base._LAST and coordinate == f"Q{i}" and i not in formulas)
                formulas.add(i)
    _require(len(formulas) == len(list(xml.iterfind(".//{*}f"))) == _FORMULAS)
    return issues, formulas


def _token(value):
    return "".join(c for c in unicodedata.normalize("NFKD", str(value).casefold()) if c.isalnum())


def _key(value):
    # No numeric reformatting, zero-padding, spaces or mixed identifiers.
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{11}", value) or value[:7] == "0000000":
        return False
    digits = list(map(int, value))
    return (sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])) % 10 == 0


def _native(v):
    return type(v) is datetime and v.time() == datetime.min.time()


def _select(rows, formulas):
    applicants = base._select(rows)
    names = "\n".join(_token(r[0]) for i, r in rows.items() if i > 16)
    codes = "\n".join(_token(r[3]) for i, r in rows.items() if i > 16)
    listed, new = set(), set()
    stats = dict(listed_rows=0, no_review=0, no_note=0, complete_dates=0,
                 exact_code=0, valid_code=0, unique_code=0, named=0)
    for i, (name, seat, note, key, start, end, review) in rows.items():
        if i == 16:
            continue
        if start is None and end is None:
            if isinstance(note, str) and note.strip().casefold() == "nuova iscrizione" and _native(review):
                new.add(i)
            continue
        # A nonempty listing or expiry field identifies a row to check, never
        # an automatic listing. Keep Q formulas as formulas even if cached.
        stats["listed_rows"] += 1
        if i in formulas or review is not None:
            continue
        stats["no_review"] += 1
        if note is not None:
            continue
        stats["no_note"] += 1
        if not (_native(start) and _native(end) and _FIRST <= start <= _OBSERVED < end <= _LIMIT):
            continue
        stats["complete_dates"] += 1
        if not isinstance(key, str) or not re.fullmatch(r"[0-9]{11}", key):
            continue
        stats["exact_code"] += 1
        if not _key(key):
            continue
        stats["valid_code"] += 1
        # Shorter numeric and mixed cells can veto a candidate across either role.
        if codes.count(key.lstrip("0")) != 1:
            continue
        stats["unique_code"] += 1
        if not all(isinstance(s, str) and any(c.isalpha() for c in s) for s in (name, seat)):
            continue
        stats["named"] += 1
        if names.count(_token(name)) == 1:
            listed.add(i)
    _require(set(applicants) <= new and not listed.intersection(new))
    stats.update(listed=len(listed), applicant=len(applicants), applicant_rows=len(new),
                 formulas=len(formulas), combined_rows=len(rows) - 1,
                 unassigned_rows=len(rows) - 1 - len(new) - stats["listed_rows"])
    return stats, listed, applicants


def diagnostics(raw: bytes) -> dict:
    """Private, integer-only checks. These stages are not approved observations."""
    try:
        _require(type(raw) is bytes and len(raw) == base.SIZE and sha256(raw).hexdigest() == base.DIGEST)
        xml, library = base._xml_rows(raw), base._library_rows(raw)
        _require(xml == library)
        issues, formulas = _layout(raw)
        left = _select(xml, formulas)
        _require(left == _select(library, formulas))
        return dict(left[0], layout_issues=issues)
    except Exception:
        raise ValueError("Mantova private review failed") from None


def review(raw: bytes) -> dict:
    """Reproduce the existing applicant count before accepting a separate listed count."""
    stats = diagnostics(raw)
    if (stats["layout_issues"] or stats["applicant_rows"] != _NEW or stats["applicant"] != _APPROVED
            or min(stats["listed"], stats["applicant"]) < 10):
        raise ValueError("Mantova private review failed")
    return {k: stats[k] for k in ("listed", "applicant", "listed_rows", "applicant_rows")}
