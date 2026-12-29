"""Private, read-only evidence for the two disjoint residuals in job 162217903079."""
from collections import Counter, defaultdict
from contextlib import closing, redirect_stderr, redirect_stdout
from hashlib import file_digest
from io import BytesIO
from itertools import groupby
import json
import logging
import os
from pathlib import Path
import re
import traceback

import fiscal_mixed_access as mixed
from white_list_archive.publishing import companies, presences, public_snapshot
from white_list_archive.semantic.fiscal_audit import key

# Existing public proofs. Never unmask the two withheld counts by emitting a new margin.
MANIFEST = "c8916f5ca2cd9666a905ae61e7c76c32eb738b8f2323ff452a6d7c9e95ccbc6d"
CSV = (52885, "c2221a1f868e859ef90da448bacdfc3e72df454f67dc6f9d65dc9d71e801ce88")
PREVIOUS = dict(ambiguous=192, field_review=281, name_review=None, reader_review=None,
                repeated=521, single_pair=112, source_hold=321)
SINGLE = ("single_heading", "combined_heading", "heading_review")
REPEATED = ("different_roles", "other_series", "card_overlap", "other_hold", "activity",
            "calendar", "partial", "same_fields", "incomplete")
# Guard differences from disclosed subtotals. Heading references come from
# known projected statuses in the published trials, less the matched cards.
ANCHORS = {"single_heading": (34, 43, 85, 104), "combined_heading": (34, 43, 85, 104),
           "other_hold": (29,), "different_roles": (11, 29, 85), "card_overlap": (412, 509)}


def _require(ok):
    if not ok:
        raise ValueError("Partial source evidence mismatch")


def _products(path, current, folder=Path("data/publication")):
    """Five files from restore, the CSV rendered in memory and the three staged products."""
    path = Path(path)
    raw = (folder / "public_snapshot.json").read_bytes()
    _require(path.name == "registry.json" and companies.digest(raw) == MANIFEST)
    manifest = json.loads(raw)
    public_snapshot.validate_manifest(manifest)
    for name, pin in manifest["files"].items():
        target = path.with_name(name)
        _require(target.is_file() and not target.is_symlink() and target.stat().st_size == pin["bytes"])
        with target.open("rb") as stream:
            _require(file_digest(stream, "sha256").hexdigest() == pin["sha256"])
    csv = presences.exports(folder)["presenze.csv"]
    _require((len(csv), companies.digest(csv)) == CSV)
    return mixed._products(path, current)


class _Copies:
    """Limit the reader to the two ODS and at most three PDFs. No Savona requests."""
    def __init__(self, store):
        from white_list_archive.acquisition import savona_intake, venezia_intake

        self.read = store.read_digest_verified
        self.cache = {}
        self.pins = {sha: size for _, sha, size in mixed.oristano_ods.intake.ods.SUCCESSOR_PINS.values()}
        self.pins.update({sha: size for _, _, sha, size, _ in venezia_intake._DEC18})
        self.pins.update({sha: size for role, _, sha, size in savona_intake.DEC23.sources if role == "listed"})
        _require(len(self.pins) == 5)

    def read_digest_verified(self, digest):
        size = self.pins[digest]
        if digest not in self.cache:
            raw = self.read(digest)
            _require(len(raw) == size and companies.digest(raw) == digest)
            self.cache[digest] = raw
        return self.cache[digest]


def _pair(row):
    return row.get("name"), row.get("identifier_field_raw")


def _locator(row):
    return row["source_fields"]["physical_locator"]


def _position(row):
    return key(row), row["capture_sha256"], _locator(row)


def _residual(observations, cards, groups):
    single = grouped = 0
    remaining = []
    for source in mixed.CARDS:
        a, b, residual = mixed._partition(observations[source], cards[source])
        single += a
        grouped += b
        remaining.extend(residual)
    _require((single, grouped, len(remaining)) == (509, 412, 1597))
    positions = {}
    counts = mixed._classify(remaining, groups, positions=positions)
    _require(mixed._summary(counts) == PREVIOUS and
             Counter(positions.values()) == {"single_pair": 112, "repeated": 521})
    rest = {_position(r) for r in remaining}
    candidates = {_position(remaining[i]): outcome for i, outcome in positions.items()}
    _require(len(rest) == 1597 and len(candidates) == 633 and candidates.keys() <= rest)
    return rest, candidates


