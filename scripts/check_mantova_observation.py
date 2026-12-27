"""Private replay of one Mantova workbook. Only the verified count may leave this process."""
from collections import Counter
from datetime import datetime, timedelta
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import openpyxl

URL = "https://prefettura.interno.gov.it/sites/default/files/53/2026-11/wl-mn_agg-30-ottobre-2026.xlsx"
DIGEST = "a4ec20ad71160805c705adaa8d7eeee849d90df83c58cc37cb365f7a7c555826"
SIZE = 107129
OBSERVED = "2026-12-26"
_COLUMNS = "BMNOPQR"
_HEADER = ("ragione sociale", "sede legale", "n o t e", "codice fiscale - partita iva",
           "data di iscrizione", "data di scadenza", "istruttoria in corso")
_LAST = 773
_DATE_FORMAT = "[$-410]dd/mm/yyyy"


def _text(element):
    return "".join(node.text or "" for node in element.iterfind(".//{*}t"))


def _xml_rows(raw):
    """Decode actual cell types, shared strings, formats and serial days without openpyxl."""
    with ZipFile(BytesIO(raw)) as archive:
        if len(set(archive.namelist())) != len(archive.namelist()) or sum(
                part.file_size for part in archive.infolist()) > 2_000_000:
            raise ValueError()
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        sheet, = workbook.findall(".//{*}sheet")
        props = workbook.find("{*}workbookPr")
        if (sheet.get("state", "visible") != "visible" or
                (props is not None and props.get("date1904", "0") not in ("0", "false"))):
            raise ValueError()
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            strings = [_text(si) for si in ET.fromstring(archive.read("xl/sharedStrings.xml"))]
        styles = ET.fromstring(archive.read("xl/styles.xml"))
        formats = {item.get("numFmtId") for item in styles.findall("{*}numFmts/{*}numFmt")
                   if item.get("formatCode") == _DATE_FORMAT}
        date_styles = {str(i) for i, item in enumerate(styles.find("{*}cellXfs"))
                       if item.get("numFmtId") in formats}
        xml = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))

    rows = {}
    for row in xml.iterfind("{*}sheetData/{*}row"):
        i = int(row.get("r"))
        if i < 16:
            continue
        if i in rows or row.get("hidden", "0") not in ("0", "false"):
            raise ValueError()
        fields = {}
        for cell in row.iterfind("{*}c"):
            col, number = re.fullmatch(r"([A-Z]+)([1-9][0-9]*)", cell.get("r")).groups()
            if int(number) != i or col in fields:
                raise ValueError()
            if len(col) != 1 or col not in _COLUMNS:
                continue
            value = cell.findtext("{*}v")
            kind = cell.get("t", "n")
            formula = cell.find("{*}f")
            if formula is not None:
                if col != "Q" or not formula.text:
                    raise ValueError()
                value = "=" + formula.text  # Never read a cached result as an empty cell.
            elif kind == "s":
                value = strings[int(value)]
            elif kind == "inlineStr":
                value = _text(cell.find("{*}is"))
            elif kind != "n":
                raise ValueError()
            elif value is not None:
                value = int(value)
                if col in "PQR" and cell.get("s") in date_styles and value > 60:
                    value = datetime(1899, 12, 30) + timedelta(days=value)
                elif col != "O":
                    raise ValueError()
            fields[col] = value
        if any(value is not None for value in fields.values()):
            rows[i] = tuple(fields.get(col) for col in _COLUMNS)
    return rows


def _library_rows(raw):
    book = openpyxl.load_workbook(BytesIO(raw), read_only=True, keep_links=False, data_only=False)
    try:
        sheet, = book.worksheets
        if sheet.sheet_state != "visible" or book.epoch != datetime(1899, 12, 30):
            raise ValueError()
        rows = {}
        for i, cells in enumerate(sheet.iter_rows(min_row=16, max_row=_LAST, max_col=18), 16):
            row = tuple(cells[ord(col) - 65].value for col in _COLUMNS)
            if any(value is not None for value in row):
                rows[i] = row
        return rows
    finally:
        book.close()


def _collision_key(value):
    # A shorter numeric cell may have lost leading zeroes. It can block another
    # row but can never supply an identifier or be padded into the selection.
    token = "".join(str(value).split())
    if re.fullmatch(r"[0-9]{1,11}", token):
        return token.lstrip("0") or "0"


def _name(value):
    return re.sub(r"[\W_]", "", value.casefold()) if isinstance(value, str) else ""


def _select(rows):
    if (set(rows) != set(range(16, _LAST + 1))
            or tuple(" ".join(v.casefold().split()) for v in rows[16]) != _HEADER):
        raise ValueError()
    keys = Counter(_collision_key(row[3]) for row in rows.values())
    names = Counter(_name(row[0]) for row in rows.values())
    selected = {}
    for i, (name, seat, note, key, listed, expiry, review) in rows.items():
        if (not _name(name) or names[_name(name)] != 1 or not _name(seat)
                or not isinstance(note, str) or note.strip().casefold() != "nuova iscrizione"
                or not isinstance(key, str) or not re.fullmatch(r"[0-9]{11}", key)
                or keys[_collision_key(key)] != 1 or listed is not None or expiry is not None
                or type(review) is not datetime or not datetime(2012, 1, 1) <= review <= datetime.fromisoformat(OBSERVED)
                or review.time() != datetime.min.time()):
            continue
        selected[i] = (name, seat, key, review)
    return selected


def verify(path, expected):
    """Require the pinned bytes and exact table agreement, including rows outside the selection."""
    try:
        if type(expected) is not int or expected < 10:
            raise ValueError()
        with Path(path).open("rb") as source:
            raw = source.read(SIZE + 1)
        if len(raw) != SIZE or sha256(raw).hexdigest() != DIGEST:
            raise ValueError()
        xml, library = _xml_rows(raw), _library_rows(raw)
        selected = _select(xml)
        if xml != library or selected != _select(library) or len(selected) != expected:
            raise ValueError()
        return len(selected)
    except Exception:
        raise ValueError("Mantova aggregate verification failed") from None
