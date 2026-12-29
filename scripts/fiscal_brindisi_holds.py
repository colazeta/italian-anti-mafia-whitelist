"""Private evidence for the incomplete projection of Brindisi, 23 December.

Reproduce the *masked* comparison of 52445610937-1 before examining the
listed original. No new card, count of holds, per-row result or exception
leaves this reader. The national conflict remains an independent hold.
"""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from enum import IntEnum
from hashlib import sha256
import json
import logging
import math
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import fiscal_name_evidence as fields
import fiscal_successor_trials as trial
from white_list_archive.parsers import brindisi_december as parser
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing import source_positions
from white_list_archive.publishing.public_contract import public_record
from white_list_archive.publishing.publication_handoff import records_digest

MARKER = "[brindisi-holds]"
REPOSITORY = "colazeta/italian-anti-mafia-whitelist"
ORIGINAL = "a547c3e3713e286560a085988c4a97ecba6affb3"
# Digest of the seven, already-redacted _assess fields in job 162238989115.
# This is not a digest of candidate cards or withheld counts.
MASKED = "4841a617c83d78e23cd0c46a53cdab50d1675a5b1caa22eed62e3d8085772f0e"
DAY = "2026-12-23"
LISTED, APPLICANTS = trial.LISTED, trial.APPLICANTS
_SCRIPTS = ("scripts/fiscal_successor_trials.py", "scripts/fiscal_name_evidence.py",
            "scripts/residual_review.py", "scripts/brindisi_fiscal.py",
            "src/white_list_archive/parsers/brindisi_december.py",
            "src/white_list_archive/parsers/brindisi_tables.py",
            "src/white_list_archive/publishing/official_names.py",
            "src/white_list_archive/publishing/source_positions.py",
            "src/white_list_archive/publishing/companies.py")
class _Grade(IntEnum):
    policy_review = 0
    spacing_review = 1
    text_review = 2
    boundary_review = 3


_STAGES = {"inputs", "products", "replay", "prior_comparison", "locations", "second_reader"}
_FIXED = dict(scope="brindisi_holds_52445610937_1", original_revision=ORIGINAL,
              approvals=0, publications=0, writes=0, proposals=0, exceptions_transferred=0,
              publication_approved=False, review_required=True)


def _require(ok):
    if not ok:
        raise ValueError("Unverified Brindisi review")


def _inputs():
    trial.delivery._revision(ORIGINAL, "HEAD")
    for path in _SCRIPTS:
        trial.replay_companies._tracked(Path(path), ORIGINAL)
    request, selector = trial._trial()
    _require(trial.digest(request) == trial.TRIAL and selector["release_tag"] == "public-data-51875676598-1")
    return request, selector


class _ReadOnly:
    """Expose the prior replay's read primitives and retain its exact PDF in memory."""

    def __init__(self, store, request):
        self.client = SimpleNamespace(get_object=store.client.get_object)
        self.config = store.config
        self._read = store.read_verified
        self._sources = {r["source_key"]: r for r in request["config"]["sources"]}
        _require(self._sources.keys() == trial.ROLES.keys() and len(request["config"]["sources"]) == 2)
        self._receipts = {}
        self._listed = None

    def read_verified(self, manifest):
        key = manifest["source_key"]
        cfg = self._sources[key]
        day, size, digest, _, _ = parser.BRINDISI_23[key]
        _require(day == DAY == cfg["reference_date"] and cfg["population_scope"] == trial.ROLES[key]
                 and manifest["sha256"] == digest == cfg["sha256"] and manifest["byte_size"] == size
                 and manifest["resource_url"] == manifest["resolved_url"] == cfg["resource_url"]
                 and manifest["http_status"] == 200 and manifest["reference_date"] is None
                 and manifest["content_type"] == "application/pdf" and manifest["capture_id"]
                 and self._receipts.setdefault(key, trial.digest(manifest)) == trial.digest(manifest))
        data = self._read(manifest)
        _require(len(data) == size and sha256(data).hexdigest() == digest)
        if key == LISTED:
            self._listed = data
        return data

    def listed(self):
        _require(self._receipts.keys() == trial.ROLES.keys() and self._listed)
        return self._listed


