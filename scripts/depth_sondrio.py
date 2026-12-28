"""Private reconciliation of Sondrio's separate applicant and listed views, 26 December 2026."""
from collections import defaultdict
from datetime import date, datetime
from io import BytesIO
import re
from zipfile import ZipFile

import review_sondrio as applications


OBSERVED = date(2026, 12, 26)
_TITLE = "ELENCO DITTE ISCRITTE ALLA WHITE LIST DELLA PREFETTURA DI SONDRIO"
_HEADERS = ["Sede legale", "Codice fiscale/partita iva", "Data richiesta iscrizione/rinnovo",
            "Data scadenza", "Settore di attività", "Note"]
_require = applications._require
_space = applications._space
_token = applications._token


def _listed(raw):
    from lxml import html

    _require(type(raw) is bytes and 0 < len(raw) <= 1024 * 1024)
    source = raw.decode("utf-8-sig")
    reader = applications._Cells()
    reader.feed(source)
    reader.close()
    root = html.document_fromstring(source, parser=html.HTMLParser(no_network=True, recover=False))
    _require(not root.xpath("//style | //script | //link | //*[@hidden]"))
    body, = root.xpath("//body")
    table, = body
    _require(table.tag == "table" and not body.attrib and not root.attrib)
    _require(not any(t.strip() for t in root.xpath("//body//text()[not(parent::td)]")))
    _require(set(table.attrib) <= {"border", "cellspacing", "cellpadding"})
    grid = []
    for row in table:
        _require(row.tag == "tr" and len(row) == 40 and set(row.attrib) <= {"style"}
                 and row.get("style", "") in applications._STYLES)
        _require(all(c.tag == "td" and not c.attrib and not len(c) for c in row))
        grid.append([(c.text or "").strip() for c in row])
    _require(grid == reader.rows and 11 <= len(grid) <= 1001)
    first = grid[0]
    _require(not first[0] and not any(first[8:]) and first[2:8] == _HEADERS)
    banner = _space(first[1])
    _require(_TITLE in banner and banner.endswith("Ragione sociale"))
    return grid


def _date(value):
    _require(re.fullmatch(r"[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}", value))
    return datetime.strptime(value, "%d/%m/%Y")


def _verified(row):
    name, seat, key, request, expiry, activity = row[1:7]
    if (row[0] or any(row[7:]) or not all(any(c.isalpha() for c in s) for s in (name, seat))
            or not re.fullmatch(r"[0-9]{11}", key) or key[:7] == "0000000"
            or not activity.startswith("Sez.")):
        return None
    numbers = list(map(int, key))
    if (sum(numbers[::2]) + sum(2 * n - (9 if n >= 5 else 0) for n in numbers[1::2])) % 10:
        return None
    parts = [s.strip() for s in activity[4:].split("-")]
    if len(set(parts)) != len(parts) or not set(parts) <= set(applications._SECTIONS):
        return None
    try:
        submitted, expires = _date(request).date(), _date(expiry).date()
    except ValueError:
        return None
    # The first date reports a request or renewal, never the date of listing.
    if not date(2012, 1, 1) <= submitted <= OBSERVED < expires <= date(2027, 12, 26):
        return None
    return (_space(name), _space(seat), submitted, expires), parts


def _review(a, rows, *, fiscal=None):
    # Every physical row can veto a candidate, even an unparseable or annotated row.
    # Neither name similarity nor a shortened code is sufficient for a positive match.
    names = "\n".join(_token(r[1]) for r in a + rows)
    codes = "\n".join(_token(r[4]) for r in a) + "\n" + "\n".join(_token(r[3]) for r in rows)
    approved = [(r[1], r[4]) for r in a if applications._eligible(r) and applications._once(names, _token(r[1]))
                and applications._once(codes, r[4].lstrip("0"))]
    applicant = len(approved)
    if fiscal is not None:
        fiscal["applicant"].extend(approved)
    groups = defaultdict(list)
    for row in rows:
        groups[row[3]].append(row)
    listed = agree = 0
    for key, group in groups.items():
        parsed = [_verified(row) for row in group]
        if not all(parsed) or len({value[0] for value in parsed}) != 1:
            continue
        sections = [section for _, parts in parsed for section in parts]
        if (len(sections) != len(set(sections))
                or names.count(_token(group[0][1])) != len(group)
                or codes.count(key.lstrip("0")) != len(group)):
            continue
        if fiscal is not None:
            fiscal["listed"].append((group[0][1], key))
        listed += 1
        agree += len(group)
    _require(min(listed, applicant) >= 10)
    return dict(listed=listed, applicant=applicant, listed_rows=len(rows),
                applicant_rows=len(a), listed_agree_rows=agree)


