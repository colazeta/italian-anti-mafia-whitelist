"""Private checks on eleven vacant names. Never transfer text, emit rows or grant access."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from avellino_bands import aligned_index
from fiscal_name_evidence import _reading, detail
from white_list_archive.parsers import avellino_positioned as avellino
from white_list_archive.parsers.multi_prefecture_tables import _clean, _iso_date
from white_list_archive.publishing import companies, small_positions, source_positions
from white_list_archive.publishing.public_contract import public_record
from white_list_archive.semantic.fiscal_audit import key
from white_list_archive.semantic.fiscal_pairs import compact

REGISTRY = "c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7"
REGGIO = "reggio-emilia-observed-20261221"
RIMINI = "rimini-observed-20261221"
# Original byte size, omitted cards, canonical metadata of the selected series.
PINS = {
    "avellino-listed": (990198, 2, "827f5c023f7b40b5661029d88adfc847950e26735fd3370ab73ed011e0ffa4cf"),
    "avellino-applicants": (387247, 2, "a4f91ddd9c303402733cc4b16a91e7aa4ad348b6f7941f0865fae558e4ba90c0"),
    "bari-applicants": (657989, 1, "c73ae300f0a12c48620a00300a5a03ee84883fa92a4be0f0711b6cb4f3c3d64b"),
    "catania-listed": (210966, 1, "f5a0797030ad14c20a1cc1d846974b1996a8a17f3d8f9486d44b67d78c3337f8"),
    "chieti-listed": (2552320, 1, "28b82f891d80e9a2f0d2c7b4187948fc5419642b9849e0fb5e1b9b6e8fe13f9c"),
    REGGIO: (1795641, 3, "b99514938ac23294803bc4a142caa3342a8f03fc45ea4e9bdcf4a99132ae678e"),
    RIMINI: (118454, 1, "fcaaa52252767c11b4ebf56ed671deab7d1bd12f090f7205f0eb4c28957ef57a"),
}
# The four cells already suspended in #824 and #825 (one-based page and grid row).
# Bind all positions and dates, including each entire vacant card, to the
# verified national index 99795421…f8fc. Never print an individual fingerprint.
DOCUMENTARY = {
    REGGIO: ({(15, 15), (27, 14), (43, 5)}, "f72294325f3e777cac92fcd8dafda6f6dbe2dcd9fd7c7b1671f9c1496c8490a2"),
    RIMINI: ({(1, 51)}, "1e2c9169f04d58c1537a3418d72b5c47f3c21af17f157e112ba2c5326206869b"),
}


def _require(ok):
    if not ok:
        raise ValueError("Unbound name evidence")


def _digest(data):
    return companies.digest(companies.encode(data))


def _vacant(record):
    source, day, i = (record[k] for k in ("source_key", "reference_date", "source_row_ordinal"))
    pin = small_positions.APPROVED.get((source, day, i))
    if not pin:
        return False
    status, listed, expiry, application, sections = detail(record)
    card = dict(position=f"{source}/{day}/{i}", name="", form=pin[0], identifier="", source_codes=[],
                status=status, status_text=status, listed=listed, expiry=expiry,
                application=application, sections=list(sections))
    return _digest(card) == pin[1]


def _reason(text):
    """Diagnostic labels only. No trimming of prefixes, notes or address-like fragments."""
    name = _clean(text)
    if not name:
        return "blank_both"
    if re.match(r"[-+=@]", name):
        return "csv_prefix"
    if source_positions.BLOCK.search(name):
        return "embedded_value"
    folded = companies._fold(name)
    if re.search(r"\bVIA\b", folded):
        return "address_clue"
    if source_positions.MIXED.search(folded):
        return "mixed_field"
    if source_positions.literal(name, companies) is None:
        return "syntax_hold"
    return "literal_review"


def _avellino_line(record, layout, words, other, codes, dates, anchor, bounds):
    low, high = bounds
    index = aligned_index(codes, dates, anchor)
    number = companies._identifier(record)
    date = record["observed_expiry_date" if layout is avellino._LISTED else "application_date"]
    if (index is None or not number or codes[index]["text"] != number
            or _iso_date(anchor["value"]) != date):
        return "anchor_disagreement"

    def read(items, column):
        _, x0, x1 = layout.columns[column]
        return avellino._text_in_band(items, x0, x1, low, high)

    if (read(words, 1) != record["identifier_field_raw"] or read(other, 1) != number
            or avellino._compact(read(other, -2 if layout is avellino._LISTED else -1)) != anchor["value"]):
        return "anchor_disagreement"
    name = read(words, 0)
    if name != record["name"] or read(other, 0) != name:
        return "name_disagreement"
    return _reason(name)


def _avellino(path, targets, item):
    import fitz
    import pdfplumber
    layout = avellino._LISTED if item["population_scope"] == "listed" else avellino._APPLICANTS
    _, left, right = layout.columns[1]
    ordinal, results = 0, []
    with pdfplumber.open(path) as pdf, fitz.open(path) as doc:
        _require(len(pdf.pages) == len(doc) == layout.page_count)
        for page, second in zip(pdf.pages, doc, strict=True):
            _space(page, second)
            words = page.extract_words(use_text_flow=False, keep_blank_chars=False, x_tolerance=2, y_tolerance=3)
            other = [dict(x0=x, top=y, x1=u, bottom=v, text=text)
                     for x, y, u, v, text, *_ in second.get_text("words", sort=True)]
            dates = sorted((d for d in avellino._date_spans(words)
                            if layout.anchor_x_min <= d["x0"] < layout.anchor_x_max), key=lambda d: d["top"])
            codes = [w for w in words if left <= w["x0"] < right
                     and re.fullmatch(r"[0-9]{11}|[A-Z0-9]{16}", w["text"])]
            for anchor, bounds in zip(dates, avellino._row_bounds(dates, page.height), strict=True):
                ordinal += 1
                if ordinal in targets:
                    results.append(_avellino_line(targets[ordinal], layout, words, other, codes, dates, anchor, bounds))
            page.close()
    _require(ordinal == item["presences"])
    return results


def _space(page, other):
    _require(not page.rotation and not other.rotation and abs(page.width - other.rect.width) <= 0.5
             and abs(page.height - other.rect.height) <= 0.5)


def _bari(path, target):
    import fitz
    import pdfplumber
    # The sole reviewed vacancy is the first applicant, after title and header.
    _require(target["source_row_ordinal"] == 1 and not target["name"])
    with pdfplumber.open(path) as pdf, fitz.open(path) as doc:
        _require(len(pdf.pages) == len(doc) == 14)
        page, other = pdf.pages[0], doc[0]
        _space(page, other)
        table, = page.find_tables()
        rows = [(list(map(_clean, values)), row.cells)
                for values, row in zip(table.extract()[1:], table.rows[1:], strict=True) if any(map(_clean, values))]
        cells, boxes = rows[2]
        _require(len(cells) == 18 and not cells[0] and cells[4] == target["identifier_field_raw"]
                 and _iso_date(cells[16]) == target["application_date"])
        check = _reading(other, boxes, cells, 0, (4, 16))
        if check != "blank_both":
            return check
        clip = fitz.Rect(boxes[0]) + (2, 2, -2, -2)
        _require(not clip.is_empty)
        image = other.get_pixmap(clip=clip, dpi=144, colorspace=fitz.csGRAY, alpha=False)
        return "blank_ink_review" if min(image.samples) < 160 else "blank_no_dark_marks"


def _xml(archive, name):
    _require(archive.namelist().count(name) == 1 and archive.getinfo(name).file_size <= 16_000_000)
    body = archive.read(name)
    _require(not re.search(rb"<!\s*(DOCTYPE|ENTITY)", body, re.I))
    return ET.fromstring(body)


def _excel_values(path, n):
    """Independent literal OpenXML reading, without formula evaluation or adjacent cells."""
    with ZipFile(path) as archive:
        sheet = _xml(archive, "xl/worksheets/sheet1.xml")
        shared = _xml(archive, "xl/sharedStrings.xml") if "xl/sharedStrings.xml" in archive.namelist() else []
    row, = (r for r in sheet.findall(".//{*}sheetData/{*}row") if r.get("r") == str(n))
    result = []
    for column in ("A", "E"):
        cell, = (c for c in row.findall("{*}c") if c.get("r") == column + str(n))
        _require(cell.find("{*}f") is None)
        value = cell.findtext("{*}v")
        if cell.get("t") == "s":
            _require(value.isdigit() and int(value) < len(shared))
            cell = shared[int(value)]
        elif cell.get("t") != "inlineStr":
            _require(column == "E" and cell.get("t") in (None, "n"))
            result.append(_clean(value))
            continue
        _require(cell.find(".//{*}rPh") is None)
        result.append(_clean("".join(t.text or "" for t in cell.findall(".//{*}t"))))
    return result


def _catania(path, target):
    from white_list_archive.parsers import catania_openxml_november as source
    sheet = source._open_sheet(path, "listed")
    n = target["source_row_ordinal"] + 2
    try:
        cells = [sheet.cell(n, i) for i in (1, 5)]
        _require(all(c.data_type != "f" and c.coordinate not in sheet.merged_cells for c in cells))
        _require([_clean(c.value) for c in cells] == [target["name"], target["identifier_field_raw"]])
    finally:
        sheet.parent.close()
    name, code = _excel_values(path, n)
    if code != target["identifier_field_raw"]:
        return "anchor_disagreement"
    return _reason(name) if name == target["name"] else "name_disagreement"


def _writer_rows(path):
    """Read Chieti's larger six-column document with the existing isolated Writer policy."""
    from depth_siena import _SECURITY
    binary = shutil.which("libreoffice") or shutil.which("soffice")
    _require(binary)
    with TemporaryDirectory() as root:
        base = Path(root)
        profile = base / "profile"
        (profile / "user").mkdir(parents=True)
        (profile / "user/registrymodifications.xcu").write_text(_SECURITY, encoding="utf-8")
        subprocess.run(
            [binary, "-env:UserInstallation=" + profile.as_uri(), "--headless", "--norestore",
             "--nologo", "--nodefault", "--nofirststartwizard", "--convert-to", "docx:Office Open XML Text",
             "--outdir", root, str(path)], cwd=root, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=True,
            env={"HOME": root, "PATH": "/usr/bin:/bin", "TMPDIR": root, "LANG": "C.UTF-8",
                 "SAL_USE_VCLPLUGIN": "svp"})
        target = base / (path.stem + ".docx")
        _require(not target.is_symlink() and target.is_file() and 0 < target.stat().st_size <= 4_000_000)
        with ZipFile(target) as archive:
            root = _xml(archive, "word/document.xml")
    for row in root.findall(".//{*}tbl/{*}tr"):
        cells = row.findall("{*}tc")
        if len(cells) == 6:
            values = [_clean(" ".join(t.text or "" for t in c.findall(".//{*}t"))) for c in cells]
            merged = any(row.find(".//{*}" + tag) is not None for tag in ("gridSpan", "vMerge", "instrText"))
            yield values, merged