def _cohorts(groups, observations, rest, candidates):
    """Count national occurrences by exact scope. A link outside a scope can only block."""
    physical = {_position(r): r for rows in observations.values() for r in rows}
    _require(len(physical) == 2518 and rest <= physical.keys() and len(physical.keys()-rest) == 921)
    pairs = defaultdict(list)
    for pos in candidates:
        pairs[_pair(physical[pos])].append(pos)
    national = defaultdict(Counter)
    for scope, rows in groups.items():
        for row in rows:
            pair = _pair(row)
            if pair in pairs and mixed.national.prior.tokens(row) == {pair[1]}:
                national[pair][scope] += 1
    selected = defaultdict(set)
    for pos, row in physical.items():
        if _pair(row) in pairs:
            selected[_pair(row)].add(pos)
    scopes = {k for k, _, _ in physical}
    singles, repeated, blocked = [], [], Counter()
    for pair, positions in pairs.items():
        counts = national[pair]
        here = selected[pair]
        _require(Counter(p[0] for p in here) == {k: n for k, n in counts.items() if k in scopes})
        expected = "single_pair" if counts.total() == 1 else "repeated"
        _require(counts.total() >= len(positions) and all(candidates[p] == expected for p in positions))
        rows = [physical[p] for p in positions]
        if expected == "single_pair":
            _require(here == set(positions) and rows[0]["source_status"] != "other_or_unknown")
            singles.append(rows)
        elif len({k[3] for k in counts}) > 1:
            blocked["different_roles"] += len(rows)
        elif len(counts) > 1:
            blocked["other_series"] += len(rows)
        elif here - rest:
            blocked["card_overlap"] += len(rows)
        elif here != set(positions) or rows[0]["source_key"] == "savona-applicants":
            blocked["other_hold"] += len(rows)
        else:
            _require(len(rows) == counts.total() > 1)
            repeated.append(rows)
    _require(len(singles) == 112 and blocked.total()+sum(map(len, repeated)) == 521)
    return singles, repeated, blocked


def _heading(text):
    # This describes a printed label only. It never tags a number as a CF or a VAT number.
    label = re.sub(r"[\s.\-/_]+", "", text.casefold())
    fiscal, vat = r"(?:codicefiscale|cf)", r"(?:partitaiva|piva)"
    if re.fullmatch(fiscal+"|"+vat, label):
        return "single_heading"
    if re.fullmatch(fiscal+vat+"|"+vat+fiscal, label):
        return "combined_heading"
    return "heading_review"


def _bind(found, wanted, locator, name, number, heading, activity, dates):
    row = wanted[locator]
    _require(locator not in found and (name, number) == _pair(row)
             and companies.valid_number(number) and not row.get("reader_review"))
    # Wrapping or an empty cell is insufficient to distinguish two occurrences.
    activity = " ".join((activity or "").split())
    dates = tuple("".join((v or "").split()) for v in dates)
    found[locator] = (_heading(heading), activity or None, dates if dates and all(dates) else None)


def _oristano(raw, role, wanted):
    intake = mixed.oristano_ods.intake
    headers = {}
    for slots, labels, _ in intake._sheets(raw, role):
        if len(labels) == 1 and labels[0][0] < intake.ods.LEADING_NONEMPTY_ROWS:
            index, layout = labels[0]
            headers[slots[index].sheet] = (slots[index], layout)
    found = {}
    for cell in intake._read_book(raw, role).records:
        slot = cell.slot
        loc = f"sheet-{slot.sheet}!{slot.row}"
        if loc not in wanted:
            continue
        header, cols = headers[slot.sheet]
        _require(cell.header_bound and cell.population == role and header.row < slot.row
                 and not (role == "listed" and slot.sheet == 2))
        fields = slot.plain()
        date_fields = ("listing", "expiry") if role == "listed" else ("application",)
        dates = tuple(fields.get(cols.get(k)) for k in date_fields)
        _bind(found, wanted, loc, fields[cols["name"]], fields[cols["id"]],
              header.plain()[cols["id"]], cell.section, dates)
    return found


