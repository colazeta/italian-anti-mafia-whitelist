"""Read-only, two-engine proof of two v1 snapshots in frozen cohort 52385071265-1."""
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import dataclass
import gzip
from hashlib import sha256
from io import BytesIO
from itertools import combinations
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace

if sys.flags.isolated and __name__ == "__main__":
    scripts = Path(__file__).resolve().parent
    sys.path[:0] = [str(scripts), str(scripts.parent / "src")]

import fiscal_pdf_literals as physical
import review_candidate_receipts as prior
from white_list_archive.parsers import roma_positioned as roma
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing import companies, source_positions
from white_list_archive.publishing.companies import valid_number
from white_list_archive.semantic.fiscal_audit import valid_cf


MARKER = "[quarantine-balance]"
REPOSITORY = "colazeta/italian-anti-mafia-whitelist"
SAFE_ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
V1 = "39daee3ecd640c0b4fe31a53e10f4b855bac4a84"
COHORT = "718f43079c6dcdfa32b1320291d7d1fade672b579a3af1df698ee9705796da01"
ROMA = "roma-listed"
PERUGIA = "perugia-applicants"


@dataclass(frozen=True)
class Pin:
    role: str
    size: int
    original: str
    snapshot: str
    retained: int
    held: int


# Originals from the 14 lookups. The immutable snapshots in job 162124489362
# were read back again by job 162164909847. Never replace them with a replay.
PINS = {
    ROMA: Pin("listed", 505167, "44509e55e0554deb54d5910e3420b08272f5c22a6ac616208f6f620711821907",
              "a353114ae7d4884b0a9137b3c5ed77b5ab162a83ea9da3f7acfde2a95fc05d17", 1844, 363),
    PERUGIA: Pin("applicant", 1878756, "3c7e9ef9e52ffbeffdc0fc6585cd5b6779a491477fa6ad0fcc221d768e1a3584",
                 "88b992ecf231a3678df7740f8c06c66cf9faf78c76b079e3fa0707de3cff6e31", 1035, 236),
}
RETAINED = ("corroborated", "review")
HELD = ("additional_literal", "pair_only_anchor_review", "short_digits", "failed_check", "other_literal",
        "multiple_or_split", "missing_field", "anchor_review", "name_review", "layout_review",
        "boundary_review", "reader_review")


def _require(ok):
    if not ok:
        raise ValueError("Unverified quarantine comparison")


def _cases():
    cases = prior.cohort()
    _require(len(cases) == len({c[2]["document_sha256"] for c in cases}) == 14
             and prior.queue._digest([c[2] for c in cases]) == COHORT)
    selected = {}
    for case in cases:
        shard, job, identity, stage, error = case
        key = identity["source_series_hypothesis"]
        if key not in PINS:
            continue
        pin = PINS[key]
        _require(key not in selected and shard == 1 and prior.WINDOWS[shard][0] == 162035580594
                 and stage == "header_pdf" and error == "ValueError"
                 and job["config"]["population_scope"] == pin.role and job["capture"]["http_status"] == 200
                 and identity == prior.queue._identity(job, prior.CODE)
                 and identity["document_sha256"] == pin.original and identity["document_bytes"] == pin.size
                 and identity["publication_approved"] is False and identity["source_reference_date"] is None)
        selected[key] = case
    _require(selected.keys() == PINS.keys())
    return selected


def _original(pin, raw):
    _require(len(raw) == pin.size and raw.startswith(b"%PDF-") and sha256(raw).hexdigest() == pin.original)


def _input(store, key, case):
    pin = PINS[key]
    original, receipt = prior.verified_input(store, *case)
    _original(pin, original)
    response = store.client.get_object(Bucket=store.config.bucket,
                                       Key=f"history/v1/observations/{pin.snapshot}.json.gz")
    with closing(response["Body"]) as stream, gzip.GzipFile(fileobj=stream) as f:
        raw = f.read(10_000_001)
    _require(len(raw) <= 10_000_000 and sha256(raw).hexdigest() == pin.snapshot)
    snapshot = json.loads(raw)
    body = {k: snapshot.pop(k) for k in ("cells", "held", "counts")}
    expected = dict(schema_version=1, method="physical_cell_review_52385071265_v1",
                    revision=V1, prior_revision=prior.CODE, job=162035580594,
                    hypothesis=key, refusal=receipt["payload_sha256"],
                    capture_manifest_sha256=receipt["capture_manifest_sha256"],
                    capture_id=receipt["capture_id"], document_sha256=pin.original,
                    publication_approved=False, edition_verified=False, binding_approved=False)
    _require(prior.queue._digest(snapshot) == prior.queue._digest(expected)
             and type(body["cells"]) is list and type(body["held"]) is list
             and len(body["cells"]) == pin.retained and len(body["held"]) == pin.held)
    # Pass no archive path, receipt, row contents or credentials to the PDF worker.
    return original, prior.queue._digest(body)


