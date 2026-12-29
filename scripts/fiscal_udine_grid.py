"""Read-only, position-bound inspection of the 363 disputed Udine pairs in #1030."""
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import dataclass
import gzip
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import NamedTuple

import pypdfium2

import recover_current_holds as prior
from white_list_archive.acquisition.first_edition import _PDFIUM
from white_list_archive.parsers import udine_positioned as ud
from white_list_archive.parsers.multi_prefecture_tables import _clean


MARKER = "[udine-grid]"
SOURCE = "udine-listed"
METHOD = "udine_disputed_cells_52421045221_v1"
REVIEW = "4789db4be166315479740e8d7f208ad9ee79bdcd"
JOB = 162227469908
_require = prior._require


class Pin(NamedTuple):
    pages: int
    confirmed: int
    disputed: int
    snapshot: str


# From 52442121810 / 162227469908. Positions always refer to the specific
# original lookup and document. A shared hypothesis is not a join key.
PINS = {
    (2, 4): Pin(66, 1278, 182, "133abb54831fddf2c91d8b2058e930fea888b3ba15b0bccb72c16a70eb07a36b"),
    (2, 5): Pin(64, 1242, 181, "b411143773e3cb500f87a854bb164c500406cca3ca5d1db88c068f01a7b0c1f6"),
}


def _cohort():
    cases = prior.review.cohort()
    prior._check_cohort(cases)
    chosen = [case for case in cases if case[2]["config"]["source_key"] == SOURCE]
    _require([case[:2] for case in chosen] == list(PINS))
    for shard, index, _, _, stage in chosen:
        old, pin = prior.PINS[shard, index], PINS[shard, index]
        _require(stage == "header_pdf" and old.pairs == pin.confirmed + pin.disputed)
    return chosen


def _readback(store, case, receipt, evidence):
    """Match both the exact replay and the stored bytes. No create-on-miss path."""
    shard, index, job, _, _ = case
    old, pin = prior.PINS[shard, index], PINS[shard, index]
    snapshot = dict(schema_version=1, method="private_cell_agreement_52421045221_v1",
                    prior_revision=prior.review.CODE, robot_state=prior.review.STATE, run=52421045221,
                    attempt=1, job=prior.review.WINDOWS[shard][0], lookup=index, hypothesis=SOURCE,
                    reviewed_job=162185863926, reviewed_profile=old.profile,
                    capture_id=job["capture"]["capture_id"], document_sha256=old.sha, **receipt,
                    publication_approved=False, edition_verified=False, binding_approved=False,
                    cells=evidence)
    raw = json.dumps(snapshot, sort_keys=True, ensure_ascii=False, allow_nan=False,
                     separators=(",", ":")).encode()
    _require(0 < len(raw) <= 10_000_000 and sha256(raw).hexdigest() == pin.snapshot)
    key = f"history/v1/observations/{pin.snapshot}.json.gz"
    stream = store.client.get_object(Bucket=store.config.bucket, Key=key)["Body"]
    with closing(stream), gzip.GzipFile(fileobj=stream) as f:
        _require(f.read(len(raw) + 1) == raw)


@dataclass
class Row:
    top: float
    name: str
    code: str
    legacy_name: str
    extra: str
    values: tuple
    boxes: tuple
    unique: bool = False


def _neighbour(extras, dates, code):
    """Only a separate, dated column or an isolated mark in the secondary column."""
    if not extras:
        return ""
    if not code:
        return "multiple_or_missing"
    if len(extras) > 1:
        return "several_words"
    word = extras[0]
    if word in dates and word["x0"] >= code["x1"] + 3:
        return "date"
    if 470 <= word["x0"] < word["x1"] <= 515 and word["x1"] + 3 <= code["x0"]:
        return "secondary_mark" if re.fullmatch(r"[-–—]", word["text"]) else "secondary_text"
    if word["top"] > code["bottom"]:
        return "lower_line"
    return "adjacent_word"