def _venezia(raw, role, wanted):
    from white_list_archive.parsers import venezia_selective as vs

    vi = vs.vi
    pages, total, _ = vs.PROFILE[role]
    with vs.pdfplumber.open(BytesIO(raw)) as pdf:
        _require(len(pdf.pages) == pages)
        grid, counts, day = vi._read_pages(pdf.pages, role)
    _require(day.isoformat() == vs.DAY and len(grid) == len({(r.page, r.ordinal) for r in grid}) == total
             and counts["column_headers"] == 1
             and not any(counts[k] for k in ("opposite_title_pages", "conflicting_page_numbers",
                                              "continuation_blocked_rows", "outside_grid_identifiers"))
             and all(counts[k] == pages for k in ("title_pages", "grid_tables", "grid_pages", "dated_pages")))
    found = {}
    with vs.pypdfium2.PdfDocument(raw) as pdf:
        _require(len(pdf) == pages)
        for page_no, group in groupby(grid, key=lambda r: r.page):
            rows = {f"page-{r.page}!group-{r.ordinal}": r for r in group}
            if not rows.keys() & wanted.keys():
                continue
            with closing(pdf[page_no-1]) as page, closing(page.get_textpage()) as layer:
                for loc in rows.keys() & wanted.keys():
                    r = rows[loc]
                    _require(page.get_rotation() == 0 and vs._agrees(r, layer, *page.get_size()))
                    _, _, _, status, reason, _ = vs._item(r, role, day, True)
                    _require(reason in {"", "calendar", "identity", "status"}
                             and wanted[loc]["source_status"] in {"other_or_unknown", status})
                    (name,), (code,) = vi._field_slots(r.header)
                    dates = tuple(r.cells[i] for i in vi._witness(r, role)[1])
                    activities = [i for i, label in enumerate(vi._labels(r.header))
                                  if label.startswith(("attivit", "categoria", "settore", "sezione"))]
                    activity = r.cells[activities[0]] if len(activities) == 1 else None
                    _bind(found, wanted, loc, r.cells[name], r.cells[code], r.header[code], activity, dates)
    return found


def _savona(raw, role, wanted):
    from white_list_archive.acquisition import savona_intake as sv

    _require(role == "listed")
    grid, signals = sv._read(raw, role, sv.DEC23)
    _require(signals.get("footer_update_date") == sv.DEC23.day.isoformat()
             and signals["counts"]["role_in_title_rows"] == sv.DEC23.profile[role][0]
             and sv._confirmed_wording(grid, signals["pdfium_comparison"], sv.DEC23))
    selected = [r for r in grid if f"page-{r.page}!{r.row}" in wanted]
    _require(sv._cross_check(raw, selected)["all_cells_match"] == len(selected))
    found = {}
    for r in selected:
        loc = f"page-{r.page}!{r.row}"
        _require(r.role == role and wanted[loc]["source_status"] in {"other_or_unknown", r.status_candidate})
        dates = tuple(r.cells[i] for _, i, _ in r.dates)
        activity = r.cells[3] if sv._label(r.header[3]).startswith("attivit") else None
        _bind(found, wanted, loc, r.cells[1], r.cells[4], r.header[4], activity, dates)
    return found