def _name(value):
    return (isinstance(value, str) and 1 <= len(value.strip()) <= 500 and "@" not in value
            and any(c.isalpha() for c in value)
            and _clean(value).casefold() not in {"ragione sociale", "denominazione", "impresa"})


def _identifier(value):
    return (isinstance(value, str) and value.isascii()
            and (valid_number(value.strip()) or valid_cf(value.strip().upper())))


@dataclass(frozen=True)
class Row:
    position: tuple
    # In the order name, seat, fiscal field, calendar anchor. Keep original
    # line breaks and blanks until after the v1 replay comparison.
    fields: tuple
    boxes: tuple
    aligned: bool = True
    layout: bool = True


def _reason(key, row):
    """Only the v1 rules for the two pinned routes. No dependency on later recovery readers."""
    if not row.layout:
        return "layout"
    name, seat, value, day = row.fields
    if not _clean(seat) or not row.aligned or not prior.pdf._calendar(_clean(day), key.split("-")[0]):
        return "anchor"
    if not _name(name):
        return "name"
    if not _identifier(value):
        return "fiscal"
    return None


def _bands(page, p, readings, header):
    words = page.extract_words(x_tolerance=1, y_tolerance=2, keep_blank_chars=False, use_text_flow=False)
    other = [dict(x0=x, top=y, x1=z, bottom=t, text=word) for x, y, z, t, word, *_ in readings.words]
    starts, first = roma._row_starts(words, listed=True)
    second, labels = roma._row_starts(other, listed=True)
    # This mixed label is documented in roma_positioned. It never gives
    # an identifier a fiscal type. Require it before any additional credit.
    label = "C.F./P.I."
    if p == 1 and first[label] == labels[label] == 1:
        hits = [w for w in words if 325 <= w["x0"] < 426 and w["text"] == label]
        if len(hits) == 1 and _anchor(label, (325, hits[0]["top"]-3, 426, hits[0]["bottom"]+3), readings):
            header.append(label)
    elif p > 1 and (first[label] or labels[label]):
        header.clear()
    for i, top in enumerate(starts):
        bottom = starts[i+1]-3 if i+1 < len(starts) else 540
        boxes = tuple((a, top-3, b, bottom) for a, b in ((0, 168), (168, 264), (325, 426), (426, 486)))
        values = tuple(roma._text_in_band(words, a, b, lo, hi) for a, lo, b, hi in boxes)
        # A page index or matching name is insufficient. Require a unique
        # row start in both directions and the same lower edge as well.
        matches = [j for j, y in enumerate(second) if abs(top-y) <= 3]
        if len(matches) == 1:
            j, = matches
            lower = second[j+1]-3 if j+1 < len(second) else 540
            if (sum(abs(y-second[j]) <= 3 for y in starts) != 1 or abs(lower-bottom) > 3
                    or bottom <= top-3 or lower <= second[j]-3):
                boxes = ()
        else:
            boxes = ()
        yield Row((p, i+1), values, boxes, values[2] == roma._aligned_identifier(words, top))


def _label(text):
    return re.sub(r"[\s.’'/:_-]", "", _clean(text).casefold())


def _columns(row):
    labels = list(map(_label, row))
    names = [i for i, v in enumerate(labels) if v in
             {"ragionesociale", "denominazione", "denominazionesociale", "impresa", "ditta"}]
    fiscal = [i for i, v in enumerate(labels) if re.fullmatch(
        r"(?:codicefiscale|cf|partitaiva|piva)(?:(?:o|e|eo)?(?:codicefiscale|cf|partitaiva|piva))?", v)]
    if len(names) == len(fiscal) == 1 and names[0] != fiscal[0]:
        return len(row), names[0], fiscal[0]


def _frame(cells, page):
    if len(cells) != 7 or any(c is None for c in cells):
        return None
    if (any(not (0 <= x < z <= page.width and 0 <= y < t <= page.height) for x, y, z, t in cells)
            or any(abs(a[2]-b[0]) > 1 for a, b in zip(cells, cells[1:]))
            or any(abs(c[k]-cells[0][k]) > .5 for c in cells for k in (1, 3))):
        return None
    return tuple(c[0] for c in cells) + (cells[-1][2],)


