"""Private literal cell evidence for the 13 refusals in 52421045221-1.

Only the protected main-push entry point can request retention. The original
receipts, hypotheses, scope, parser limits and publication decisions stay put.
"""
from collections import Counter, defaultdict
from contextlib import closing, redirect_stderr, redirect_stdout
import gzip
from hashlib import sha256
from io import BytesIO
import json
import logging
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryFile
from types import SimpleNamespace
from typing import NamedTuple
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pdfplumber

import review_current_holds as review
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.storage.private_observations import save_snapshot


REPOSITORY = "colazeta/italian-anti-mafia-whitelist"
MARKER = "[retain-52421045221]"
SAFE_ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
DIAGNOSTIC = {"parma-operational", "cosenza-combined"}
GRID = {"perugia-listed", "trento-listed", "perugia-applicants"}
SHEETS = {"sassari-combined": ("A", "B", "C"), "firenze-listed": ("A", "B", "D"),
          "fermo-applicants": ("B", "C", "D")}
BANDS = {"udine-listed", "avellino-listed", "roma-applicants", "viterbo-applicants"}


class Pin(NamedTuple):
    size: int
    pairs: int
    held: int
    sha: str
    profile: str


# From the 47 frozen lookups and 52429719113-1 / 162185863926. The final
# digest pins the entire numerical profile and the breakdown of prior holds.
PINS = {
    (0, 2): Pin(125045, 482, 8,  # sassari-combined
        "cc195d89896d6d4448e9824b67f2ae62def21d0b6de236658448143a21d39957",
        "dc876de177fd0cce47169dc80843f9f4f20bbab178acf85f1f54db25ce59c71f"),
    (0, 4): Pin(86470, 17, 0,  # viterbo-applicants
        "3fd099afb0b196cb6306af6a822979ccebc4c7230d6e46e073e4974ff095bdd5",
        "58e1017f9c4ce87f9d870df82f5c8872f14d9ce63a8174973c87c3720b729b7e"),
    (0, 10): Pin(398621, 0, 331,  # cosenza-combined
        "8d8d2966fda5a639cf83e83b42d865b405b05cf72a0e5b1849683f35ff01e857",
        "eba49945b2a956f40f4b29f87ec72842f5e7d16800159c1b89c951d777d879fb"),
    (1, 0): Pin(73909, 975, 8,  # firenze-listed
        "405ac06fe073f1f35f3b4811a83cc867374a8b9d44052c447108cc2824e6dad9",
        "f46b7e66c56fa759bb6fbfd6471d64f246511231f250c3f6b8319a3c093dbdf4"),
    (1, 2): Pin(1910724, 1045, 232,  # perugia-applicants
        "db4c88c0ed01e440e4493c44e2c2716e1280a1b2241a587bcee6c604fd5a694b",
        "02701dc3222cb25312274253431c7aa0401f275faef7b3ac2c09ddcadddce6ce"),
    (1, 5): Pin(409139, 2034, 250,  # roma-applicants
        "b08122027caa993ca78d20a99ba3d7032475ba486aa0cc34219a7c5fa8be4e60",
        "15116d1014c31df0b541e479067762d5165807876a33026d8a815f5d5a49e76f"),
    (1, 6): Pin(2213800, 69, 1742,  # perugia-listed
        "d0a8b71f5684d1123f9e04a80abed46d112ca17e5b53c8a91a08436ea92b66ad",
        "3e4d9da00ab0fc929123c995439fd388696480912133325ae182ba44c3b22169"),
    (2, 0): Pin(76612, 61, 8,  # fermo-applicants
        "b30dc4e8bd6ff8c8559196009751d09b64c0f9bec566ea6a18049251fd0bf640",
        "936eb949060ea026c70cfd6b6fc3cccec3f9d9096a43da82855c1b3159217cb2"),
    (2, 2): Pin(7730738, 62, 3162,  # trento-listed
        "4edf98a85d4bd39eaafa8e055354fe5fe1d80c5933ea30182d4e4dd8906bf4b7",
        "7f9ae143a395b2b87fc22c39e843a993f7300b0fa4c5b843375f840f50660164"),
    (2, 4): Pin(2920086, 1460, 9,  # udine-listed
        "d152d7537dcf63750272ffc20ac8c2dd610b44dde66a98b1fdf46cf5fdf5ab6e",
        "e8a09f19ff6e6f6c2e96b2f52f0fc287cc3d1f7fa16c92afdb268b860fde22f6"),
    (2, 5): Pin(2847194, 1423, 8,  # udine-listed
        "08fc9cb6f799f10281d382d17a24040f3bb345deea703ca9058ec435bf5e4c91",
        "b620cdb6fb8e0d225c6a1a35a3dc2cd00d8a76e4ef4b3beab71108ff560a32a6"),
    (2, 6): Pin(1040877, 331, 122,  # avellino-listed
        "f76b5b8c43922486e3589df57d82e26e0aa9aabd3fd6cba6e0666e59f10fcc40",
        "321bcc62d7ad98e1ee8aa78f1a703366725e4a9ae1f0e3d107fc5bb48df11965"),
    (3, 15): Pin(245340, 0, 53,  # parma-operational
        "625544c22c46d2f8c3622edb8ddf9a2d4abb27fac980af29ca99e3f5090ab6f6",
        "adf691e092eaf7ee4a655dcde60376b9bc955e435ccc13994f7f2383ffc10810"),
}


