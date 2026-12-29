"""Private confirmation of four physical profiles from 52393971951-1.

The fifth input belongs to #990. Never rebind receipts, qualify a population
or emit a cell. Only the protected entry point requests immutable retention.
"""
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
import gzip
from hashlib import sha256
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace
from typing import NamedTuple
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import review_five_candidates as review
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.storage.private_observations import save_snapshot


MARKER = "[retain-five-52393971951]"
REPOSITORY = "colazeta/italian-anti-mafia-whitelist"
REVIEWED = "433fa04d89a2592f56b422ee9bb1d3090759c182"
METHOD = "private_cell_agreement_52393971951_v1"
MAX_BYTES = 10_000_000
EXAMINED, PRIOR = 3341, 3043
SHEETS = {"sassari-combined": (1, 2, 3), "catania-listed": (1, 2, 4, 5)}


class Pin(NamedTuple):
    size: int
    sha: str
    profile: str


# The last digest covers the complete outcome from 52436807772 / 162209821386,
# including lookup, refusal, line numbers, physical counts and hold reasons.
PINS = {
    (0, 14): Pin(162784,
        "56d9d5109e24c72041456a618d8e9bcee6a88342f2d30b921a4de14bd8d9fc98",
        "34a8882f4239337269ede00bd06ad8a2c490558abc94f5933a28f1059bec1718"),
    (0, 15): Pin(207114,
        "6ba5cc72bacfdd634a7d5a6602b4c248b27f314dc5eb711eee636bbbe8ff9ebd",
        "ed93951f618f31c71f95c6e715222f7ce7373a5cb3926039af82b88052a099e9"),
    (0, 17): Pin(739491,
        "d7966c76c90f3f094212938e8b80d467b2f0a837b9154325e48da1b578d159e0",
        "6c0a28d128209e9a3d6fd61f96e57e3f40aebf9f68916b94a92937c5b28a22e8"),
    (1, 13): Pin(1554304,
        "12dfe13e3b35e8d43553aff07009d2ab1bde6dc850162c49cbbe522d73365252",
        "ec419fe8b9984060296d703baba2031aa2402a966ffa07605d147b893ba5d00c"),
}
# Reviewed map from exact input digest to immutable snapshot digest. No
# individual evidence was written by the original measurement. Once pinned,
# a missing or damaged snapshot is a failure, never a request to recreate it.
RETAINED = {}


def _require(ok):
    if not ok:
        raise ValueError("Unconfirmed physical evidence")


def _targets(cases):
    _require([c[:2] for c in cases] == list(review.TARGETS)
             and list(PINS) == [k for k in review.TARGETS if k != (0, 12)]
             and len({v.sha for v in PINS.values()}) == 4
             and RETAINED.keys() <= {v.sha for v in PINS.values()})
    targets = [c for c in cases if c[:2] in PINS]
    for shard, index, job, identity in targets:
        pin = PINS[shard, index]
        source = review.TARGETS[shard, index][0]
        _require(source in SHEETS.keys() | {"viterbo-listed", "ancona-combined"}
                 and identity["source_series_hypothesis"] == job["config"]["source_key"] == source
                 and identity["document_sha256"] == pin.sha and identity["document_bytes"] == pin.size
                 and identity["publication_approved"] is False)
    return targets


def _input(store, case, pin):
    """Keep the two hashes of the verified refusal, without a second GET."""
    key = review.queue._key(case[3])
    hashes = {}

    def read(**kwargs):
        response = store.client.get_object(**kwargs)
        if kwargs["Key"] != key:
            return response
        with closing(response["Body"]) as stream:
            raw = stream.read(review.queue.MAX_RECORD_BYTES + 1)
        _require(not hashes and len(raw) <= review.queue.MAX_RECORD_BYTES)
        proof = json.loads(raw)
        hashes.update(refusal=proof["payload_sha256"], capture_manifest_sha256=proof["capture_manifest_sha256"])
        return dict(response, Body=BytesIO(raw))

    client = SimpleNamespace(head_object=store.client.head_object, get_object=read)
    view = SimpleNamespace(client=client, config=store.config, read_verified=store.read_verified)
    body = review.verified_bytes(view, *case)
    _require(hashes and len(body) == pin.size and sha256(body).hexdigest() == pin.sha)
    return body, hashes