def _fields(copies, targets, cohorts):
    needed = defaultdict(dict)
    for cohort in cohorts:
        for r in cohort:
            source, loc = r["source_key"], _locator(r)
            _require(loc not in needed[source] and key(r) == key(targets[source])
                     and r["capture_sha256"] == targets[source]["sha256"])
            allowed = {"listed", "renewal_update_in_progress"} if r["population_scope"] == "listed" else {"pending"}
            _require(r["source_status"] in allowed or len(cohort) > 1 and r["source_status"] == "other_or_unknown")
            needed[source][loc] = r
    evidence = {}
    for source, wanted in needed.items():
        area, _, _, role, day = key(targets[source])
        cfg = mixed.selective.config(area, role, day)
        _require(source != "savona-applicants" and key(cfg) == key(targets[source])
                 and cfg["sha256"] == targets[source]["sha256"])
        read = {"oristano": _oristano, "venezia": _venezia, "savona": _savona}[area]
        found = read(copies.read_digest_verified(cfg["sha256"]), role, wanted)
        _require(found.keys() == wanted.keys())
        evidence.update({_position(wanted[loc]): value for loc, value in found.items()})
    return evidence


def _split(cells):
    """Distinguish observations only. Coordinates, names and identifiers cannot split a pair."""
    activities = [activity for _, activity, _ in cells]
    dates = [dates for _, _, dates in cells]
    if all(activities) and len(set(activities)) == len(cells):
        return "activity"
    if all(dates) and len({len(v) for v in dates}) == 1:
        signatures = list(zip(activities, dates)) if all(activities) else dates
        if len(set(signatures)) == len(cells):
            return "calendar"
    elif all(activities):
        signatures = activities
    else:
        return "incomplete"
    return "partial" if len(set(signatures)) > 1 else "same_fields"


def _summary(counts, categories, total):
    """One disjoint partition per already public total. Never expose a second margin."""
    _require(counts.total() == total and counts.keys() <= set(categories))
    masked = {k for k in categories if not mixed.national._safe(counts[k], total)
              or 0 < counts[k] < total and any(0 < abs(n-counts[k]) < 10 for n in ANCHORS.get(k, ()))}
    if masked:
        others = [k for k in categories if counts[k] and k not in masked and counts[k] not in ANCHORS.get(k, ())]
        if others:
            masked.add(min(others, key=counts.get))
        elif len(masked) == 1 or sum(counts[k] for k in masked) < 10:
            masked = set(categories)
    return {k: None if k in masked else counts[k] for k in categories}


def run(store, path, current, supplement, *, activity=None):
    """Check all denominators before returning any counts. Never export rows or exceptions."""
    fixed = dict(publication_approved=False, recoverable_cards=None, decision_only_cards=None,
                 writes=0, approvals=0, publications=0)
    previous = logging.root.manager.disable
    stage = "products"
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            targets, cards = _products(path, current)
            stage = "selection"
            groups = mixed.national._groups(path, current, supplement)
            _require(len(groups) == 188 and sum(map(len, groups.values())) == 85088)
            stage = "evidence"
            copies = _Copies(store)
            observations = mixed._physical(copies, targets, groups)
            stage = "residual"
            rest, candidates = _residual(observations, cards, groups)
            stage = "overlap"
            singles, repeated, reasons = _cohorts(groups, observations, rest, candidates)
            stage = "fields"
            fields = _fields(copies, targets, singles+repeated)
            headings = Counter(fields[_position(row)][0] for row, in singles)
            for cohort in repeated:
                reasons[_split([fields[_position(row)] for row in cohort])] += len(cohort)
            stage = "balance"
            report = dict(fixed, status="compared", series=6, selected=2518, cards=921,
                          one_to_one=509, equal_multiplicity=412, minimal=1597, detailed=85088,
                          single_pair=112, repeated=521, headings=_summary(headings, SINGLE, 112),
                          reasons=_summary(reasons, REPEATED, 521))
            if activity is not None:
                import fiscal_activity_groups

                stage = "activities"
                _require(type(activity) is dict and not activity)
                activity.update(fiscal_activity_groups.run(report, copies, targets, repeated, fields))
            return report
    except (Exception, SystemExit) as exc:
        lines = [frame.lineno for frame in traceback.extract_tb(exc.__traceback__) if frame.filename == __file__]
        return dict(fixed, status="held_"+stage, local_lines=lines[-3:])
    finally:
        logging.disable(previous)