def _rows(page):
    """Rebuild the original anchors independently on each word stream."""
    words = page.words
    headings = ud._section_headings(words)
    starts = ud._listed_identifier_anchors(words)
    rows = []
    uses = Counter()
    for i, top in enumerate(starts):
        lo, hi = ud._row_bounds(top, starts, i, headings, page.height)
        row = [w for w in words if lo <= w["top"] < hi]
        def band(a, b):
            return [w for w in row if a <= ud._centre(w) < b]
        names, seat, column = band(45, 235), band(235, 470), band(490, 605)
        identifiers = [w for w in column if ud._VALID_IDENTIFIER.fullmatch(w["text"].upper())]
        code = identifiers[0] if len(identifiers) == 1 else None
        dates = [w for w in band(590, 790) if ud._DATE_TOKEN.fullmatch(w["text"])]
        dates.sort(key=ud._centre)
        extras = [w for w in column if w is not code]
        extra = _neighbour(extras, dates, code)
        # Native tenth-point ordering from the source reader, beside the
        # two-point grouping used by the first independent check.
        name = ud._text_in_band(row, 45, 235, lo, hi)
        office = ud._text_in_band(row, 235, 470, lo, hi)
        token = code["text"] if code else ""
        groups = [names, seat, identifiers, *([d] for d in dates)]
        values = [name, office, token, *(w["text"] for w in dates)]
        if extra == "secondary_mark":
            groups.insert(2, extras)
            values.insert(2, extras[0]["text"])
        boxes = tuple(prior._rectangle(group, page) for group in groups)
        uses.update(id(w) for w in row)
        valid = (code and office and extra in ("", "date", "secondary_mark") and len(dates) == 2
                 and not any(lo <= y < hi for y, _ in headings) and all(boxes)
                 and all(a[2] <= b[0] for a, b in zip(boxes, boxes[1:])))
        if valid:
            a, b = [prior.review.pdf._calendar(d["text"], "udine") for d in dates]
            valid = a and b and a <= b
        observed = Row(top, name, token, prior._text(names), extra, tuple(values), boxes)
        rows.append((observed, [id(w) for group in groups for w in group] if valid else []))
    signatures = Counter((r.name, r.code) for r, _ in rows)
    previous = Counter((r.legacy_name, r.code) for r, _ in rows)
    rectangles = Counter(tuple(box) for r, _ in rows for box in r.boxes if box)
    for r, words_used in rows:
        r.unique = bool(words_used and signatures[r.name, r.code] == previous[r.legacy_name, r.code] == 1
                        and all(uses[w] == 1 for w in words_used)
                        and all(rectangles[tuple(box)] == 1 for box in r.boxes))
    return [r for r, _ in rows]


def _diagnose(left, right, other, repeated):
    """First failed condition in the prior agreement, never a repair rule."""
    if repeated:
        return "repeated_signature"
    if left.extra:
        return "primary_band_" + left.extra
    if left.name != left.legacy_name:
        return "primary_name_order"
    if right is None:
        nearby = [w["text"] for w in other.words if 490 <= ud._centre(w) < 605
                  and abs(w["top"] - left.top) <= 3]
        if any(left.code in t and left.code != t for t in nearby):
            return "other_fused_identifier"
        if len(nearby) > 1 and any(left.code.startswith(t) or left.code.endswith(t) for t in nearby):
            return "other_identifier_fragments"
        return "other_ambiguous_anchor" if nearby else "other_missing_anchor"
    if right.code != left.code:
        return "other_identifier"
    if right.extra:
        return "other_band_" + right.extra
    if right.legacy_name != left.name:
        if right.name == left.name:
            return "other_name_order"
        if right.name.replace(" ", "") == left.name.replace(" ", ""):
            return "other_name_spacing"
        if Counter(right.name.split()) == Counter(left.name.split()):
            return "other_word_order"
        return "other_name_text" if right.name else "other_missing_name"
    return "non_unique_or_filtered"


def _bounded(layer, height, box):
    left, top, right, bottom = (v / 1000 for v in box)
    text = layer.get_text_bounded(left, height - bottom, right, height - top, errors="strict")
    _require(len(text) <= 10000)
    return _clean(text)


def _judge(left, right, repeated, layer, height):
    """No token reconstruction. PDFium checks the complete boxes of BOTH engines."""
    if repeated or right is None or not left.unique or not right.unique:
        return "ambiguous"
    if left.extra != right.extra or left.values[1:] != right.values[1:]:
        return "context_or_code"
    if not all(prior._overlap(a, b) for a, b in zip(left.boxes, right.boxes, strict=True)):
        return "geometry"
    if left.name.replace(" ", "") != right.name.replace(" ", ""):
        return "name"
    for row in (left, right):
        if tuple(_bounded(layer, height, box) for box in row.boxes) != left.values:
            return "bounded_text"
    # Space-insensitive comparison only separates diagnostics. It never gives
    # credit, even when PDFium agrees exactly with the first extraction.
    return "exact" if left.name == right.name else "spacing_only"


def _page(p, page, other, pairs, held, disputed, layer, height):
    left, right = _rows(page), _rows(other)
    _require({pos for pos in pairs.keys() | held.keys() if pos[0] == p}
             == {(p, i+1) for i in range(len(left))})
    signatures = Counter((v["name_cell"], v["fiscal_cell"]) for pos, v in pairs.items() if pos[0] == p)
    for pos in sorted(disputed):
        item = pairs[pos]
        a = left[pos[1] - 1]
        name, code = item["name_cell"], item["fiscal_cell"]
        _require(a.name == name and a.code.upper() == code)
        # The primary ordinal verifies the original anchor only. It never
        # chooses a Poppler row, even when neighbouring signatures repeat.
        near = [r for r in right if abs(r.top - a.top) <= 3]
        b = near[0] if len(near) == 1 and sum(abs(r.top - near[0].top) <= 3 for r in left) == 1 else None
        repeated = signatures[name, code] != 1
        reason = _diagnose(a, b, other, repeated)
        if reason == "non_unique_or_filtered":
            verdict = "ambiguous"
        elif a.code != code or not prior._cell(pos, name, code):
            verdict = "literal_or_formal"
        else:
            verdict = _judge(a, b, repeated, layer, height)
        yield pos, reason, verdict, a.boxes, b.boxes if b else None