def _require(ok):
    if not ok:
        raise ValueError("Frozen review evidence differs")


def _input(store, case):
    """Reuse the original receipt check. Capture its verified hashes on the same GET."""
    key = review.queue._key(case[3])
    hashes = {}

    def read(**kw):
        response = store.client.get_object(**kw)
        if kw["Key"] != key:
            return response
        with closing(response["Body"]) as stream:
            raw = stream.read(review.queue.MAX_RECORD_BYTES + 1)
        _require(not hashes and len(raw) <= review.queue.MAX_RECORD_BYTES)
        receipt = json.loads(raw)
        hashes.update(refusal=receipt["payload_sha256"],
                      capture_manifest_sha256=receipt["capture_manifest_sha256"])
        return dict(response, Body=BytesIO(raw))

    client = SimpleNamespace(head_object=store.client.head_object, get_object=read)
    view = SimpleNamespace(client=client, config=store.config, read_verified=store.read_verified)
    body = review.verified_bytes(view, *case)
    pin = PINS[case[:2]]
    _require(hashes and len(body) == pin.size and sha256(body).hexdigest() == pin.sha)
    return body, hashes


def _reproduce(job, raw, stage):
    if job["config"]["source_key"] != "cosenza-combined":
        review.reproduce(job, raw, stage)
        return
    # The registered reader launches pdftotext. Keep both that process and
    # its caller away from the credentials of the archive client.
    command = ("import json,sys,review_current_holds as r\n"
               "job=json.loads(sys.stdin.buffer.readline())\n"
               "r.reproduce(job,sys.stdin.buffer.read(),'record_contract')")
    _require(stage == "record_contract")
    subprocess.run([sys.executable, "-B", "-c", command], check=True, timeout=60,
                   input=json.dumps(job).encode() + b"\n" + raw,
                   env=dict(SAFE_ENV, PYTHONPATH="src:scripts"),
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _baseline(job, raw, pin):
    cfg = job["config"]
    key = cfg["source_key"]
    out = review.workbook(key, raw) if key in SHEETS else review.pdf_evidence(cfg, raw)
    held = dict(out.held)
    pairs = {item["position"]: item for item in out.rows}
    profile = dict(profile=dict(out.counts), reasons=dict(Counter(held.values())))
    _require(len(pairs) == len(out.rows) == pin.pairs and len(held) == len(out.held) == pin.held
             and not held.keys() & pairs.keys() and set(held) | set(pairs) == out.seen
             and review.queue._digest(profile) == pin.profile)
    return pairs, held, out.counts


def _cell(position, name, fiscal, **proof):
    """Validate the literal values with the same conservative formal checks."""
    item = review.cells.Evidence()
    item.add(position, name, fiscal)
    if not item.rows or re.search(r"\b(?:ragione sociale|codice fiscale|partita iva)\b", name, re.I):
        return None
    return dict(item.rows[0], **proof)


def _xml(book, path):
    raw = book.read(path)
    _require(b"<!DOCTYPE" not in raw and b"<!ENTITY" not in raw)
    return ET.fromstring(raw)


def _literal(cell, shared):
    if cell is None or cell.find("{*}f") is not None:
        return None
    if cell.get("t") == "s":
        index = int(cell.findtext("{*}v"))
        _require(0 <= index < len(shared))
        return shared[index]
    if cell.get("t") == "inlineStr":
        return "".join(t.text or "" for t in cell.findall(".//{*}t"))
    return None


def _workbook(key, raw, pairs):
    """Read actual worksheet XML separately from openpyxl, including merge and hidden flags."""
    from openpyxl.utils.cell import range_boundaries
    review._check_archive(raw)
    name, seat, code = SHEETS[key]
    with ZipFile(BytesIO(raw)) as book:
        _require(len(set(book.namelist())) == len(book.namelist()))
        rels = _xml(book, "xl/_rels/workbook.xml.rels")
        targets = {v.get("Id"): v.get("Target") for v in rels if v.get("TargetMode") != "External"}
        shared = []
        if "xl/sharedStrings.xml" in book.namelist():
            shared = ["".join(t.text or "" for t in x.findall(".//{*}t"))
                      for x in _xml(book, "xl/sharedStrings.xml").findall("{*}si")]
        sheets = _xml(book, "xl/workbook.xml").findall("{*}sheets/{*}sheet")
        _require(1 <= len(sheets) <= 24)
        seen = set()
        for number, sheet in enumerate(sheets, 1):
            rid, = [v for k, v in sheet.attrib.items() if k.endswith("}id")]
            target = targets[rid]
            path = target[1:] if target.startswith("/") else "xl/" + target
            _require(path not in seen and re.fullmatch(r"xl/worksheets/[^/]+\.xml", path))
            seen.add(path)
            xml = _xml(book, path)
            if (sheet.get("state", "visible") != "visible"
                    or any(v.get("hidden") in ("1", "true") and int(v.get("min")) <= ord(code) - 64
                           for v in xml.findall("{*}cols/{*}col"))):
                continue
            merges = [range_boundaries(m.get("ref")) for m in xml.findall("{*}mergeCells/{*}mergeCell")]
            _require(len(merges) <= 5000)
            for row in xml.findall("{*}sheetData/{*}row"):
                n = int(row.get("r"))
                pos = (number, n)
                if (pos not in pairs or row.get("hidden") in ("1", "true")
                        or any(a <= ord(code) - 64 and y <= n <= z for a, y, _, z in merges)):
                    continue
                cells = row.findall("{*}c")
                by_address = {cell.get("r"): cell for cell in cells}
                _require(len(by_address) == len(cells))
                if any(c.find("{*}f") is not None or c.get("t") == "e" for c in cells):
                    continue
                a, b, d = [_literal(by_address.get(f"{col}{n}"), shared) for col in (name, seat, code)]
                prior = pairs[pos]
                if a == prior["name_cell"] and d == prior["fiscal_cell"] and _clean(b):
                    item = _cell(pos, a, d, columns=[name, code], proof="literal_sheet_xml")
                    if item:
                        yield item


class Page(NamedTuple):
    width: float
    height: float
    words: list


def _poppler(raw, pages):
    """No document path in argv, stdout or secret-bearing environment."""
    _require(raw.startswith(b"%PDF-") and len(raw) <= 8_000_000 and 0 < pages <= 400)
    with TemporaryFile() as out:
        subprocess.run(["pdftotext", "-bbox", "-enc", "UTF-8", "-", "-"],
                       input=raw, stdout=out, stderr=subprocess.DEVNULL,
                       env=SAFE_ENV, check=True, timeout=60)
        _require(0 < out.tell() <= 50_000_000)
        out.seek(0)
        tree = ET.parse(out)
    results = []
    for node in tree.findall(".//{*}page"):
        width, height = float(node.get("width")), float(node.get("height"))
        _require(0 < width <= 5000 and 0 < height <= 5000)
        words = []
        for word in node.findall(".//{*}word"):
            x, y, z, t = (float(word.get(k)) for k in ("xMin", "yMin", "xMax", "yMax"))
            _require(all(math.isfinite(v) for v in (x, y, z, t)) and len(words) < 20000)
            words.append(dict(text=word.text or "", x0=x, top=y, x1=z, bottom=t))
        results.append(Page(width, height, words))
    _require(len(results) == pages)
    return results


def _rectangle(words, page):
    if not words:
        return None
    box = (min(w["x0"] for w in words), min(w["top"] for w in words),
           max(w["x1"] for w in words), max(w["bottom"] for w in words))
    x, y, z, t = (round(n * 1000) for n in box)
    if 0 <= x < z <= round(page.width * 1000) and 0 <= y < t <= round(page.height * 1000):
        return [x, y, z, t]


def _text(words):
    ordered = sorted(words, key=lambda w: (round(w["top"] / 2), w["x0"]))
    return _clean(" ".join(w["text"] for w in ordered))


def _inside(page, box):
    left, top, right, bottom = box
    return [w for w in page.words if left <= (w["x0"] + w["x1"]) / 2 < right
            and top <= (w["top"] + w["bottom"]) / 2 < bottom]


def _box_pair(page, names, ids):
    if not names or len(ids) != 1:
        return
    a, b = _rectangle(names, page), _rectangle(ids, page)
    if a and b and a[2] <= b[0]:
        yield _text(names), ids[0]["text"].strip(), [a, b]


def _bands(key, page):
    """Rebuild anchors from the independent words, never from their ordinal."""
    from white_list_archive.parsers import (
        avellino_positioned as av, roma_positioned as rm, udine_positioned as ud,
    )
    words = page.words
    if key == "viterbo-applicants":
        labels = [w for w in words if w["text"].casefold() in ("ragionesociale", "sociale")]
        stops = [w for w in words if w["text"].casefold() == "indirizzo"]
        ids = [w for w in words if review.cells.valid_number(w["text"])
               or review.cells.valid_cf(w["text"].upper())]
        if len(labels) == len(stops) == 1:
            label = labels[0]
            names = [w for w in words if label["x1"] + 5 <= w["x0"] < 450
                     and label["top"] - 4 <= w["top"] < stops[0]["top"] - 5]
            # One labelled company block per page, with its own fiscal field.
            if names and len(ids) == 1:
                a, b = _rectangle(names, page), _rectangle(ids, page)
                if a and b and (a[3] < b[1] or a[2] <= b[0]):
                    yield _text(names), ids[0]["text"], [a, b]
        return
    if key == "roma-applicants":
        starts, _ = rm._row_starts(words, listed=False)
        limits = [(top - 3, starts[i+1] - 3 if i+1 < len(starts) else 540)
                  for i, top in enumerate(starts)]
        name_band, id_band = (0, 168), (325, 426)
    elif key == "udine-listed":
        starts = ud._listed_identifier_anchors(words)
        sections = ud._section_headings(words)
        limits = [ud._row_bounds(y, starts, i, sections, page.height) for i, y in enumerate(starts)]
        name_band, id_band = (45, 235), (490, 605)
    else:
        _require(key == "avellino-listed")
        anchors = sorted((a for a in av._date_spans(words)
                          if av._LISTED.anchor_x_min <= a["x0"] < av._LISTED.anchor_x_max),
                         key=lambda a: a["top"])
        _require(not any(b["top"] - a["top"] < 4 for a, b in zip(anchors, anchors[1:])))
        limits = av._row_bounds(anchors, page.height)
        name_band, id_band = (100, 260), (260, 320)
    for lower, upper in limits:
        def select(band):
            def hit(w):
                x = w["x0"] if key == "roma-applicants" else (w["x0"] + w["x1"]) / 2
                y = (w["top"] + w["bottom"]) / 2 if key == "avellino-listed" else w["top"]
                return band[0] <= x < band[1] and lower <= y < upper
            return [w for w in words if hit(w)]
        yield from _box_pair(page, select(name_band), select(id_band))


def _glyphs(key, page):
    observations = defaultdict(list)
    counts = Counter()
    for name, fiscal, boxes in _bands(key, page):
        observations[name, fiscal].append(boxes)
        counts.update(tuple(box) for box in boxes)
    return {sig: rows[0] for sig, rows in observations.items()
            if len(rows) == 1 and all(counts[tuple(b)] == 1 for b in rows[0])}


def _overlap(a, b):
    # Each edge must agree within three points. Small words must also overlap.
    return (all(abs(x-y) <= 3000 for x, y in zip(a, b, strict=True))
            and max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3]))