def review(first: list[bytes], second: list[bytes]) -> dict:
    """Input order is applicants then listed in each of two archived passes."""
    try:
        a, b = first
        c, d = second
        _require(all(type(v) is bytes for v in (a, b, c, d)) and a == c and b == d)
        return _review(applications._read(a)[1:], _listed(b)[1:])
    except Exception:
        raise ValueError("Sondrio combined review failed") from None


def verify_listed_workbook(payload: bytes, html: bytes) -> int:
    """Compare every cell of the corroborating export. Return the number of untyped expiries."""
    try:
        from lxml import etree
        from openpyxl import load_workbook

        grid = _listed(html)
        _require(0 < len(payload) <= 1024 * 1024)
        with ZipFile(BytesIO(payload)) as archive:
            _require(len(archive.namelist()) == len(set(archive.namelist())) <= 64)
            _require(sum(item.file_size for item in archive.infolist()) <= 4 * 1024 * 1024)
            sheets = [p for p in archive.namelist() if re.fullmatch(r"xl/worksheets/[^/]+\.xml", p)]
            _require(sheets == ["xl/worksheets/sheet1.xml"])
            source = etree.fromstring(archive.read(sheets[0]), parser=etree.XMLParser(
                no_network=True, resolve_entities=False))
            _require(not list(source.iter("{*}f")))
            _require({m.get("ref") for m in source.iter("{*}mergeCell")}
                     == {f"B{i}:H{i}" for i in range(1, 7)})
        book = load_workbook(BytesIO(payload), keep_links=False)
        sheet, = book.worksheets
        _require(len(book.sheetnames) == 1 and sheet.sheet_state == "visible"
                 and not sheet.auto_filter.ref and not sheet.tables and not sheet.sheet_format.zeroHeight
                 and not any(d.hidden for d in sheet.row_dimensions.values())
                 and not any(d.hidden for d in sheet.column_dimensions.values())
                 and len(grid) + 6 <= sheet.max_row <= 1500 and sheet.max_column == 40)
        _require(all(c.data_type in ("s", "d") and c.number_format in ("General", "@", "D/M/YYYY",
                     "dd/mm/yyyy", "d/m/yyyy", "yyyy-mm-dd h:mm:ss")
                     for row in sheet for c in row if c.value is not None))
        rows = [list(r) for r in sheet.values]
        _require(all(r[1] and all(v is None for v in r[:1] + r[2:]) for r in rows[:6]))
        _require(all(v is None for row in rows[len(grid) + 6:] for v in row))
        rows[6][1] = " ".join(r[1] for r in rows[:7])
        untyped = 0
        for i, (row, cells) in enumerate(zip(rows[6:6 + len(grid)], grid, strict=True)):
            if i:
                for column in (4, 5):
                    if column == 5 and not cells[5] and isinstance(row[5], str):
                        # GViz omits text values in the date column. These rows and
                        # every occurrence of their keys are excluded from the count.
                        _require(_verified(cells) is None)
                        row[5] = None
                        untyped += 1
                    else:
                        _require(row[column] == _date(cells[column]))
                        row[column] = cells[column]
            _require(list(map(_space, row)) == list(map(_space, cells)))
        return untyped
    except Exception:
        raise ValueError("Sondrio listed workbook comparison failed") from None