def _grid(page, p, counts, header, readings):
    """Reproduce v1 table rows. Carry independent header evidence only through intact frames."""
    tables = page.find_tables()
    if not tables:
        counts["tableless"] += 1
        header.clear()
        return
    table, = tables
    rows = table.extract()
    counts["physical"] += len(rows)
    counts["cells"] += sum(map(len, rows))
    _require(counts["physical"] <= 12000 and counts["cells"] <= 120000)
    active = p > 1 and counts["headers"] == 1
    for i, (row, geo) in enumerate(zip(rows, table.rows, strict=True), 1):
        if not any(map(_clean, row)):
            counts["blank"] += 1
            continue
        frame = _frame(geo.cells, page)
        columns = _columns(row)
        if columns:
            _require((p, i) == (1, 1) and columns == (7, 0, 3))
            counts["headers"] += 1
            active = True
            if (frame and _label(row[1]).startswith("sede") and "data" in _label(row[5])
                    and any(s in _label(row[5]) for s in ("istanza", "domanda", "richiesta", "presentazione"))
                    and all(_anchor(row[j], geo.cells[j], readings) for j in (0, 1, 3, 5))):
                header.extend(frame)
            continue
        if not active or len(row) != 7:
            active = False
        if (not active or not frame or any(abs(a-b) > 1.5 for a, b in zip(frame, header))
                or any(_label(c) in {"ragionesociale", "codicefiscale", "partitaiva", "denominazione",
                                     "dataiscrizione", "datascadenza"} for c in row)):
            header.clear()
        columns = (0, 1, 3, 5)
        values = tuple(row[j] for j in columns) if active else ()
        boxes = tuple(geo.cells[j] for j in columns) if header else ()
        yield Row((p, 1, i), values, boxes, layout=active)


@dataclass(frozen=True)
class Readings:
    glyphs: tuple
    words: list
    blanks: list


def _inside(box, token):
    x, y, z, t = token[:4]
    return box[0] <= (x+z)/2 < box[2] and box[1] <= (y+t)/2 < box[3]


def _words(box, readings):
    words = [w for w in readings.words if _inside(box, w)]
    return sorted(words, key=lambda w: (round((w[1]+w[3])/4), w[0]))


def _anchor(text, box, readings):
    """The full cell must agree, including punctuation, case, word boundaries and line order."""
    if not _clean(text) or _clean(text) != _clean(" ".join(w[4] for w in _words(box, readings))):
        return False
    lines = [physical._read(chars, box, strict=True) for chars in readings.glyphs]
    if any(not v or physical._string(v) != physical._letters(text) for v in lines):
        return False
    return (list(map(len, lines[0])) == list(map(len, lines[1]))
            and all(abs(a[2]-b[2]) <= 1.5 and abs(a[3]-b[3]) <= 3
                    for left, right in zip(*lines, strict=True) for a, b in zip(left, right, strict=True)))


def _literal(field, box, readings):
    """Classify a complete field already corroborated by the two glyph inventories."""
    value = field.strip()
    words = [w[4] for w in _words(box, readings)]
    if words == [value]:
        if _identifier(value):
            return "valid"
        if re.fullmatch(r"[0-9]{1,10}", value):
            return "short_digits"
        if re.fullmatch(r"[0-9]{11}|[A-Za-z0-9]{16}", value):
            return "failed_check"
    if "\n" not in value and "\r" not in value and value.isascii():
        # A continuous token must already exist in the independent reading.
        # Reject actual spaces in the source, even if one reader drops them.
        if (len(words) == 1 and _identifier(words[0]) and " " in value
                and value.replace(" ", "") == words[0] and not any(_inside(box, c) for c in readings.blanks)):
            return "additional_literal"
        match = re.fullmatch(r"(?:C\.F\.|P\.IVA) ([A-Za-z0-9]{16}|[0-9]{11})", value)
        if (match and words == value.split(" ") and _identifier(match[1])
                and (value.startswith("C.F.") or valid_number(match[1]))):
            return "additional_literal"
    return "other_literal" if len(words) == 1 else "multiple_or_split"