def _chieti(path, target):
    from white_list_archive.parsers import chieti_legacy_doc as source
    observed = source._listed_rows(source._antiword_docbook(path))
    expected = [cells for _, cells in observed if cells[2] == target["identifier_field_raw"]]
    _require(expected and not target["name"] and all(not row[0] for row in expected))
    matches = [(row, merged) for row, merged in _writer_rows(path)
               if compact(row[2]) == compact(target["identifier_field_raw"])]
    if (len(matches) != len(expected) or any(merged for _, merged in matches)
            or any(list(map(compact, a[1:])) != list(map(compact, b[1:]))
                   for a, (b, _) in zip(expected, matches, strict=True))):
        return "anchor_disagreement"
    return "name_disagreement" if any(row[0] for row, _ in matches) else "blank_both"


def _historical(path, cfg, records, item):
    from white_list_archive.publishing import public_national_registry as registry
    batch = registry._parse_source(path, cfg)
    registry._validate_batch(cfg, batch)
    _require([public_record(r) for r in batch.records] == records)
    targets = {r["source_row_ordinal"]: r for r in records if _vacant(r)}
    _require(len(targets) == PINS[item["source_key"]][1])
    if item["authority_key"] == "avellino":
        return _avellino(path, targets, item)
    reader = {"bari": _bari, "catania": _catania, "chieti": _chieti}[item["authority_key"]]
    target, = targets.values()
    return [reader(path, target)]