def _geometry(key, primary, pages, pairs, checks):
    # Both measurements must be unique on the same page and at the same spot.
    # The order of the two readers never resolves a collision.
    source = defaultdict(list)
    for pos, item in pairs.items():
        source[pos[0], _clean(item["name_cell"]), item["fiscal_cell"].strip()].append(pos)
    for p, (page, other) in enumerate(zip(primary, pages, strict=True), 1):
        if abs(page.width - other.width) > 1 or abs(page.height - other.height) > 1:
            checks["different_geometry_pages"] += 1
            continue
        left, right = _glyphs(key, page), _glyphs(key, other)
        for signature, boxes in left.items():
            previous = source.get((p, *signature), ())
            if len(previous) != 1 or signature not in right:
                continue
            if not all(_overlap(a, b) for a, b in zip(boxes, right[signature], strict=True)):
                checks["misaligned"] += 1
                continue
            item = pairs[previous[0]]
            result = _cell(previous[0], item["name_cell"], item["fiscal_cell"],
                           boxes=boxes, proof="page_and_poppler_glyphs")
            if result:
                yield result


def _primary(key, raw):
    x, y = (2, 3) if key == "avellino-listed" else (1, 2)
    with pdfplumber.open(BytesIO(raw)) as doc:
        for page in doc.pages:
            words = page.extract_words(x_tolerance=x, y_tolerance=y, keep_blank_chars=False,
                                       use_text_flow=False)
            page.close()
            yield Page(page.width, page.height, words)