def _evidence(row, reason, readings):
    if not row.layout or not row.boxes or not row.aligned:
        return "layout_review"
    name, seat, value, day = row.fields
    nbox, sbox, box, dbox = row.boxes
    if not _name(name) or re.search(r"\b(?:ragione sociale|codice fiscale|partita iva)\b", _clean(name), re.I):
        return "name_review"
    if not _anchor(name, nbox, readings):
        return "reader_review"
    lines = [physical._read(chars, box, strict=True) for chars in readings.glyphs]
    if any(v is None for v in lines):
        return "boundary_review"
    if not _clean(value) and not any(lines) and not _words(box, readings):
        return "missing_field"
    match = physical._classify(value, value, lines)
    if match == "line_review":
        return "multiple_or_split"
    if match != "same_glyphs":
        return "reader_review"
    literal = _literal(value, box, readings)
    if reason == "anchor":
        blank = (not _clean(day) and not _words(dbox, readings)
                 and all(physical._read(chars, dbox, strict=True) == [] for chars in readings.glyphs))
        if (literal == "valid" and _anchor(seat, sbox, readings)
                and (blank or _anchor(day, dbox, readings))):
            return "pair_only_anchor_review"
        return "anchor_review"
    if not _anchor(seat, sbox, readings) or not _anchor(day, dbox, readings):
        return "anchor_review"
    if literal == "additional_literal":
        # A new literal needs an unambiguous name field, without a second
        # fiscal value, header, address, contact or administrative outcome.
        text = _clean(name)
        if (source_positions.literal(text, companies) is None or source_positions.OUTCOME.fullmatch(text)
                or source_positions.MIXED.search(companies._fold(text))):
            return "name_review"
    return literal


def _scan(key, raw, expected):
    import pdfplumber
    import pymupdf

    pin = PINS[key]
    _original(pin, raw)
    counts, held, cells, seen, header = Counter(), [], [], set(), []
    before, suspended = Counter(), Counter()
    with pdfplumber.open(BytesIO(raw)) as pdf, pymupdf.open(stream=raw, filetype="pdf") as doc:
        pages = len(pdf.pages)
        _require(150 < pages <= 400 and len(doc) == pages and not doc.is_repaired
                 and not doc.needs_pass and (key != PERUGIA or pages == 183))
        counts["pages"] = pages
        for p, page in enumerate(pdf.pages, 1):
            other = doc[p-1]
            _require(0 < page.width <= 5000 and 0 < page.height <= 5000 and page.rotation == other.rotation
                     and abs(page.width-other.rect.width) <= .5 and abs(page.height-other.rect.height) <= .5)
            readings = Readings(physical._glyphs(page, other), other.get_text("words"),
                                [(c["x0"], c["top"], c["x1"], c["bottom"]) for c in page.chars
                                 if c["text"].isspace()])
            _require(len(readings.words) <= 20000 and all(len(g) <= 150000 for g in readings.glyphs))
            rows = _bands(page, p, readings, header) if key == ROMA else _grid(page, p, counts, header, readings)
            for row in rows:
                pos = row.position
                _require(pos not in seen and len(seen) < 12000 and pos[0] == p
                         and all(type(n) is int and n > 0 for n in pos))
                seen.add(pos)
                reason = _reason(key, row)
                result = _evidence(row, reason, readings)
                if result == "additional_literal" and not header:
                    result = "layout_review"
                if reason:
                    held.append((pos, reason))
                    _require(result in HELD and (result != "additional_literal" or reason == "fiscal"))
                    suspended[result] += 1
                else:
                    cells.append(dict(position=pos, name_cell=row.fields[0], fiscal_cell=row.fields[2]))
                    before["corroborated" if result == "valid" else "review"] += 1
            page.close()
    _require(len(cells) == before.total() == pin.retained and len(held) == suspended.total() == pin.held
             and prior.queue._digest(dict(counts=counts, cells=cells, held=held)) == expected)
    return dict(retained=dict(before), held=dict(suspended))


def _safe(values, total, known):
    """Check all unions and their complements against earlier public margins."""
    sums = {0}
    for n in values:
        sums |= {s+n for s in sums}
    sums |= {total-s for s in sums}
    ordered = sorted(sums)
    return (all(b-a >= 10 for a, b in zip(ordered, ordered[1:]))
            and all(not 0 < abs(n-cut) < 10 for n in sums-{0, total} for cut in known))


def _partition(counts, labels, total, known):
    _require(type(counts) is dict and counts.keys() <= set(labels)
             and all(type(n) is int and n >= 0 for n in counts.values()) and sum(counts.values()) == total)
    positive = tuple(k for k in labels if counts.get(k))
    eligible = tuple(k for k in positive if counts[k] >= 10 and _safe([counts[k]], total, known))
    shown = ()
    for n in reversed(range(1, len(eligible)+1)):
        if len(positive)-n == 1:
            continue
        options = [v for v in combinations(eligible, n) if _safe([counts[k] for k in v], total, known)]
        if options:
            shown = max(options, key=lambda v: ("additional_literal" in v, sum(counts[k] for k in v)))
            break
    return {k: counts.get(k, 0) if not counts.get(k) or k in shown else None for k in labels}