def _baseline(case, raw, diagnosis, pin):
    """Rebuild the exact aggregate and keep the original candidate cells in memory."""
    shard, index = case[:2]
    key, stage, _ = review.TARGETS[shard, index]
    if key in SHEETS:
        out = review.sassari(raw) if key == "sassari-combined" else review.catania(raw)
    else:
        out = review.inspect_pdf(key, raw)
    pairs = {r["position"]: r for r in out.rows if review.literal_name(r["name_cell"])}
    reasons = Counter(reason for _, reason in out.held)
    reasons["mixed_name"] += len(out.rows) - len(pairs)
    positions = [r["position"] for r in out.rows] + [loc for loc, _ in out.held]
    _require(out.seen and len(out.seen) == len(positions) and set(positions) == out.seen)
    profile = dict(job=review.WINDOWS[shard][0], lookup=index, stage=stage, hypothesis=key,
                   diagnosis=diagnosis, profile=dict(out.counts), pairs=len(pairs), held=reasons.total(),
                   examined=len(positions), reasons=dict(+reasons))
    _require(review.queue._digest(profile) == pin.profile)
    return pairs, profile


def _xml(book, path):
    body = book.read(path)
    _require(not re.search(r"<!\s*(DOCTYPE|ENTITY)", body.decode("utf-8-sig"), re.I))
    return ET.fromstring(body)


def _literal(cell, shared, *, sector=False):
    """Only literal text. Only the independent sector check may read a number."""
    if cell is None or cell.find("{*}f") is not None:
        return None
    kind = cell.get("t", "n")
    if kind == "inlineStr":
        node, = cell.findall("{*}is")
    elif kind == "s":
        index, = cell.findall("{*}v")
        _require(re.fullmatch(r"[0-9]+", index.text) and int(index.text) < len(shared))
        node = shared[int(index.text)]
    elif sector and kind == "n":
        value, = cell.findall("{*}v")
        return value.text
    else:
        return None
    if node.find(".//{*}rPh") is not None:
        return None
    return "".join(t.text or "" for t in node.findall(".//{*}t"))


def _sheet(book, number, count):
    """Resolve the actual relationship. Sheet order alone is insufficient."""
    pages = _xml(book, "xl/workbook.xml").findall("{*}sheets/{*}sheet")
    rels = _xml(book, "xl/_rels/workbook.xml.rels")
    _require(len(pages) == count and 1 <= number <= count <= 10)
    sheet = pages[number - 1]
    _require(sheet.get("state", "visible") == "visible")
    rid, = [v for k, v in sheet.attrib.items() if k.endswith("}id")]
    rel, = [r for r in rels if r.get("Id") == rid]
    _require(rel.get("Type").endswith("/worksheet") and rel.get("TargetMode", "Internal") == "Internal")
    path = rel.get("Target")
    path = path[1:] if path.startswith("/") else "xl/" + path
    _require(re.fullmatch(r"xl/worksheets/[^/]+\.xml", path))
    return _xml(book, path)


def _hidden(element, attr="hidden"):
    return element.get(attr, "0").lower() not in ("0", "false", "off")


def _workbook(key, raw, pairs, profile):
    """Read the OpenXML cells independently. Never consult a formula cache."""
    from openpyxl.utils.cell import coordinate_to_tuple, range_boundaries
    from white_list_archive.parsers import sassari_openxml as sassari

    if not pairs:
        return
    number, = {s for s, _ in pairs}
    columns = SHEETS[key]
    catania = key == "catania-listed"
    with ZipFile(BytesIO(raw)) as book:
        _require(len(book.namelist()) == len(set(book.namelist())) <= 500
                 and sum(v.file_size for v in book.infolist()) <= 40_000_000)
        root = _sheet(book, number, 1 if catania else profile["sheets"])
        shared = (_xml(book, "xl/sharedStrings.xml").findall("{*}si")
                  if "xl/sharedStrings.xml" in book.namelist() else [])
    for col in root.findall("{*}cols/{*}col"):
        _require(not _hidden(col) or not any(int(col.get("min")) <= j <= int(col.get("max")) for j in columns))
    _require(not any(_hidden(s, "zeroHeight") for s in root.findall("{*}sheetFormatPr")))
    blocked = set()
    for merge in root.findall("{*}mergeCells/{*}mergeCell"):
        start, top, end, bottom = range_boundaries(merge.get("ref"))
        _require(1 <= top <= bottom <= 1_048_576 and 1 <= start <= end <= 16_384)
        if any(start <= j <= end for j in columns):
            blocked.update(range(top, min(bottom, 12000) + 1))
    rows = {}
    previous = 0
    for row in root.findall("{*}sheetData/{*}row"):
        i = int(row.get("r"))
        _require(previous < i <= 1_048_576)
        previous = i
        if _hidden(row):
            blocked.add(i)
        if i > 25 and (number, i) not in pairs:
            continue
        cells = {}
        for cell in row.findall("{*}c"):
            r, j = coordinate_to_tuple(cell.get("r"))
            _require(r == i and j not in cells)
            cells[j] = cell
        rows[i] = cells
    if catania:
        labels = review.catania_candidate.HEADERS["listed"]
        header, = [i for i, row in rows.items() if i <= 10 and all(
            _clean(_literal(row.get(j + 1), shared)).upper() == label for j, label in labels.items())]
    else:
        prefix = [tuple(_literal(rows.get(i, {}).get(j), shared) for j in range(1, 19)) for i in range(1, 26)]
        header = sassari._find_header(prefix)[0] + 1
    _require(header not in blocked)
    for pos, pair in pairs.items():
        i = pos[1]
        if i in blocked or i <= header:
            continue
        row = rows[i]
        if catania and review.catania_candidate._sectors(_literal(row.get(4), shared, sector=True))[1]:
            continue
        if (_literal(row.get(1), shared) == pair["name_cell"] and _clean(_literal(row.get(2), shared))
                and _literal(row.get(columns[-1]), shared) == pair["fiscal_cell"]):
            yield dict(pair, columns=[1, columns[-1]], header=[number, header], proof="literal_openxml")