def _frame(cells):
    if len(cells) != 7 or any(c is None for c in cells):
        return None
    if (any(not (0 <= x < z and 0 <= y < t) for x, y, z, t in cells)
            or any(abs(a[2] - b[0]) > 1 for a, b in zip(cells, cells[1:]))
            or any(abs(c[k] - cells[0][k]) > 1 for c in cells for k in (1, 3))):
        return None
    return tuple(c[0] for c in cells) + (cells[-1][2],)


def _same_frame(a, b):
    return a and b and all(abs(x - y) <= 1.5 for x, y in zip(a, b, strict=True))


def _grid(key, raw, pages, pairs, held, counts):
    """Check all grids. Only an observed and independently read header enables a frame."""
    applicant = key == "perugia-applicants"
    role = "applicant" if applicant else "listed"
    expected = (7, 0, 3, 5, None) if applicant else (7, 0, 3, 4, 5)
    active, total = None, 0
    with pdfplumber.open(BytesIO(raw)) as doc:
        for p, (page, other) in enumerate(zip(doc.pages, pages, strict=True), 1):
            try:
                tables = page.find_tables()
                if not tables:
                    active = None
                if abs(page.width - other.width) > 1 or abs(page.height - other.height) > 1:
                    active = None
                    counts["different_geometry_pages"] += 1
                    continue
                title = _text([w for w in other.words if w["top"] < other.height * .18]).casefold()
                conflict = not applicant and re.search(r"\b(?:richiedenti|richieste|istanze)\b", title)
                if conflict:
                    active = None
                    counts["conflicting_pages"] += 1
                for t, table in enumerate(tables, 1):
                    for r, (raw_row, geo) in enumerate(zip(table.extract(), table.rows, strict=True), 1):
                        total += 1
                        _require(total <= 12000)
                        pos = (p, t, r)
                        row = list(map(_clean, raw_row))
                        frame = _frame(geo.cells)
                        header = review.pdf.explicit_header(row, role)
                        if (header or review.cells.columns(row) or any(
                                review.cells.label(c) in {"ragionesociale", "codicefiscale",
                                                          "denominazione", "partitaiva"} for c in row)
                                or review.pdf.explicit_header(row, "listed" if applicant else "applicant")):
                            active = None
                            if not frame or conflict:
                                continue
                            # The previously pinned November applicant contract also
                            # verifies request clues on every page, exact header and 7 cells.
                            approved = (header == expected or applicant and pos == (1, 1, 1)
                                        and review.cells.columns(row) == (7, 0, 3))
                            check = (0, 1, 3, 5) if applicant else (0, 1, 3, 4, 5)
                            seat = review.cells.label(row[1])
                            approved = approved and (seat == "sede" or seat.startswith("sedelegale"))
                            if approved and all(row[i] and review.cells.label(row[i]) ==
                                                review.cells.label(_text(_inside(other, geo.cells[i])))
                                                for i in check):
                                active = pos, frame
                                counts["confirmed_headers"] += 1
                            continue
                        if not any(row) or not active:
                            continue
                        if not _same_frame(frame, active[1]):
                            if frame:
                                active = None
                            counts["different_frame"] += 1
                            continue
                        if pos not in pairs and (applicant or held.get(pos) != "layout"):
                            continue
                        counts["aligned_rows"] += 1
                        begin = review.pdf._calendar(row[expected[3]], key.split("-")[0])
                        end = begin if applicant else review.pdf._calendar(row[5], key.split("-")[0])
                        if not row[1] or not begin or not end or begin > end:
                            continue
                        # Require both readers to find the literal seat and dates in
                        # the same row. Never repair, reorder or concatenate codes.
                        check = (1, 5) if applicant else (1, 4, 5)
                        if not all(row[i] == _text(_inside(other, geo.cells[i])) for i in check):
                            continue
                        words = [_inside(other, geo.cells[i]) for i in (0, 3)]
                        if any(w["x0"] < geo.cells[i][0] - 1 or w["x1"] > geo.cells[i][2] + 1
                               for i, group in zip((0, 3), words, strict=True) for w in group):
                            continue
                        match = list(_box_pair(other, *words))
                        if not match or match[0][:2] != (row[0], row[3]):
                            continue
                        item = _cell(pos, raw_row[0], raw_row[3], columns=[1, 4], header=active[0],
                                     proof="grid_and_poppler_glyphs")
                        if item:
                            yield item
            finally:
                page.close()


