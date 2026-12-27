"""Private replay of Siena's unchanged PDF and the independently read DOC table.

The 18 Word row markers include structural rows. Report an application group
only when the whole table, every identity and the cross-document veto agree.
No individual value or application status may leave this process.
"""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
import re
import shutil
from struct import unpack_from
import subprocess
from tempfile import TemporaryDirectory
from unicodedata import normalize
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import check_siena_observation as baseline
from white_list_archive.acquisition import rovigo_intake as word
from white_list_archive.acquisition import siena_presence_audit as audit
from white_list_archive.acquisition.dec03_landing_review import _population_label


_TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
_TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
_SECURITY = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry">
<item oor:path="/org.openoffice.Office.Common/Security/Scripting">
<prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop>
<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>
<prop oor:name="BlockUntrustedRefererLinks" oor:op="fuse"><value>true</value></prop>
</item>
<item oor:path="/org.openoffice.Office.Writer/Content/Update">
<prop oor:name="Link" oor:op="fuse"><value>2</value></prop>
</item>
</oor:items>"""
_ROWS = 18
_FIRST = "2026-12-19"


def _check(ok):
    if not ok:
        raise ValueError()


def _token(text):
    return re.sub(r"[\W_]", "", normalize("NFKC", text).casefold())


def _plain(text):
    return word._normal(normalize("NFC", text))


def _doc_native(raw):
    """Keep Word's physical row terminators and paragraph boundaries.

    The shared reader splits leading paragraphs off the first cell. Preserve
    those original boundaries to check multiline headers against Writer.
    """
    primary, table, data = word._streams(raw)
    rows, outside = word._read_streams(primary, table, data)
    _check(len(rows) == _ROWS)
    offset = 34 + 2 * word._word(primary, 32)
    count = word._long(primary, offset + 14)
    fib = offset + 2 + 4 * word._word(primary, offset)
    pair = unpack_from("<II", primary, fib + 2 + 8 * 33)
    story = "".join(text for _, _, text in word._pieces(primary, table, *pair, count))
    pieces = iter(story.split("\x07"))
    first = []
    for row in rows:
        cell = next(pieces)
        _check(cell.split("\r")[-1] == row[0] and tuple(next(pieces) for _ in row[1:]) == row[1:])
        _check(next(pieces) == "")
        first.append(cell.split("\r"))
    _check(len(list(pieces)) == 1)
    return rows, outside, first


def _odt(raw):
    """Read only the main story. Ignore printer data, styles and metadata."""
    with ZipFile(BytesIO(raw)) as z:
        names = z.namelist()
        _check(len(names) == len(set(names)) < 200 and z.getinfo("content.xml").file_size < 4_000_000)
        xml = z.read("content.xml")
    _check(not re.search(rb"<!\s*(DOCTYPE|ENTITY)", xml, re.I))
    root = ET.fromstring(xml)
    body, = root.findall("{*}body/{*}text")
    _check(not body.findall(".//{*}tracked-changes") and not body.findall(".//{*}annotation"))
    tables = list(body.iter(_TABLE + "table"))
    _check(1 <= len(tables) <= 8 and all(not t.findall(".//" + _TABLE + "table") for t in tables))

    def text(node):
        parts = [node.text or ""]
        for child in node:
            if child.tag in {_TEXT + k for k in ("s", "tab", "line-break")}:
                parts.append(" ")
            else:
                parts.append(text(child))
            parts.append(child.tail or "")
        return "".join(parts)

    def label(node):
        return _plain(" ".join(text(p) for p in node.iter() if p.tag in (_TEXT + "p", _TEXT + "h")))

    rows = []
    for table in tables:
        for record in table.iter(_TABLE + "table-row"):
            _check(record.get(_TABLE + "number-rows-repeated", "1") == "1")
            fields = []
            for cell in record:
                if cell.tag == _TABLE + "covered-table-cell":
                    _check(not label(cell))
                    continue
                _check(cell.tag == _TABLE + "table-cell" and cell.get(_TABLE + "formula") is None)
                value = label(cell)
                repeats = int(cell.get(_TABLE + "number-columns-repeated", "1"))
                _check(1 <= repeats <= 63 and (not value or repeats == 1))
                fields.extend([value] * repeats)
            _check(1 <= len(fields) <= 63 and len(rows) < 64)
            rows.append(tuple(fields))
    outside = [label(block) for block in body if block.tag in (_TEXT + "p", _TEXT + "h")]
    return rows, outside


def _writer(raw):
    """One exact pinned attachment, disposable local profile and no inherited credentials."""
    binary = shutil.which("libreoffice") or shutil.which("soffice")
    _check(binary is not None)
    with TemporaryDirectory() as root:
        base = Path(root)
        profile = base / "profile"
        (profile / "user").mkdir(parents=True)
        (profile / "user/registrymodifications.xcu").write_text(_SECURITY, encoding="utf-8")
        source = base / "source.doc"
        source.write_bytes(raw)
        proc = subprocess.run(
            [binary, "-env:UserInstallation=" + profile.as_uri(), "--headless", "--norestore",
             "--nologo", "--nodefault", "--nofirststartwizard", "--convert-to", "odt:writer8",
             "--outdir", root, str(source)], cwd=root, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=50, check=False,
            env={"HOME": root, "PATH": "/usr/bin:/bin", "TMPDIR": root, "LANG": "C.UTF-8",
                 "SAL_USE_VCLPLUGIN": "svp"})
        target = base / "source.odt"
        _check(proc.returncode == 0 and not target.is_symlink() and target.is_file()
               and 0 < target.stat().st_size <= 4_000_000)
        return _odt(target.read_bytes())


def _listing(raw):
    """Reproduce every frozen PDF count and use all its pages to veto matches."""
    import fitz
    import pdfplumber

    checked = audit.audit(raw)
    _check(checked == baseline.REVIEWED and all(type(checked[k]) is type(v) for k, v in baseline.REVIEWED.items()))
    veto = []
    with fitz.open(filetype="pdf", stream=raw) as pdf, pdfplumber.open(BytesIO(raw)) as other:
        _check(len(pdf) == len(other.pages) == checked["pages"])
        for page, source in zip(pdf, other.pages, strict=True):
            veto.extend((_token(page.get_text()), _token(source.extract_text() or "")))
            for table in source.find_tables():
                for row in table.extract():
                    veto.extend(_token(cell) for cell in row if cell)
            source.close()
    return checked, veto


def _columns(row):
    """Map whole labels, including fragmented words. Never infer a date by position."""
    result = {}
    for i, cell in enumerate(row):
        label = _token(cell)
        role = None
        if re.fullmatch(r"(?:ragionesociale|denominazione(?:sociale)?|ditta|impresa|nominativo)"
                        r"(?:(?:eo|o|e|della)?(?:denominazione(?:sociale)?|ragionesociale|ditta|impresa|azienda))?", label):
            role = "name"
        elif label in {"sede", "sedelegale", "indirizzo", "sededellimpresa", "indirizzosedelegale"}:
            role = "address"
        elif re.fullmatch(r"(?:codicefiscale|codfisc|codfiscale|cf|partitaiva|piva|pivaeocf)"
                          r"(?:(?:eo|o|e)?(?:codicefiscale|codfisc|cf|partitaiva|piva))?", label):
            role = "id"
        elif re.fullmatch(r"data(?:di)?(?:prima)?(?:presentazione|ricevimento|ricezione|inoltro|protocollo)?"
                          r"(?:della|dell|del|di)?(?:prima)?(?:istanza|domanda|richiesta)"
                          r"(?:(?:di|d)?iscrizione)?(?:(?:alla|nella|in)?whitelist)?", label):
            role = "date"
        elif label in {"dataiscrizione", "datadiiscrizione", "datascadenza", "datadiscadenza"}:
            role = "listed"
        elif "rinnovo" in label or "permanenza" in label or "aggiornamento" in label:
            role = "renewal"
        elif label in {"note", "esito", "stato", "statoattuale", "statodelladomanda", "annotazioni"}:
            role = "status"
        if role:
            result.setdefault(role, []).append(i)
    return result


def _title(paragraphs):
    clues = {_population_label(_plain(p).casefold()) for p in paragraphs if _plain(p)}
    return clues - {None} == {"applicant"}


def _stamp(value):
    days = list(word._dates(value))
    if (word._DATE.fullmatch(value) and len(days) == 1 and days[0][0]
            and "2012-01-01" <= days[0][0] <= _FIRST):
        return days[0][0]


def _identifier(code):
    if not re.fullmatch("[0-9]{11}", code) or code[:7] == "0000000":
        return False
    digits = list(map(int, code))
    return (sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])) % 10 == 0


def _fiscal(code):
    """DM 23 December 1976, arts 2, 5–7. Transcription check only.

    Check letter substitutions as printed. Decode only the date positions for
    calendar validation. No rewritten key, parsed attributes or lookup.
    """
    digits = r"[0-9LMNPQRSTUV]"
    months = "ABCDEHLMPRST"
    if not re.fullmatch(rf"[A-Z]{{6}}{digits}{{2}}[{months}]{digits}{{2}}[A-Z]{digits}{{3}}[A-Z]", code):
        return False
    decoded = str.maketrans("LMNPQRSTUV", "0123456789")
    day = int(code[9:11].translate(decoded))
    try:
        date(2000 + int(code[6:8].translate(decoded)), months.index(code[8]) + 1,
             day - 40 if day > 40 else day)
    except ValueError:
        return False
    odd = (1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23)
    values = [int(c) if c.isdigit() else ord(c) - 65 for c in code[:15]]
    return sum(v if j % 2 else odd[v] for j, v in enumerate(values)) % 26 == ord(code[-1]) - 65


def _code_kind(code):
    if _identifier(code):
        return "11"
    if _fiscal(code):
        return "16"
    if not code:
        return "blank"
    if re.fullmatch(r"[0-9]{1,10}", code):
        return "partial"
    if not re.fullmatch(r"[0-9]{11}|[A-Za-z0-9]{16}", code) and word._IDS.search(code):
        return "mixed"
    return "invalid"


_BLOCK = re.compile(r"rinnov|permanenz|aggiornament|cancellaz|revoca|rinunci|rigett|sospens|diniego|rigettat")


def _note_kind(note, stamp):
    """Accept only whole application/procedural labels. Never infer an outcome."""
    if not note:
        return "blank"
    value = note.casefold().replace("’", "'")
    if _BLOCK.search(_token(value)):
        return "blocked"
    if re.fullmatch(r"(?:prima (?:istanza|domanda|richiesta)(?: di iscrizione)?|"
                    r"(?:istanza|domanda|richiesta) (?:di |per la )?prima iscrizione)\.?", value):
        return "first"
    if re.fullmatch(r"(?:(?:istanza|domanda|richiesta) )?(?:in (?:fase di |corso di )?istruttoria|"
                    r"istruttoria in corso)\.?", value):
        return "pending"
    start = re.fullmatch(r"(?:(?:comunicazione (?:di )?)?avvio (?:del )?procedimento|"
                         r"procedimento avviato|avvio (?:dell')?istruttoria|istruttoria avviata)"
                         r"(?: (?:per (?:la )?prima iscrizione|di iscrizione|d'iscrizione))?"
                         r"(?: (?:del |il |in data )?([0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{4}))?\.?", value)
    if start:
        when = start[1]
        if not when or (stamp and _stamp(when) and stamp <= _stamp(when)):
            return "start"
    return "unknown"


def _align(native, converted, first):
    # The first cell may contain multiple paragraphs. Each consumed part
    # must be a complete suffix from the very same physical Word cell.
    left = [tuple(map(_plain, row)) for row in native]
    if len(left) == len(converted):
        for i, (a, b) in enumerate(zip(left, converted)):
            if len(a) != len(b) or a[1:] != b[1:] or a[0] == b[0]:
                continue
            candidates = [_plain(" ".join(first[i][j:])) for j in range(len(first[i]))]
            if b[0] and b[0] in candidates and a[0] and b[0].endswith(a[0]):
                left[i] = (b[0], *a[1:])
    return left


def _screen(native, other, veto):
    source, paras, first = native
    converted, secondary = other if other is not None else ([], [])
    rows = _align(source, converted, first)
    info = dict(listed=14, listed_rows=493, applicant_rows=len(rows), applicant=0,
                doc_native_columns=max(map(len, rows)), doc_other_rows=len(converted),
                doc_other_columns=max(map(len, converted), default=0), doc_reader_ready=int(other is not None),
                doc_roles=int(_title(paras)) + int(_title(secondary)),
                doc_layout_equal=int(list(map(len, rows)) == list(map(len, converted))),
                applicant_agree_rows=sum(a == b for a, b in zip(rows, converted)),
                doc_dated_rows=sum(any(_stamp(c) for c in r) for r in rows),
                doc_body_rows=0, doc_complete_rows=0, doc_unclassified_rows=0, doc_duplicate_rows=0,
                doc_overlap_rows=0, valid_code=0, named=0, complete_dates=0, no_note=0,
                doc_status_headers=0, doc_note_distinct=0, doc_note_first=0, doc_note_start=0,
                doc_note_pending=0, doc_note_unknown=0, doc_note_blocked=0, doc_code11=0, doc_code16=0,
                doc_code_partial=0, doc_code_mixed=0, doc_code_invalid=0, doc_code_blank=0,
                doc_id_cf=0, doc_id_vat=0)
    clues = [_columns(row) for row in rows]
    for field in ("name", "address", "date", "id"):
        info["doc_" + field + "_headers"] = sum(bool(c.get(field)) for c in clues)
    heads = [i for i, c in enumerate(clues) if "name" in c and "date" in c and ("address" in c or "id" in c)]
    info["doc_header_rows"] = len(heads)
    if len(heads) != 1:
        return info
    start, = heads
    header = clues[start]
    info["doc_status_headers"] = len(header.get("status", []))
    if (any(len(v) != 1 for v in header.values()) or set(header) & {"listed", "renewal"}
            or any(any(r) for r in rows[:start])):
        return info
    col = {label: item[0] for label, item in header.items()}
    id_label = _token(rows[start][col["id"]]) if "id" in col else ""
    info["doc_id_cf"] = int(any(k in id_label for k in ("codicefiscale", "codfisc", "cf")))
    info["doc_id_vat"] = int("iva" in id_label)
    notes = set()
    names, codes = Counter(), Counter()
    complete = []
    for i, row in enumerate(rows[start + 1:], start + 1):
        if not any(row):
            continue
        info["doc_body_rows"] += 1
        if len(row) != len(rows[start]) or i >= len(converted) or row != converted[i]:
            continue
        name = _token(row[col["name"]])
        seat = _token(row[col["address"]]) if "address" in col else ""
        code = row[col["id"]] if "id" in col else ""
        names[name] += 1
        if code:
            codes[code] += 1
        date = _stamp(row[col["date"]])
        kind = _code_kind(code)
        if "id" in col:
            info["doc_code" + (kind if kind.isdigit() else "_" + kind)] += 1
        valid = kind == "11" or (kind == "16" and bool(info["doc_id_cf"]))
        note = row[col["status"]] if "status" in col else ""
        if note:
            notes.add(note.casefold())
        else:
            info["no_note"] += 1
        note_kind = _note_kind(note, date)
        if any(_BLOCK.search(_token(v)) for v in row):
            note_kind = "blocked"
        if note_kind != "blank":
            info["doc_note_" + note_kind] += 1
        labelled = all(sum(c.isalpha() for c in v) >= 2 and v not in {"omissis", "nd"}
                       for v in ([name, seat] if "address" in col else [name]))
        info["named"] += int(labelled)
        info["valid_code"] += int(valid)
        info["complete_dates"] += int(date is not None)
        if not date or not labelled or ("id" in col and not valid):
            continue
        if note_kind in {"unknown", "blocked"}:
            continue
        complete.append((name, code))
    info["doc_note_distinct"] = len(notes)
    info["doc_unclassified_rows"] = info["doc_body_rows"] - len(complete)
    info["doc_complete_rows"] = len(complete)
    for name, code in complete:
        if names[name] != 1 or (code and codes[code] != 1):
            info["doc_duplicate_rows"] += 1
        if any(name in text or (code and code.casefold().lstrip("0") in text) for text in veto):
            info["doc_overlap_rows"] += 1
    # The pinned replay yielded a single header and seventeen application rows.
    # A partial subset of this small table would expose a small residual.
    if (info["doc_roles"] == 2 and info["doc_layout_equal"] and info["applicant_agree_rows"] == _ROWS
            and len(complete) == _ROWS - 1 and not any(info[k] for k in
                ("doc_unclassified_rows", "doc_overlap_rows", "doc_duplicate_rows"))):
        info["applicant"] = len(complete)
    return info


def diagnostics(listed: bytes, applicants: bytes) -> dict:
    try:
        for role, raw in (("listed", listed), ("applicant", applicants)):
            _, digest, size, _, magic = audit.PINS[role]
            _check(type(raw) is bytes and len(raw) == size and sha256(raw).hexdigest() == digest
                   and raw.startswith(magic))
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            report, veto = _listing(listed)
            native = _doc_native(applicants)
            try:
                other = _writer(applicants)
            except Exception:
                other = None
            result = _screen(native, other, veto)
            _check(result["listed"] == report["candidate_keys"] and result["listed_rows"] == report["physical_rows"])
            return result
    except Exception:
        raise ValueError("Siena private review failed") from None


def review(listed: bytes, applicants: bytes) -> dict:
    result = diagnostics(listed, applicants)
    if result["applicant"] < 10:
        raise ValueError("Siena private review failed")
    return {k: result[k] for k in ("listed", "applicant", "listed_rows", "applicant_rows")}