def _date(value):
    from datetime import datetime
    text = re.sub(r"[.-]", "/", compact(value))
    _require(re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", text))
    return datetime.strptime(text, "%d/%m/%Y").date().isoformat()


def _documentary_targets(item, rows):
    """Reuse the two independently pinned grid/ledger replays and bind to the deployed vacancies."""
    source, day = item["source_key"], item["reference_date"]
    points, digest = DOCUMENTARY[source]
    _require(len(rows) == item["presences"])
    targets, projection, previous = {}, [], (0, 0)
    for i, record in enumerate(rows, 1):
        _require(key(record) == key(item))
        position = f"{source}/{day}/{i}"
        if source == REGGIO:
            match = re.fullmatch(re.escape(source) + r"/p([1-9]\d*)/r([1-9]\d*)", record["record_locator"])
            _require(match)
            point = tuple(map(int, match.groups()))
            stamp = record["observed_listing_date"]
        else:
            occurrence, = record["occurrences"]
            point = occurrence["page"], occurrence["row"]
            _require(record["record_locator"] == position and occurrence["table"] == 1
                     and len(occurrence["cells"]) == 16 and occurrence["cells"][0] == record["name"])
            stamp = _date(occurrence["cells"][3])
        _require(previous < point and all(type(n) is int and n > 0 for n in point)
                 and "2012-01-01" <= stamp <= day)
        previous = point
        card = dict(position=position, listed=stamp)
        if point in points:
            targets[point] = (_clean(record["name"]), stamp)
            card.update(name="", form="", identifier="", source_codes=[], sections=[], expiry="",
                        application="", status="documented_listing", status_text="documented_listing")
        projection.append(card)
    _require(targets.keys() == points and _digest(sorted(projection, key=companies.encode)) == digest)
    return targets


def _documentary_read(other, boxes, cells, day):
    # Check the date independently first. A name conflict cannot hide a shifted date column.
    if not boxes[day] or _clean(other.get_textbox(boxes[day])) != cells[day]:
        return "anchor_disagreement"
    result = _reading(other, boxes, cells, 0, (day,))
    if result in ("literal_agreement", "field_hold"):
        return _reason(cells[0])
    if result == "name_disagreement":
        from documentary_fiscal import character_readback
        if character_readback(other, boxes[0]) == compact(cells[0]):
            return "glyph_only_review"
    return result


def _documentary(raw, item, targets):
    import fitz
    import pdfplumber
    pages, width, day = (47, 9, 4) if item["source_key"] == REGGIO else (8, 16, 3)
    results = []
    with pdfplumber.open(BytesIO(raw)) as pdf, fitz.open(stream=raw, filetype="pdf") as doc:
        _require(len(pdf.pages) == len(doc) == pages)
        for (p, r), (name, stamp) in targets.items():
            page, other = pdf.pages[p - 1], doc[p - 1]
            _space(page, other)
            table = page.find_tables()[0]
            cells = list(map(_clean, table.extract()[r - 1]))
            boxes = table.rows[r - 1].cells
            _require(len(cells) == len(boxes) == width and cells[0] == name and name and _date(cells[day]) == stamp)
            results.append(_documentary_read(other, boxes, cells, day))
            page.close()
    return results


def _registry(path):
    body = Path(path).read_bytes()
    _require(companies.digest(body) == REGISTRY)
    records = [r for r in json.loads(body)["records"] if r["source_key"] in PINS]
    configs = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    return records, configs


# No exception strings, row coordinates, cell values or arbitrary category names in the report.
OUTCOMES = frozenset({
    "csv_prefix", "embedded_value", "address_clue", "mixed_field", "syntax_hold", "literal_review",
    "anchor_disagreement", "name_disagreement", "missing_boundary", "unequal_boundary",
    "blank_both", "blank_ink_review", "blank_no_dark_marks", "glyph_only_review",
})


def run(store, path, current, supplement):
    """Run on protected-pairs inputs. A failure holds one group, never its independently bound peers."""
    total = sum(n for _, n, _ in PINS.values())
    report = dict(expected=total, approvals=0, publications=0, series={})
    counts = Counter()
    prior = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            try:
                records, configs = _registry(path)
            except (Exception, SystemExit):
                records, configs = [], []
            for source, (size, n, digest) in PINS.items():
                gate = "selection"
                try:
                    item, = (s for s in current if s["source_key"] == source)
                    _require(_digest(item) == digest)
                    if source in DOCUMENTARY:
                        gate = "documentary_link"
                        targets = _documentary_targets(item, [r for r in supplement if r["source_key"] == source])
                    else:
                        gate = "registry"
                        cfg, = (s for s in configs if s["source_key"] == source)
                        selected = [r for r in records if r["source_key"] == source]
                        _require(key(cfg) == key(item) and cfg["sha256"] == item["sha256"]
                                 and len(selected) == item["presences"]
                                 and all(key(r) == key(item) and r["capture_sha256"] == item["sha256"]
                                         for r in selected))
                    gate = "original"
                    raw = store.read_digest_verified(item["sha256"])
                    _require(len(raw) == size and companies.digest(raw) == item["sha256"])
                    gate = "physical"
                    if source in DOCUMENTARY:
                        results = _documentary(raw, item, targets)
                    else:
                        suffix = {"chieti": ".doc", "catania": ".xlsx"}.get(item["authority_key"], ".pdf")
                        with TemporaryDirectory() as root:
                            original = Path(root) / ("source" + suffix)
                            original.write_bytes(raw)
                            results = _historical(original, cfg, selected, item)
                    _require(len(results) == n and set(results) <= OUTCOMES)
                    report["series"][source] = dict(expected=n, outcomes=dict(Counter(results)))
                    counts.update(results)
                except (Exception, SystemExit):
                    report["series"][source] = dict(expected=n, unverified=True, gate=gate)
    finally:
        logging.disable(prior)
    report.update(reviewed=counts.total(), unverified=total - counts.total(), outcomes=dict(counts))
    return report