def _inspect(key, raw, pages):
    """No personal fields or classifications are retained from an unconfirmed document."""
    from white_list_archive.parsers.legacy_applicant_candidates import directory_clues
    counters = Counter()
    pdf_text, second_text = [], []
    with pdfplumber.open(BytesIO(raw)) as pdf:
        for page, independent in zip(pdf.pages, pages, strict=True):
            text, other = page.extract_text() or "", _text(independent.words)
            pdf_text.append(text)
            second_text.append(other)
            for label, pattern in (
                ("white_list_pages", r"\bwhite\s*list\b"),
                ("business_pages", r"ragione\s+sociale|denominazione"),
                ("fiscal_pages", r"codice\s+fiscale|partita\s+iva|c\.?\s*f\.?[/ ]+p\.?\s*i"),
                ("listing_pages", r"\biscrizion|elenco.{0,80}iscritt"),
                ("request_pages", r"\brichiedent|presentazione\s+istanza"),
            ):
                if all(re.search(pattern, part, re.I) for part in (text, other)):
                    counters[label] += 1
            for table in page.extract_tables():
                for raw_row in table:
                    row = list(map(_clean, raw_row))
                    counters[f"width_{len(row)}"] += 1
                    counters["paired_labels"] += int(bool(review.cells.columns(row)))
                    counters["dated_labels"] += int(any(review.pdf.explicit_header(row, role)
                                                        for role in ("listed", "applicant")))
            page.close()
    if key == "parma-operational":
        counters["directory_agreement"] = int(all(directory_clues(" ".join(parts))
                                                   for parts in (pdf_text, second_text)))
    return counters