def _box(words):
    return (min(w["x0"] for w in words), min(w["top"] for w in words),
            max(w["x1"] for w in words), max(w["bottom"] for w in words))


def _reference(rect):
    """Top-left page origin. Integer thousandths of a PDF point."""
    return [round(v * 1000) for v in rect]


def _bands(words, pair):
    v = review.viterbo_pages
    try:
        start, end = [v._unique(words, k, pair["position"][0]) for k in ("RagioneSociale", "Indirizzo")]
    except RuntimeError:
        return None
    left, top, right, bottom = start["x1"] + 5, start["top"] - 4, 450, end["top"] - 5
    name = [w for w in words if left <= w["x0"] < right and top <= w["top"] < bottom]
    code = [w for w in words if w["text"] == pair["fiscal_cell"]]
    if (len(code) != 1 or not name or any(w["x1"] > right or w["bottom"] > bottom for w in name)
            or v._band(words, x_min=left, x_max=right, y_min=top, y_max=bottom) != pair["name_cell"]):
        return None
    return _box(name), _box(code)


def _viterbo(page, other, pair, pages):
    """Three readers, one unambiguous fiscal label and two bounded word groups."""
    p, = pair["position"]
    markers = review._listed_markers(page.extract_text(layout=True, x_tolerance=1, y_tolerance=2), p, pages)
    if (isinstance(markers, str) or markers[0] != pair["fiscal_cell"]
            or markers != review._listed_markers(other.get_text("text", sort=True), p, pages)):
        return
    words = [dict(x0=x, top=y, x1=r, bottom=b, text=text)
             for x, y, r, b, text, *_ in other.get_text("words")]
    first = _bands(review.viterbo_pages._words(page), pair)
    second = _bands(words, pair)
    if not first or not second:
        return
    for primary, independent in zip(first, second, strict=True):
        x, y, r, b = primary
        u, v, s, t = independent
        if (not (0 <= x < r <= page.width and 0 <= y < b <= page.height
                 and 0 <= u < s <= other.rect.width and 0 <= v < t <= other.rect.height
                 and max(x, u) < min(r, s) and max(y, v) < min(b, t))
                or any(abs(a - c) > 3 for a, c in zip(primary, independent, strict=True))):
            return
    yield dict(pair, name_box=_reference(first[0]), fiscal_box=_reference(first[1]), proof="page_bands")