def _locations(raw, request, records):
    """Get locators from the same pinned parser and reconcile both complete role digests."""
    _require(len(records) == 450)
    for key, n in ((LISTED, 418), (APPLICANTS, 32)):
        rows = [r for r in records if r["source_key"] == key]
        change = request["changes"][key]
        _require(len(rows) == change["count"] == n and records_digest(rows) == change["records_sha256"])
    cfg, = [c for c in request["config"]["sources"] if c["source_key"] == LISTED]
    pages, shapes = parser.require_binding(cfg, raw)
    _require(len(pages) == 40 and sum(pages) == 856 and shapes == dict(empty=1, review_header=10,
                                                                    matches_prior_shape=845))
    locations = {}
    with TemporaryDirectory() as work:
        path = Path(work) / "listed.pdf"
        path.write_bytes(raw)
        batch = parser.parse(path, cfg, private_locations=locations)
    rows = [public_record(r) for r in batch.records]
    _require(records_digest(rows) == request["changes"][LISTED]["records_sha256"]
             and len(locations) == len(rows) == 418 and batch.diagnostics["source_rows"] == 845
             and batch.diagnostics["dropped_date_rows"] == 0)
    return pages, _plan(rows, locations, pages)


def _plan(rows, locations, pages):
    """Bind all contributions by edition, locator, grid and section, never by a name or code."""
    index = {}
    _require(set(locations) == {row["record_locator"] for row in rows} and len(rows) == len(locations))
    for ordinal, row in enumerate(rows, 1):
        key = row["record_locator"]
        places = locations[key]
        _require(key == f"{LISTED}:{DAY}:{ordinal}" and row["source_key"] == LISTED
                 and row["reference_date"] == DAY and row["population_scope"] == "listed"
                 and row["source_status"] in {"listed", "renewal_update_in_progress"}
                 and type(row["source_row_ordinal"]) is int and row["source_row_ordinal"] == ordinal
                 and row["capture_sha256"] == parser.BRINDISI_23[LISTED][2] and places
                 and [f'Sezione {p["section"]}' for p in places] == row["requested_activities"])
        trial._activities(row)
        for loc in places:
            page, grid = loc["page"], loc["grid"]
            _require(type(page) is int and type(grid) is int and 1 <= page <= len(pages)
                     and 1 <= grid <= pages[page-1] and (page, grid) not in index
                     and type(loc["section"]) is int and 1 <= loc["section"] <= 10)
            index[page, grid] = (row, loc)
    return index


def _held(row):
    """Replay only the two exclusion predicates. Do not count or separate their outcomes."""
    name = row["name"]
    parsed = trial.official_names.structured(name, trial.companies.FORMS)
    _, listed, expiry, application, _ = trial.residual_review.detail(row)
    original = tuple(row.get(field) or "" for field in
                     ("observed_listing_date", "observed_expiry_date", "application_date"))
    return (source_positions.literal(name, trial.companies) is None
            or bool(parsed and parsed["annotation_type"] == "legale rappresentante")
            or original != (listed, expiry, application))


def _exclusive(boxes, table, page):
    """Require a single unmerged cell for each field in the same row band."""
    for column in (0, 3, 4, 5):
        box = boxes[column]
        if not box or len(box) != 4 or not all(math.isfinite(x) for x in box):
            return False
        x, y, right, bottom = box
        if not (0 <= x < right <= page.rect.width and 0 <= y < bottom <= page.rect.height
                and box in table.cells and abs(y - boxes[0][1]) <= .5 and abs(bottom - boxes[0][3]) <= .5):
            return False
        if sum(other == box for other in table.cells) != 1:
            return False
        if any(x + .5 < edge < right - .5 for other in table.cells for edge in (other[0], other[2])):
            return False  # merged columns
        if any(other != box and min(right, other[2]) - max(x, other[0]) > .5
               and min(bottom, other[3]) - max(y, other[1]) > .5 for other in table.cells):
            return False
    return (boxes[0][2] <= boxes[3][0] and boxes[3][2] <= boxes[4][0] and boxes[4][2] <= boxes[5][0])


def _calendar(raw):
    if not raw:
        return ""
    if not (match := re.fullmatch(r"([0-9]{1,2})[-/.]([0-9]{1,2})[-/.]([0-9]{4})", raw)):
        return None
    day, month, year = map(int, match.groups())
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def _quality(row, loc, cells, boxes, second, words, table):
    """Check all four raw fields. Whitespace-only differences remain a disagreement."""
    _require(len(cells) == len(boxes) == 7 and boxes[0] == loc["name"] and boxes[3] == loc["identifier"])
    if not _exclusive(boxes, table, second):
        return _Grade.boundary_review
    source = row["source_fields"]
    days, expiries = source["listing_date_raw_variants"], source["expiry_date_raw_variants"]
    _require(len(days) == 1 and len(expiries) <= 1)
    expected = (row["name"], row["identifier_field_raw"], days[0], expiries[0] if expiries else "")
    if (not all(expected[:3]) or row.get("application_date") or _calendar(expected[2]) != row["observed_listing_date"]
            or _calendar(expected[3]) != row["observed_expiry_date"]):
        return _Grade.text_review
    grade = _Grade.policy_review
    for column, value in zip((0, 3, 4, 5), expected, strict=True):
        x, y, right, bottom = boxes[column]
        if any(y <= (w[1] + w[3]) / 2 < bottom and any(w[0] + .5 < edge < w[2] - .5 for edge in (x, right))
               for w in words):
            return _Grade.boundary_review
        reading = _clean(trial.brindisi_fiscal.cell(words, boxes[column]))
        if reading != value or cells[column] != value:
            if len({"".join(v.split()) for v in (value, reading, cells[column])}) != 1:
                return _Grade.text_review
            grade = _Grade.spacing_review
    return grade