def _measure(key, raw, pairs, held, profile):
    checks = Counter()
    if key in SHEETS:
        found = _workbook(key, raw, pairs)
    else:
        pages = _poppler(raw, profile["pages"])
        if key in DIAGNOSTIC:
            _require(not pairs)
            return [], _inspect(key, raw, pages)
        if key in GRID:
            found = _grid(key, raw, pages, pairs, held, checks)
        else:
            _require(key in BANDS)
            found = _geometry(key, _primary(key, raw), pages, pairs, checks)
    evidence = {}
    for item in found:
        pos = item["position"]
        _require(pos not in evidence)
        if pos in pairs:
            _require(all(pairs[pos][k] == item[k] for k in ("name_cell", "fiscal_cell")))
        else:
            _require(key in {"trento-listed", "perugia-listed"} and held.get(pos) == "layout")
        evidence[pos] = item
    return [evidence[k] for k in sorted(evidence)], checks


def _retain(store, snapshot):
    """Previous readback or a create-only write with complete readback. Never overwrite."""
    raw = json.dumps(snapshot, sort_keys=True, ensure_ascii=False, allow_nan=False,
                     separators=(",", ":")).encode()
    _require(0 < len(raw) <= 10_000_000)
    digest = sha256(raw).hexdigest()
    key = f"history/v1/observations/{digest}.json.gz"
    try:
        stream = store.client.get_object(Bucket=store.config.bucket, Key=key)["Body"]
    except Exception as exc:
        if str(getattr(exc, "response", {}).get("Error", {}).get("Code")) not in (
                "NoSuchKey", "NotFound", "404"):
            raise
        _require(save_snapshot(store, snapshot) == digest)
        return digest, False
    with closing(stream), gzip.GzipFile(fileobj=stream) as f:
        _require(f.read(len(raw) + 1) == raw)
    return digest, True