def _ancona(page, text, pairs):
    """The same complete boxes used by PDFium must agree in MuPDF."""
    header = review.ancona_combined._HEADER
    matches = []
    for t, table in enumerate(page.find_tables(), 1):
        rows = table.extract()
        if rows and tuple(_clean(c).casefold() for c in rows[0]) == header:
            matches.append((t, table, rows))
    (t, table, rows), = matches
    boxes = [row.cells for row in table.rows]
    _require(len(boxes) == len(rows) and len(boxes[0]) == 9 and all(boxes[0]))
    if tuple(_clean(text.extractTextbox(b)).casefold() for b in boxes[0]) != header:
        return
    for pair in pairs:
        p, i = pair["position"]
        row, frame = rows[i - 1], boxes[i - 1]
        _require(i > 1 and len(frame) == len(row) == 9 and all(frame)
                 and row[0] == pair["name_cell"] and row[3] == pair["fiscal_cell"]
                 and all(b[::2] == h[::2] and b[1::2] == frame[0][1::2]
                         for b, h in zip(frame, boxes[0], strict=True)))
        if (not _clean(row[1]) or any(_clean(text.extractTextbox(frame[j])) != _clean(row[j])
                                      for j in (0, 1, 3))):
            continue
        yield dict(pair, table=t, columns=[1, 4], header=[p, t, 1], name_box=_reference(frame[0]),
                   fiscal_box=_reference(frame[3]), proof="grid_cells")


def _pdf(key, raw, pairs, profile):
    import pymupdf
    by_page = {}
    for pos, pair in pairs.items():
        by_page.setdefault(pos[0], []).append(pair)
    with review.pdfplumber.open(BytesIO(raw)) as pdf, pymupdf.open(stream=raw, filetype="pdf") as doc:
        _require(not doc.needs_pass and len(pdf.pages) == len(doc) == profile["pages"]
                 and by_page.keys() <= set(range(1, len(doc) + 1)))
        for p, group in by_page.items():
            page, other = pdf.pages[p - 1], doc[p - 1]
            try:
                _require(not page.rotation and not other.rotation and other.rect.x0 == other.rect.y0 == 0
                         and abs(page.width - other.rect.width) <= .25 and abs(page.height - other.rect.height) <= .25)
                if key == "viterbo-listed":
                    pair, = group
                    yield from _viterbo(page, other, pair, len(doc))
                else:
                    _require(key == "ancona-combined")
                    yield from _ancona(page, other.get_textpage(), group)
            finally:
                page.close()


def _confirm(key, raw, pairs, profile):
    read = _workbook if key in SHEETS else _pdf
    agreed = {}
    for item in read(key, raw, pairs, profile):
        pos = item["position"]
        _require(pos not in agreed and pos in pairs and all(
            item[k] == pairs[pos][k] for k in ("name_cell", "fiscal_cell")))
        _check_reference(key, item, profile)
        agreed[pos] = item
    return [agreed[pos] for pos in sorted(agreed)]


def _check_reference(key, item, profile):
    fields = {"position", "proof", "name_cell", "fiscal_cell"}
    pos = item["position"]
    _require(all(type(i) is int and i > 0 for i in pos))
    if key in SHEETS:
        sheet, row = pos
        header_sheet, header_row = item["header"]
        _require(item.keys() == fields | {"columns", "header"} and item["proof"] == "literal_openxml"
                 and all(type(i) is int for i in item["header"] + item["columns"])
                 and sheet == header_sheet <= profile.get("sheets", 1) and 1 <= header_row <= 25
                 and header_row < row <= 12000 and item["columns"] == [1, SHEETS[key][-1]]
                 and (key != "catania-listed" or (sheet == 1 and header_row <= 10 and row <= 10000)))
        return
    fields |= {"name_box", "fiscal_box"}
    _require(pos[0] <= profile["pages"])
    for box in (item["name_box"], item["fiscal_box"]):
        x, y, r, b = box
        _require(all(type(v) is int for v in box) and 0 <= x < r <= 5_000_000 and 0 <= y < b <= 5_000_000)
    if key == "viterbo-listed":
        _require(item.keys() == fields and item["proof"] == "page_bands" and len(pos) == 1)
    else:
        p, i = pos
        _require(key == "ancona-combined" and item.keys() == fields | {"columns", "header", "table"}
                 and item["proof"] == "grid_cells" and item["columns"] == [1, 4]
                 and all(type(i) is int for i in item["header"] + item["columns"])
                 and type(item["table"]) is int and item["table"] > 0 and 1 < i <= profile["table_rows"]
                 and item["header"] == [p, item["table"], 1]
                 and item["name_box"][1::2] == item["fiscal_box"][1::2]
                 and item["name_box"][2] <= item["fiscal_box"][0])