def _document(store, case):
    _, _, job, _, stage = case
    old, pin = prior.PINS[case[:2]], PINS[case[:2]]
    raw, receipt = prior._input(store, case)
    prior._reproduce(job, raw, stage)
    pairs, held, profile = prior._baseline(job, raw, old)
    _require(profile["pages"] == pin.pages)
    primary = list(prior._primary(SOURCE, raw))
    secondary = prior._poppler(raw, pin.pages)
    _require(len(primary) == len(secondary) == pin.pages
             and all(len(page.words) <= 20000 for page in primary))
    checks = Counter()
    cells = sorted(prior._geometry(SOURCE, primary, secondary, pairs, checks),
                   key=lambda row: row["position"])
    previous = {row["position"] for row in cells}
    disputed = pairs.keys() - previous
    _require(not checks and len(previous) == len(cells) == pin.confirmed
             and previous <= pairs.keys() and len(disputed) == pin.disputed)
    _readback(store, case, receipt, cells)

    outcomes = []
    with _PDFIUM, closing(pypdfium2.PdfDocument(raw)) as document:
        _require(len(document) == pin.pages)
        for p, (page, other) in enumerate(zip(primary, secondary, strict=True), 1):
            targets = {pos for pos in disputed if pos[0] == p}
            if not targets:
                continue
            with closing(document[p-1]) as rendered, closing(rendered.get_textpage()) as layer:
                w, h = rendered.get_size()
                _require(rendered.get_rotation() == 0 and abs(w-page.width) <= .25
                         and abs(h-page.height) <= .25 and 0 < layer.count_chars() <= 250000)
                outcomes.extend(_page(p, page, other, pairs, held, targets, layer, h))
    _require(len(outcomes) == len(disputed) and {r[0] for r in outcomes} == disputed)
    return outcomes


def _group(counts):
    """Pool small bins and protect their complement. No independent page totals."""
    result = {k: v for k, v in counts.items() if v >= 10}
    hidden = sum(counts.values()) - sum(result.values())
    if 0 < hidden < 10:
        hidden += result.pop(min(result, key=lambda k: (result[k], k)))
    if hidden:
        result["pooled"] = hidden
    return result


def _report(results):
    _require(results.keys() == PINS.keys()
             and all(len(rows) == PINS[key].disputed for key, rows in results.items()))
    rows = [r for key in PINS for r in results[key]]
    exact = sum(r[2] == "exact" for r in rows)
    _require(len(rows) == 363 and sum(pin.confirmed for pin in PINS.values()) == 2520
             and sum(prior.PINS[key].held for key in PINS) == 17)
    pending = len(rows) - exact
    causes = Counter(r[1] for r in rows)
    majority = next((k for k, n in causes.items() if 2*n > len(rows)), None)
    if 0 < exact < 10 or 0 < pending < 10:
        breakdown = {"combined": _group(causes)}
        exact = pending = None
    else:
        breakdown = {
            "exact": _group(Counter(r[1] for r in rows if r[2] == "exact")),
            "pending": _group(Counter(r[1] + "/" + r[2] for r in rows if r[2] != "exact")),
        }
    _require(sum(sum(v.values()) for v in breakdown.values()) == len(rows))
    # One reproducibility commitment over every position, classification and
    # pair of geometric measurements, tied to the two old immutable proofs.
    digest = prior.review.queue._digest([METHOD, REVIEW, JOB, [(PINS[k].snapshot, results[k]) for k in PINS]])
    return dict(method=METHOD, prior_revision=REVIEW, prior_job=JOB, documents=2,
                previous_verified=2520, original_holds=17, inspected=len(rows), exact=exact,
                pending=pending, majority_cause=majority, breakdown=breakdown, measurement_sha256=digest, writes=0,
                promotions=0, bindings=0, approvals=0)


def run(store):
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            return _report({case[:2]: _document(store, case) for case in _cohort()})
    finally:
        logging.disable(previous)


def _revision():
    sha = os.environ["GITHUB_SHA"]
    _require(prior.review._trusted(MARKER) and os.environ["GITHUB_REPOSITORY"] == prior.REPOSITORY)
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    _require(event["ref"] == "refs/heads/main" and event["repository"]["full_name"] == prior.REPOSITORY
             and event["after"] == sha and event["head_commit"]["message"].split().count(MARKER) == 1)
    revisions = subprocess.check_output(["git", "rev-parse", "HEAD", "refs/remotes/origin/main"],
                                        timeout=10, stderr=subprocess.DEVNULL, env=prior.SAFE_ENV)
    _require(revisions.decode("ascii").splitlines() == [sha, sha])
    return sha


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    label = "udine_grid_52421045221"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            revision = _revision()
            cfg = StoreConfig.from_env()
            report = run(EvidenceStore(client_for(cfg), cfg))
            message = json.dumps(dict(report, revision=revision), sort_keys=True)
            _require(len(message) <= 16000)
    except Exception:
        print(label, "unavailable")
        return 1
    finally:
        logging.disable(previous)
    print(label, message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main() if not sys.argv[1:] else 1)