def _check_cohort(cases):
    _require(len(cases) == len(PINS) == 13 and {c[:2] for c in cases} == PINS.keys()
             and len({c[3]["document_sha256"] for c in cases}) == 13)
    for shard, index, job, identity, stage in cases:
        key = job["config"]["source_key"]
        pin = PINS[shard, index]
        _require(key in SHEETS.keys() | GRID | BANDS | DIAGNOSTIC
                 and review.HOLDS[shard][index] == (key, stage)
                 and identity["source_series_hypothesis"] == key
                 and identity["document_sha256"] == pin.sha and identity["document_bytes"] == pin.size)


def _process(store, case, retain, row):
    shard, index, job, identity, stage = case
    key = identity["source_series_hypothesis"]
    pin = PINS[shard, index]
    row["phase"] = "receipt_or_original"
    raw, receipt = _input(store, case)
    row["phase"] = "reproduce"
    _reproduce(job, raw, stage)
    row["phase"] = "profile"
    pairs, held, profile = _baseline(job, raw, pin)
    row["phase"] = "independent_read"
    evidence, checks = _measure(key, raw, pairs, held, profile)
    confirmed = sum(cell["position"] in pairs for cell in evidence)
    additional = len(evidence) - confirmed
    _require(0 <= confirmed <= pin.pairs and 0 <= additional <= pin.held)
    row.update(prior=pin.pairs, prior_held=pin.held, confirmed=confirmed, additional=additional,
               disputed=pin.pairs - confirmed, unresolved=pin.held - additional,
               checks=dict(checks), retained=0)
    if evidence and retain:
        row["phase"] = "private_readback"
        # Run SHA belongs in the aggregate report. The immutable address depends
        # only on method version, the frozen lineage and agreed physical cells.
        snapshot = dict(schema_version=1, method="private_cell_agreement_52421045221_v1",
                        prior_revision=review.CODE, robot_state=review.STATE, run=52421045221,
                        attempt=1, job=review.WINDOWS[shard][0], lookup=index, hypothesis=key,
                        reviewed_job=162185863926, reviewed_profile=pin.profile,
                        capture_id=job["capture"]["capture_id"], document_sha256=pin.sha, **receipt,
                        publication_approved=False, edition_verified=False, binding_approved=False,
                        cells=evidence)
        row["snapshot"], row["reused"] = _retain(store, snapshot)
        row["retained"] = len(evidence)
    row["phase"] = "complete"