def _diagnose(raw, pages, index):
    """Visit the complete grid. Keep only the most conservative joint disposition."""
    import pymupdf

    _require(pymupdf.__version__ == "1.26.6")
    grid = Counter()
    seen = set()
    observed = None
    current = None
    worst = -1
    for page, cells, boxes, second, table in fields._facts(raw, pages):
        _require(1 <= page <= len(pages))
        grid[page] += 1
        position = (page, grid[page])
        kind = parser.shape("brindisi", "listed", cells)
        if kind in {"empty", "review_header"}:
            _require(position not in index)
            continue
        _require(kind == "matches_prior_shape" and position in index and position not in seen)
        row, loc = index[position]
        seen.add(position)
        if page != current:
            observed = second.get_text("words")
            current = page
        grade = _quality(row, loc, cells, boxes, second, observed, table)
        if _held(row):
            worst = max(worst, grade)
    _require(worst >= 0 and seen == index.keys() and len(seen) == 845
             and [grid[i] for i in range(1, len(pages)+1)] == pages)
    return _Grade(worst).name


def _result(revision, review):
    _require(review in _Grade.__members__ and isinstance(revision, str) and re.fullmatch("[a-f0-9]{40}", revision))
    return dict(_FIXED, status="diagnosed", revision=revision, masked_sha256=MASKED,
                trial_sha256=trial.TRIAL, authority="brindisi", applicants=32, listed=418, source_sections=845,
                pages=40, national_conflict="held", listed_projection="held", review=review)


def run(store, path):
    """Reuse the previous verification and all eight frozen public inputs without producing cards."""
    prior = logging.root.manager.disable
    stage = "inputs"
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            request, selector = _inputs()
            stage = "products"
            products = trial._products(path, selector)
            stage = "replay"
            view = _ReadOnly(store, request)
            records, legacy, revision = trial._replay(view, request)
            raw = view.listed()
            stage = "prior_comparison"
            _require(trial.digest(trial._assess(products, request, records, legacy)) == MASKED)
            stage = "locations"
            pages, index = _locations(raw, request, records)
            stage = "second_reader"
            return _result(revision, _diagnose(raw, pages, index))
    except (Exception, SystemExit):
        return dict(_FIXED, status="held_" + stage)
    finally:
        logging.disable(prior)


def _complete(report):
    """A completed inspection retains both holds, regardless of the qualitative result."""
    try:
        return trial.digest(report) == trial.digest(_result(report["revision"], report["review"]))
    except (KeyError, ValueError, TypeError):
        return False


def _trusted():
    revision = os.getenv("GITHUB_SHA", "")
    if (os.getenv("GITHUB_JOB") != "review-914" or os.getenv("GITHUB_REF") != "refs/heads/main"
            or os.getenv("GITHUB_EVENT_NAME") != "push" or os.getenv("GITHUB_REPOSITORY") != REPOSITORY
            or not re.fullmatch("[0-9a-f]{40}", revision)):
        return False
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    head = event["head_commit"]
    return (event["repository"]["full_name"] == REPOSITORY and event["ref"] == "refs/heads/main"
            and event["after"] == head["id"] == revision == trial.delivery._head_revision()
            and head["message"].count(MARKER) == head["message"].split().count(MARKER) == 1)


def main():
    saved = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            if not _trusted():
                return 1
            path = Path(os.environ["RUNNER_TEMP"]) / "selected" / "registry.json"
            report = run(trial._open_store(), path)
            done = _complete(report)
            if done:
                _require(report["revision"] == os.environ["GITHUB_SHA"])
            else:
                _require(any(trial.digest(report) == trial.digest(dict(_FIXED, status="held_" + stage))
                             for stage in _STAGES))
            message = json.dumps(report, sort_keys=True, allow_nan=False, separators=(",", ":"))
        print("Brindisi holds", message)
        return int(not done)
    except (Exception, SystemExit):
        print("Brindisi holds unavailable")
        return 1
    finally:
        logging.disable(saved)


if __name__ == "__main__":
    raise SystemExit(main())