def _read(store, digest, *, missing_ok=False):
    _require(re.fullmatch(r"[a-f0-9]{64}", digest))
    key = f"history/v1/observations/{digest}.json.gz"
    try:
        stream = store.client.get_object(Bucket=store.config.bucket, Key=key)["Body"]
    except Exception as exc:
        if missing_ok and str(getattr(exc, "response", {}).get("Error", {}).get("Code")) in (
                "NoSuchKey", "NotFound", "404"):
            return None
        raise
    with closing(stream), gzip.GzipFile(fileobj=stream) as f:
        raw = f.read(MAX_BYTES + 1)
    _require(0 < len(raw) <= MAX_BYTES and sha256(raw).hexdigest() == digest)
    return raw


def _retain(store, payload):
    """Content address independent of the rerun SHA. Never replace evidence."""
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    _require(0 < len(raw) <= MAX_BYTES)
    digest = sha256(raw).hexdigest()
    existing = _read(store, digest, missing_ok=True)
    if existing is not None:
        _require(existing == raw)
        return digest, True
    # Give the standard helper access to exactly one immutable observation.
    # It also verifies the complete readback after a concurrent create.
    target = dict(Bucket=store.config.bucket, Key=f"history/v1/observations/{digest}.json.gz")

    def create(**kwargs):
        body = kwargs.pop("Body")
        _require(kwargs == dict(target, IfNoneMatch="*", ContentType="application/gzip", Metadata={"sha256": digest}))
        with gzip.GzipFile(fileobj=BytesIO(body)) as f:
            _require(f.read(len(raw) + 1) == raw)
        return store.client.put_object(**kwargs, Body=body)

    def read(**kwargs):
        _require(kwargs == target)
        return store.client.get_object(**kwargs)

    client = SimpleNamespace(put_object=create, get_object=read)
    _require(save_snapshot(SimpleNamespace(config=store.config, client=client), payload) == digest)
    return digest, False


def _reuse(store, metadata, pin, digest):
    """A pinned copy must be complete, canonical and from this very receipt."""
    snapshot = json.loads(_read(store, digest))
    _require(review.queue._digest(snapshot) == digest)
    profile, cells = snapshot.pop("baseline"), snapshot.pop("cells")
    _require(review.queue._digest(snapshot) == review.queue._digest(metadata)
             and review.queue._digest(profile) == pin.profile
             and isinstance(cells, list) and 0 < len(cells) <= profile["pairs"])
    key = metadata["hypothesis"]
    checked = review.cells.Evidence()
    for cell in cells:
        _check_reference(key, cell, profile["profile"])
        _require(review.literal_name(cell["name_cell"]))
        checked.add(tuple(cell["position"]), cell["name_cell"], cell["fiscal_cell"])
    _require(len(checked.rows) == len(cells))
    return profile, len(cells)


def _process(store, case, row, retain):
    shard, index, job, _ = case
    target, pin = review.TARGETS[shard, index], PINS[shard, index]
    key = target[0]
    row["phase"] = "receipt_or_original"
    raw, receipt = _input(store, case, pin)
    row["verified"] = 1
    metadata = dict(schema_version=1, method=METHOD, run=52393971951, attempt=1,
                    prior_revision=review.CODE, robot_state=review.STATE, job=review.WINDOWS[shard][0],
                    lookup=index, hypothesis=key, reviewed_revision=REVIEWED, reviewed_job=162209821386,
                    reviewed_profile=pin.profile, capture_id=job["capture"]["capture_id"], **receipt,
                    document_sha256=pin.sha, document_bytes=pin.size, publication_approved=False,
                    binding_approved=False, edition_verified=False)
    if pin.sha in RETAINED:
        row["phase"] = "pinned_readback"
        digest = RETAINED[pin.sha]
        profile, confirmed = _reuse(store, metadata, pin, digest)
        row.update(snapshot=digest, reused=1, preverified=1, retained=confirmed)
    else:
        row["phase"] = "reproduce"
        diagnosis = review.reproduce(job, raw, target)
        row["reproduced"] = 1
        row["phase"] = "profile"
        pairs, profile = _baseline(case, raw, diagnosis, pin)
        row["phase"] = "independent_read"
        cells = _confirm(key, raw, pairs, profile["profile"])
        confirmed = len(cells)
        row["measured"] = 1
        if cells and retain:
            row["phase"] = "private_readback"
            digest, reused = _retain(store, dict(metadata, baseline=profile, cells=cells))
            row.update(snapshot=digest, reused=int(reused), retained=confirmed)
    row.update(phase="complete", prior=profile["pairs"], examined=profile["examined"], held=profile["held"],
               confirmed=confirmed, disputed=profile["pairs"] - confirmed)