def audit(store, cases, *, retain=False):
    """Read-only default. Failure of an independent document cannot promote the rest."""
    _check_cohort(cases)
    outcomes = []
    for case in cases:
        shard, index = case[:2]
        row = dict(job=review.WINDOWS[shard][0], lookup=index, hypothesis=review.HOLDS[shard][index][0])
        try:
            _process(store, case, retain, row)
        except Exception:
            row["failed"] = True
        outcomes.append(row)
    totals = {k: sum(row.get(k, 0) for row in outcomes)
              for k in ("prior", "prior_held", "confirmed", "additional", "disputed", "unresolved", "retained")}
    return dict(run=52421045221, attempt=1, attempted=len(cases), failures=sum(bool(row.get("failed"))
                for row in outcomes), snapshots=sum("snapshot" in row for row in outcomes),
                verified=sum(r["phase"] != "receipt_or_original" for r in outcomes),
                reproduced=sum(r["phase"] not in ("receipt_or_original", "reproduce") for r in outcomes),
                measured=sum(r["phase"] in ("private_readback", "complete") for r in outcomes),
                without_agreement=sum(r.get("prior", 0) > 0 and not r["confirmed"] and not r["additional"]
                                      for r in outcomes),
                reused=sum(bool(row.get("reused")) for row in outcomes), outcomes=outcomes,
                promotions=0, bindings=0, **totals)


def _revision():
    sha = os.environ["GITHUB_SHA"]
    _require(review._trusted(MARKER) and os.environ["GITHUB_REPOSITORY"] == REPOSITORY)
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    _require(event["ref"] == "refs/heads/main" and event["repository"]["full_name"] == REPOSITORY
             and event["after"] == sha and event["head_commit"]["message"].split().count(MARKER) == 1)
    revisions = subprocess.check_output(["git", "rev-parse", "HEAD", "refs/remotes/origin/main"],
                                        timeout=10, stderr=subprocess.DEVNULL, env=SAFE_ENV)
    _require(revisions.decode("ascii").splitlines() == [sha, sha])
    return sha


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    label = "candidate_recovery_52421045221"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            revision = _revision()
            cases = review.cohort()
            cfg = StoreConfig.from_env()
            result = audit(EvidenceStore(client_for(cfg), cfg), cases, retain=True)
            result["revision"] = revision
            message = json.dumps(result, sort_keys=True)
            _require(len(message) <= 16000)
            success = (not result["failures"] and result["attempted"] == 13
                       and result["verified"] == result["reproduced"] == result["measured"] == 13
                       and result["snapshots"] + result["without_agreement"] == 11
                       and result["prior"] == result["confirmed"] + result["disputed"] == 7959
                       and result["prior_held"] == result["additional"] + result["unresolved"] == 5933
                       and result["retained"] == result["confirmed"] + result["additional"]
                       and result["bindings"] == result["promotions"] == 0)
    except Exception:
        print(label, "unavailable")
        return 1
    finally:
        logging.disable(previous)
    print(label, message)
    return int(not success)


if __name__ == "__main__":
    raise SystemExit(main() if not sys.argv[1:] else 1)
