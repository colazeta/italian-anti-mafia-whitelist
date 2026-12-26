"""Private review of the Sondrio applicant view observed on 26 December 2026."""
from datetime import date, datetime
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
import re
import unicodedata
from zipfile import ZipFile


_TITLE = "ELENCO IMPRESE RICHIEDENTI ACCESSO WHITE LIST PREFETTURA SONDRIO"
_HEADERS = ["Sede legale", "Sede secondaria con rappresentanza stabile in Italia",
            "codice fiscale/partita iva", "data presentazione istanza", "Settore di attività", "Note"]
_SECTIONS = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X")
_STYLES = ("", "background-color: #f0f0f0", "background-color: #ffffff",
           "font-weight: bold; background-color: #aaa;")


def _require(ok):
    if not ok:
        raise ValueError()


def _space(value):
    return "" if value is None else " ".join(value.split())


class _Cells(HTMLParser):
    """Match literal cell boundaries and values, including all blank columns."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.value = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        if tag == "td":
            _require(self.value is None)
            self.value = []

    def handle_data(self, data):
        if self.value is not None:
            self.value.append(data)

    def handle_endtag(self, tag):
        if tag == "td":
            self.rows[-1].append("".join(self.value).strip())
            self.value = None


def _read(raw):
    from lxml import html

    _require(0 < len(raw) <= 1024 * 1024)
    source = raw.decode("utf-8-sig")
    reader = _Cells()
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
        _require(row.tag == "tr" and len(row) == 30 and set(row.attrib) <= {"style"}
                 and row.get("style", "") in _STYLES)
        _require(all(c.tag == "td" and not c.attrib and not len(c) for c in row))
        cells = [(c.text or "").strip() for c in row]
        _require(not cells[0] and not any(cells[8:]))
        grid.append(cells)
    _require(grid == reader.rows and 11 <= len(grid) <= 1001)
    banner = _space(grid[0][1])
    _require(_TITLE in banner and banner.endswith("Ragione sociale") and grid[0][2:8] == _HEADERS)
    return grid


def _token(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if c.isalnum())


def _eligible(row):
    name, seat, other, key, day, sector, notes = row[1:8]
    if (other or notes or not all(any(c.isalpha() for c in value) for value in (name, seat))
            or not re.fullmatch(r"[0-9]{11}", key) or key == "0" * 11
            or not re.fullmatch(r"[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}", day)
            or not sector.startswith("Sez. ")):
        return False
    parts = [s.strip() for s in sector[5:].split("-")]
    if len(set(parts)) != len(parts) or not set(parts) <= set(_SECTIONS):
        return False
    numbers = list(map(int, key))
    if (sum(numbers[::2]) + sum(2 * n - (9 if n >= 5 else 0) for n in numbers[1::2])) % 10:
        return False
    try:
        return date(2012, 1, 1) <= datetime.strptime(day, "%d/%m/%Y").date() <= date(2026, 12, 26)
    except ValueError:
        return False


def _once(stream, token):
    return stream.find(token) >= 0 and stream.find(token) == stream.rfind(token)


def review(payloads: list[bytes]) -> dict:
    """Compare two applicant captures and return only the document fingerprint and totals."""
    try:
        first, second = payloads
        _require(first == second)
        _, *rows = _read(first)
        # Index every row, including incomplete rows and mixed personal/business identifiers.
        names = "\n".join(_token(r[1]) for r in rows)
        keys = "\n".join(_token(r[4]) for r in rows)
        count = sum(1 for r in rows if _eligible(r) and _once(names, _token(r[1]))
                    and _once(keys, r[4].lstrip("0")))
        _require(count >= 10)
        return {"rows": len(rows), "count": count, "sha256": sha256(first).hexdigest()}
    except Exception:
        raise ValueError("Sondrio applicant review failed") from None


def verify_workbook(payload: bytes, html: bytes) -> None:
    """Additional offline check of an original XLSX export against the complete HTML view."""
    try:
        from openpyxl import load_workbook
        from lxml import etree

        grid = _read(html)
        _require(0 < len(payload) <= 1024 * 1024)
        with ZipFile(BytesIO(payload)) as archive:
            _require(len(archive.namelist()) == len(set(archive.namelist())) <= 64)
            _require(sum(item.file_size for item in archive.infolist()) <= 4 * 1024 * 1024)
            sheets = [p for p in archive.namelist() if re.fullmatch(r"xl/worksheets/[^/]+\.xml", p)]
            _require(sheets == ["xl/worksheets/sheet1.xml"])
            source = etree.fromstring(archive.read(sheets[0]), parser=etree.XMLParser(
                no_network=True, resolve_entities=False))
            _require({m.get("ref") for m in source.iter("{*}mergeCell")}
                     == {f"B{i}:H{i}" for i in range(2, 9)})
        book = load_workbook(BytesIO(payload), keep_links=False)
        sheet, = book.worksheets
        _require(len(book.sheetnames) == 1 and sheet.sheet_state == "visible"
                 and not sheet.auto_filter.ref and not sheet.tables and not sheet.sheet_format.zeroHeight
                 and not any(d.hidden for d in sheet.row_dimensions.values())
                 and not any(d.hidden for d in sheet.column_dimensions.values())
                 and sheet.max_row == len(grid) + 8 and sheet.max_column == 30)
        _require(not any(c.data_type in ("f", "e") for row in sheet for c in row))
        rows = [list(row) for row in sheet.values]
        _require(all(v is None for v in rows[0]))
        _require(all(r[1] and all(v is None for v in r[:1] + r[2:]) for r in rows[1:8]))
        rows[8][1] = " ".join(r[1] for r in rows[1:9])
        for i, (row, cells) in enumerate(zip(rows[8:], grid, strict=True)):
            if i:
                _require(isinstance(row[5], datetime) and row[5] == datetime.strptime(cells[5], "%d/%m/%Y"))
                row[5] = cells[5]
            _require(list(map(_space, row)) == list(map(_space, cells)))
    except Exception:
        raise ValueError("Sondrio workbook comparison failed") from None