def _summary(rows, retain):
    """Never emit per-series counts or one side of a small complementary cell."""
    totals = Counter()
    failures, references = {}, {}
    for k, row in rows.items():
        slot = f"{k[0]}.{k[1]}"
        if row["phase"] != "complete":
            failures[slot] = row["phase"]
            continue
        if "snapshot" in row:
            totals["snapshots"] += 1
            if row["retained"] >= 10:
                references[slot] = row["snapshot"]
        totals.update({k: v for k, v in row.items() if type(v) is int})
        totals["without_agreement"] += not row["confirmed"]
    result = dict(run=52393971951, attempt=1, failures=failures, completed=len(rows)-len(failures),
                  snapshots=totals["snapshots"], reused=totals["reused"], preverified=totals["preverified"],
                  references=references, bindings=0, promotions=0)
    if not failures:
        _require(totals["verified"] == totals["reproduced"] + totals["preverified"] ==
                 totals["measured"] + totals["preverified"] == len(rows) == 4
                 and totals["examined"] == totals["prior"] + totals["held"] == EXAMINED
                 and totals["prior"] == totals["confirmed"] + totals["disputed"] == PRIOR
                 and 0 <= totals["retained"] <= totals["confirmed"]
                 and (not retain or (totals["retained"] == totals["confirmed"]
                                      and totals["snapshots"] + totals["without_agreement"] == 4)))
        result.update({k: totals[k] for k in ("verified", "reproduced", "measured", "examined", "prior",
                                               "held", "without_agreement")})
        counts = ("confirmed", "disputed", "retained")
        masked = any(0 < v < 10 for v in (totals["confirmed"], totals["disputed"], totals["retained"],
                                         totals["confirmed"] - totals["retained"]))
        result.update({k: None if masked else totals[k] for k in counts})
    return result


def _run(store, targets, *, retain):
    rows = {}
    for case in targets:
        row = rows[case[:2]] = {}
        try:
            _process(store, case, row, retain)
        except Exception:
            # Keep completed independent copies. Never log exception contents.
            if row.get("phase") in (None, "complete"):
                row["phase"] = "unavailable"
    return _summary(rows, retain)


def audit(store, cases):
    """Read-only diagnostic entry point for the frozen cohort."""
    return _run(store, _targets(cases), retain=False)


def _revision():
    from review_current_holds import _trusted
    _require(_trusted(MARKER) and os.environ["GITHUB_REPOSITORY"] == REPOSITORY)
    sha = os.environ["GITHUB_SHA"]
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    _require(event["ref"] == "refs/heads/main" and event["repository"]["full_name"] == REPOSITORY
             and event["after"] == sha and event["head_commit"]["message"].split().count(MARKER) == 1)
    safe = dict(timeout=10, stderr=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"})
    revisions = subprocess.check_output(["git", "rev-parse", "HEAD", "refs/remotes/origin/main"], **safe)
    _require(revisions.decode("ascii").splitlines() == [sha, sha])
    review.check_readers()
    subprocess.run(["git", "diff", "--quiet", REVIEWED, "--", "scripts/review_five_candidates.py",
                    "scripts/recover_candidate_cells.py"], check=True, **safe)
    return sha


def _complete(report):
    if report["failures"] or report["completed"] != 4:
        return False
    counts = tuple(report[k] for k in ("confirmed", "disputed", "retained"))
    return (report["verified"] == report["measured"] + report["preverified"]
            == report["reproduced"] + report["preverified"] == 4
            and report["snapshots"] + report["without_agreement"] == 4
            and 0 <= report["preverified"] <= report["reused"] <= report["snapshots"]
            and report["examined"] == report["held"] + report["prior"] == EXAMINED and report["prior"] == PRIOR
            and (counts == (None, None, None) or counts[0] == counts[2] and counts[0] + counts[1] == PRIOR)
            and report["bindings"] == report["promotions"] == 0)


def main():
    label = "candidate_recovery_52393971951"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
            revision = _revision()
            targets = _targets(review.cohort())
            config = StoreConfig.from_env()
            report = _run(EvidenceStore(client_for(config), config), targets, retain=True)
            report["revision"] = revision
            message = json.dumps(report, sort_keys=True)
            _require(len(message) <= 4000)
            success = _complete(report)
    except Exception:
        print(label, "unavailable")
        return 1
    finally:
        logging.disable(previous)
    print(label, message)
    return int(not success)


if __name__ == "__main__":
    raise SystemExit(main() if not sys.argv[1:] else 1)