def _summarize(pin, result):
    _require(type(result) is dict and result.keys() == {"retained", "held"})
    known = {0, pin.retained, pin.held, pin.retained+pin.held}
    retained = _partition(result["retained"], RETAINED, pin.retained, known)
    known.update(n for n in retained.values() if n is not None)
    held = _partition(result["held"], HELD, pin.held, known)
    return dict(v1_retained=pin.retained, v1_held=pin.held, retained=retained, held=held)


def _checked(pin, result):
    """Validate the masked message again outside the worker, without restoring hidden counts."""
    _require(type(result) is dict and result.keys() == {"v1_retained", "v1_held", "retained", "held"})
    known = {0, pin.retained, pin.held, pin.retained+pin.held}
    for key, labels, total in (("retained", RETAINED, pin.retained), ("held", HELD, pin.held)):
        table = result[key]
        _require(type(result["v1_"+key]) is int and result["v1_"+key] == total
                 and type(table) is dict and table.keys() == set(labels))
        shown = [n for n in table.values() if n is not None]
        hidden = len(labels)-len(shown)
        _require(all(type(n) is int and (n == 0 or 10 <= n <= total) for n in shown)
                 and (not hidden and sum(shown) == total
                      or hidden >= 2 and total-sum(shown) >= max(10, hidden))
                 and _safe(shown, total, known))
        known.update(shown)
    return result


def _child(key):
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (1536 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (150, 150))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    n = PINS[key].size
    data = sys.stdin.buffer.read(n+33)
    _require(len(data) == n+32)
    with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
        result = _summarize(PINS[key], _scan(key, data[:n], data[n:].hex()))
    print(json.dumps(result))


def _inspect(key, raw, expected):
    run = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "--compare", key],
                         input=raw+bytes.fromhex(expected), stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, env=SAFE_ENV, timeout=180, check=True)
    _require(len(run.stdout) <= 2048)
    return json.loads(run.stdout)


def run(store):
    """No mutation primitives in scope, no new readings outside the two frozen inputs."""
    cases = _cases()
    reader = SimpleNamespace(client=SimpleNamespace(head_object=store.client.head_object,
                                                   get_object=store.client.get_object),
                             config=store.config, read_verified=store.read_verified)
    series = {}
    for key, pin in PINS.items():
        raw, expected = _input(reader, key, cases[key])
        series[key] = _checked(pin, _inspect(key, raw, expected))
    _require(sum(row["v1_retained"] for row in series.values()) == 2879
             and sum(row["v1_held"] for row in series.values()) == 599)
    return dict(scope="quarantine_balance_52385071265_1", source_revision=prior.CODE, snapshot_revision=V1,
                frozen_refusals=14, verified_originals=2, verified_snapshots=2, retained=2879, held=599,
                positions=3478, series=series, writes=0, promotions=0, approvals=0, publications=0,
                bindings=0, review_required=True)


def _revision():
    sha = os.environ["GITHUB_SHA"]
    _require(os.environ["GITHUB_JOB"] == "review-914" and os.environ["GITHUB_REF"] == "refs/heads/main"
             and os.environ["GITHUB_EVENT_NAME"] == "push" and re.fullmatch("[a-f0-9]{40}", sha)
             and os.environ["GITHUB_REPOSITORY"] == REPOSITORY)
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    head = event["head_commit"]
    _require(event["ref"] == "refs/heads/main" and event["repository"]["full_name"] == REPOSITORY
             and head["id"] == event["after"] == sha
             and head["message"].split().count(MARKER) == head["message"].count(MARKER) == 1)
    revisions = subprocess.check_output(["git", "rev-parse", "HEAD", "refs/remotes/origin/main"],
                                        timeout=10, stderr=subprocess.DEVNULL, env=SAFE_ENV)
    _require(revisions.decode("ascii").splitlines() == [sha, sha])
    return sha


def main():
    label = "quarantine_balance_52385071265"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            revision = _revision()
            cfg = prior.StoreConfig.from_env()
            result = run(prior.EvidenceStore(prior.client_for(cfg), cfg))
            message = json.dumps(dict(result, revision=revision), sort_keys=True, allow_nan=False)
            _require(len(message) <= 8192)
    except Exception:
        print(label, "unavailable")
        return 1
    finally:
        logging.disable(previous)
    print(label, message)
    return 0


if __name__ == "__main__":
    if not sys.argv[1:]:
        raise SystemExit(main())
    if not sys.flags.isolated or len(sys.argv) != 3 or sys.argv[1] != "--compare" or sys.argv[2] not in PINS:
        raise SystemExit(1)
    try:
        _child(sys.argv[2])
    except Exception:
        raise SystemExit(1) from None
