"""Private field evidence for a fixed subset of the minimal review. No row outputs."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import logging
import os

import depth_replay as external
import depth_workbooks as catalog
import fiscal_minimal_review as prior
from white_list_archive.publishing import companies, official_names, source_positions

# 36 original reads made with a verified catalogue manifest, plus two
# digest-only Word reads. Counting both passes does not mean distinct files.
MAX_BYTES = 16 * 1024 * 1024
EXTERNAL = ("sondrio", "varese")
MONZA = "monza-e-della-brianza"


def _require(test):
    if not test:
        raise ValueError("Unverified documentary evidence")


def _plans(area):
    if area in EXTERNAL:
        # The existing depth_replay.restore checks the catalogue receipt
        # hash BEFORE read_verified, then verifies every object and URL.
        return [((source, cid), None) for source, cid, _ in external.receipts(area)]
    key = "vicenza-28" if area == "vicenza" else area
    pins = catalog.pins(key)
    if area == "latina":
        return [(p["sha256"], p) for p in pins]
    return list(zip(catalog.PAIRS[key], pins, strict=True))


class Inputs:
    """Observe only successful reader calls. Never replace or suppress a store check."""

    def __init__(self, store):
        self._store = store
        self._plan, self._copies, self._held = {}, {}, set()
        self._manifests = {}
        self._bytes = 0
        for area in READERS:
            try:
                for key, pin in _plans(area):
                    _require(key not in self._plan)
                    self._plan[key] = (area, pin)
            except Exception:
                self._held.add(area)

    @property
    def client(self):
        return self._store.client

    @property
    def config(self):
        return self._store.config

    def _remember(self, key, raw, manifest=None):
        if key not in self._plan:
            return
        area, pin = self._plan[key]
        try:
            _require(type(raw) is bytes and 0 < len(raw) <= external.tables.LIMIT)
            digest = sha256(raw).hexdigest()
            if pin is not None:
                _require(len(raw) == pin["byte_size"] and digest == pin["sha256"])
            if manifest is not None:
                from white_list_archive.storage.capture_catalogue import _manifest_sha256
                _require(digest == manifest["sha256"] and len(raw) == manifest["byte_size"])
                day = "2026-12-28" if area == "vicenza" else "2026-12-26"
                url = manifest["resource_url"]
                _require(manifest["captured_at"][:10] == day and url == manifest["resolved_url"])
                _require(pin is None or pin["url"] == url)
                proof = _manifest_sha256(manifest)
                _require(self._manifests.setdefault(key, proof) == proof)
            else:
                _require(area == "latina" and digest == key)
                url = pin["url"]
            # Keep verified bytes, content and URL digests plus the manifest
            # digest above for the catalogue-backed reads.
            entry = (raw, digest, sha256(url.encode()).hexdigest())
            if key in self._copies:
                _require(self._copies[key] == entry)
                return
            _require(self._bytes + len(raw) <= MAX_BYTES)
            self._copies[key] = entry
            self._bytes += len(raw)
        except Exception:
            # Holding this audit must not affect the original fiscal reader.
            self._held.add(area)

    def read_verified(self, manifest):
        raw = self._store.read_verified(manifest)
        if isinstance(manifest, dict):
            key = manifest.get("source_key"), manifest.get("capture_id")
            if all(isinstance(v, str) for v in key):
                self._remember(key, raw, manifest)
        return raw

    def read_digest_verified(self, digest):
        raw = self._store.read_digest_verified(digest)
        if isinstance(digest, str):
            self._remember(digest, raw)
        return raw

    def close(self):
        self._copies.clear()
        self._manifests.clear()
        self._plan.clear()
        self._bytes = 0

    def _documents(self, area, selected):
        _require(area not in self._held)
        proofs = _plans(area)
        parts, urls = [], []
        for key, pin in proofs:
            _require(self._plan[key] == (area, pin))
            raw, digest, url = self._copies[key]
            _require(sha256(raw).hexdigest() == digest)
            parts.append(raw)
            urls.append(url)
        if area in EXTERNAL:
            external.verify_order(area, parts, urls)
            for role, item in selected.items():
                _require(item["reference_date"] == "2026-12-26"
                         and item["source_url"] == external.tables.LANDING.format(area))
                if area == "sondrio":
                    _require(item["digest_basis"] == "raw"
                             and item["sha256"] == sha256(parts[1 if role == "applicant" else 2]).hexdigest())
                else:
                    _require(role == "listed" and item["digest_basis"] == "semantic")
        else:
            for role, item in selected.items():
                _, pin = proofs[0 if role == "listed" else -1]
                _require(item["digest_basis"] == "raw" and item["source_url"] == pin["url"]
                         and item["sha256"] == pin["sha256"])
        return parts


@dataclass(frozen=True, repr=False)
class _Trace:
    """All physical occurrences of one selection, confined to this process."""
    role: str
    pair: tuple
    positions: tuple
    fiscal_heading: bool
    event_date: bool
    literal_status: bool = False
    same_text: bool = True
    # One physical (header row, column, label) per occurrence. Rows and
    # columns here are one-based, independent of the legacy row locators.
    columns: tuple = ()


def _spezia(parts, selected):
    import depth_la_spezia as sp

    accepted = []
    metrics = sp.review_metrics(sp.diagnostics(*parts, fiscal=accepted))
    tables = sp.review_source_content(parts[0], "listed")["tables"]
    found, headers = defaultdict(list), {}
    for t, (table, rows) in enumerate(zip(tables, sp._grids(parts[0], "listed"), strict=True), 1):
        section = table["single_section_label_candidate"]
        if not (section and table["exact_first_row_header"] and rows[0][2]):
            continue
        headers[t] = rows[0][0][2]
        for i, (left, right, aligned) in enumerate(rows[1:], 2):
            if aligned and left == right and len(left) == 6:
                found[left[0], left[2]].append(((0, t, i), section, left))
    occurrences = 0
    for pair in accepted:
        records = found[pair]
        _require(len({r for _, _, r in records}) == 1
                 and len(records) == len({s for _, s, _ in records}))
        occurrences += len(records)
        yield _Trace("listed", pair, tuple(p for p, _, _ in records), True, True,
                     columns=tuple((1, 3, headers[p[1]]) for p, _, _ in records))
    _require(occurrences == metrics["listed"] + metrics["listed_repetitions"])


def _latina(parts, selected):
    import depth_latina as lat

    _require(lat.paired.PAIRS["latina"] == lat.paired._LATINA_REVIEW_PAIR)
    for role, raw in zip(("listed", "applicant"), parts, strict=True):
        _require(lat.paired._LATINA_REVIEW_PAIR[role] == (sha256(raw).hexdigest(), len(raw)))
    listed = lat._grids(parts[0], "listed")
    apps = lat._grids(parts[1], "applicant")
    accepted = []
    metrics = lat._screen(listed, apps, fiscal=accepted)
    left, right = (buf[0] for buf in listed)
    headers = lat._headers(left)
    found, active, bindings = defaultdict(list), None, {}
    for i, (a, b) in enumerate(zip(left, right, strict=True)):
        if i in headers:
            active = headers[i][0]
            head = (i + 1, active[2] + 1, a[active[2]])
        elif active and a == b and len(a) == 7:
            found[a[active[0]], a[active[2]]].append((0, i))
            bindings[i] = head
    _require(sum(len(found[p]) for p in accepted) == metrics["listed"] + metrics["listed_repetitions"])
    for pair in accepted:
        yield _Trace("listed", pair, tuple(found[pair]), True, True,
                     columns=tuple(bindings[i] for _, i in found[pair]))

    # Reuse the two full Word grids, including rejected rows. A date
    # normalised to the same day does not certify identical literal text.
    def dated(grid):
        _, items, _ = lat.word._reconcile(*grid, "applicant")
        rows = {}
        for i, cells, cols in items:
            fields = ("name", "identifier", "application_date")
            if len(cells) != 7 or any(len(cols.get(f, [])) != 1 for f in fields):
                continue
            idx = tuple(cols[f][0] for f in fields)
            name, number, day = (cells[k] for k in idx)
            dates = list(lat.word._dates(day))
            if (len(set(idx)) == 3 and name and lat.word._IDS.fullmatch(number)
                    and lat.word._DATE.fullmatch(day) and len(dates) == 1
                    and dates[0][0] and "2012-01-01" <= dates[0][0] <= "2026-12-25"):
                _require(i not in rows)
                normalized = list(cells)
                normalized[idx[2]] = dates[0][0]
                rows[i] = (idx, tuple(normalized), day)
        return rows

    first, second = map(dated, apps)
    # Bind the single applicant heading in both readings. A mere position
    # or a guessed column number supplies no evidence of an identifier type.
    headings = {}
    for i, (a, b) in enumerate(zip(apps[0][0], apps[1][0], strict=True)):
        if a == b and len(a) == 7:
            cols = lat.word._columns(a)
            if all(len(cols.get(k, [])) == 1 for k in ("name", "identifier", "application_date")):
                layout = tuple(cols[k][0] for k in ("name", "identifier", "application_date"))
                headings[i] = (layout, (i+1, layout[1]+1, a[layout[1]]))
    common = defaultdict(list)
    for i, (idx, cells, day) in first.items():
        if i in second and second[i][:2] == (idx, cells):
            common[idx, cells].append(((1, i), day == second[i][2]))
    for (idx, cells), group in common.items():
        binding = tuple(head for i, (layout, head) in headings.items()
                        if layout == idx and all(i < point[1] for point, _ in group))
        yield _Trace("applicant", (cells[idx[0]], cells[idx[1]]), tuple(p for p, _ in group),
                     True, all(agree for _, agree in group),
                     columns=binding * len(group) if len(headings) == len(binding) == 1 else ())


def _mantova(parts, selected):
    import depth_mantova as m

    raw, = parts
    m.review(raw)
    rows = m.base._xml_rows(raw)
    _, formulas = m._layout(raw)
    _, listed, applicants = m._select(rows, formulas)
    for role, indices in (("listed", listed), ("applicant", applicants)):
        for i in indices:
            _require(i not in formulas)
            # For a new request R dates the review, not the application.
            yield _Trace(role, (rows[i][0], rows[i][3]), ((0, i),), True, role == "listed",
                         columns=((16, 15, rows[16][3]),))


def _monza(parts, selected, *, witness=None):
    import depth_monza as mb
    import fitz
    import pdfplumber

    raw, = parts
    grid = mb.grid
    _require(len(raw) == grid.SIZE and sha256(raw).hexdigest() == grid.DIGEST and grid._HEADER[2] == "")
    observations = []

    def inspect(page, boxes, left, right, aligned):
        if witness is not None:
            witness(page, boxes, left, right, aligned)
        observations.append(((0, page.number, boxes[0][1]), (left[0], left[2]),
                             mb._listing(page, boxes, left, right, aligned), bool(left[5]),
                             left[0] == right[0] and left[2] == right[2]))

    with fitz.open(stream=raw, filetype="pdf") as doc, pdfplumber.open(BytesIO(raw)) as other:
        rows = grid._read(doc, other, inspect_row=inspect)
        names, numbers = Counter(r[0] for r in rows), Counter(r[1] for r in rows)
        listed = legacy = apps = 0
        for (name, code, page, boxes), observation in zip(rows, observations, strict=True):
            point, pair, enrolled, renewal, agree = observation
            _require(not (enrolled and boxes is not None) and page == point[1])
            if names[name] != 1 or numbers[code] != 1:
                continue
            if enrolled:
                listed += 1
                legacy += int(not renewal)
                role = "listed"
            elif boxes and all(grid._blank(doc[page], box) for box in boxes):
                apps += 1
                role = "applicant"
            else:
                continue
            # Column three has no heading. It remains a collision check.
            yield _Trace(role, pair, (point,), False, True, same_text=agree)
        mb.review_metrics(dict(listed=listed, legacy_retained=legacy, applicant=apps,
                               held_rows=len(rows) - listed - apps))


def _sondrio(parts, selected):
    import depth_sondrio as s

    _require(parts[1:3] == parts[4:6])
    app_header, *apps = s.applications._read(parts[1])
    listed_header, *rows = s._listed(parts[2])
    accepted = {"listed": [], "applicant": []}
    metrics = s._review(apps, rows, fiscal=accepted)
    found = defaultdict(list)
    for i, row in enumerate(rows, 2):
        found[row[3]].append(((2, i), row[1]))
    total = 0
    for pair in accepted["listed"]:
        occurrences = found[pair[1]]
        total += len(occurrences)
        # Request/renewal date and expiry, no literal listing date.
        yield _Trace("listed", pair, tuple(p for p, _ in occurrences), True, False,
                     same_text=all(name == pair[0] for _, name in occurrences),
                     columns=((1, 4, listed_header[3]),) * len(occurrences))
    _require(total == metrics["listed_agree_rows"])
    for pair in accepted["applicant"]:
        point, = ((1, i) for i, row in enumerate(apps, 2) if (row[1], row[4]) == pair)
        yield _Trace("applicant", pair, (point,), True, True, columns=((1, 5, app_header[4]),))


def _varese(parts, selected):
    import depth_varese as v

    for idx in (1, 13):
        v.base.check_index(parts[idx])
    # Both ordered passes and the physical geometry have already been
    # checked by fiscal_remaining.paired. Compare the selected full-grid
    # fingerprint again, not a reconstruction from accepted rows.
    grids = [v._read(raw, section)[1] for section, raw in enumerate(parts[2:12])]
    _require(v._digest([v._TITLES, v.base._HEADER, grids]) == selected["listed"]["sha256"])
    admitted = v._reconcile(grids)
    found = defaultdict(list)
    for section, grid in enumerate(grids):
        # Page lengths were checked against both tables and the drawn
        # rectangles. Count every physical body row before filtering.
        positions = ((section + 2, page, i) for page, size in enumerate(v._SIZES[section], 1)
                     for i in range(2, size + 2))
        for point, (left, right, uncut, clear) in zip(positions, grid, strict=True):
            if left in admitted:
                _require(clear and left == right and tuple(map(v.base._text, left)) == uncut
                         and v.base._candidate(left))
                found[left].append(point)
    for row, sections in admitted.items():
        _require([p[0] - 2 for p in found[row]] == sections)
        yield _Trace("listed", (row[1], row[4]), tuple(found[row]), True, True, True,
                     columns=((1, 5, v.base._HEADER[4]),) * len(found[row]))


def _vicenza(parts, selected):
    import depth_vicenza as v

    for role, raw in zip(("listed", "applicant"), parts, strict=True):
        _require(v.PINS_28[role] == (sha256(raw).hexdigest(), len(raw)))
    listed, applicants = (v._table(raw, role, [0], partitions=v._PARTITIONS_28, current=True)
                          for raw, role in zip(parts, ("listed", "applicant"), strict=True))
    _require(len(applicants) == selected["applicant"]["presences"])
    veto = {v._name(row["name"]) for _, _, row in applicants}
    accepted = []
    v._analyse(listed, "listed", veto, cutoff=v._CAPTURE_28, accepted=accepted)
    summary, grid, _, _ = v.intake._read(parts[0], "listed")
    columns = {k: j - 1 for k, (j,) in summary["header_columns"].items()}
    col = columns["identifier"]
    headings = [(r.number, col+1, r.values[col]) for r in grid if r.kind == "header"]
    physical = (r for r in grid if r.kind not in {"header", "blank", "unresolved_single"})
    found = defaultdict(list)
    for row, (section, held, fields) in zip(physical, listed, strict=True):
        _require(fields == {k: row.values[j] for k, j in columns.items()})
        if not held:
            found[tuple(sorted(fields.items()))].append((0, section, row.number))
    for row in accepted:
        points = found[tuple(sorted(row.items()))]
        _require(len({p[1] for p in points}) == len(points))
        # A blank status is never converted into the word 'listed'.
        status = v.intake._status(row["status"]) == "listed"
        yield _Trace("listed", (row["name"], row["identifier"]), tuple(points), True, True, status,
                     columns=tuple(headings[section - 1] for _, section, _ in points))


READERS = {"la-spezia": _spezia, "latina": _latina, "mantova": _mantova, MONZA: _monza,
           "sondrio": _sondrio, "varese": _varese, "vicenza": _vicenza}


def _baseline(path, current, supplement):
    """Freeze the earlier comparison, down to its filters and all collision vetoes."""
    groups = prior._groups(path, current, supplement)
    _require(len(groups) == 188 and sum(map(len, groups.values())) == 85088)
    isolated, expected, counts = defaultdict(set), defaultdict(Counter), defaultdict(Counter)
    candidates = []
    for key, rows in groups.items():
        source = key[2]
        if source not in prior.TARGETS:
            continue
        for row in rows:
            name, code = row["name"], row["identifier_field_raw"]
            expected[source][name, code] += 1
            if not companies.valid_number(code):
                counts[source]["field_review"] += 1
            elif (source_positions.literal(name, companies) is None
                  or official_names.MIXED.search(companies._fold(name))):
                counts[source]["name_review"] += 1
            else:
                candidates.append((source, name, code))
    for source, name, code, outcome in prior._pair_outcomes(groups, candidates):
        counts[source][outcome] += 1
        if outcome == "single_pair":
            _require(expected[source][name, code] == 1)
            isolated[source].add((name, code))
    _require({k: c.total() for k, c in counts.items()} == prior.TARGETS)
    summary = prior._summary(counts)
    _require(len(counts) == 11 and summary["rows"] == 1362
             and summary["outcomes"]["single_pair"] == sum(map(len, isolated.values())) == 1178
             and summary["outcomes"]["ambiguous"] == 134)
    masked = {s for s, n in summary["single_pair_by_series"].items() if n is None}
    return expected, isolated, masked


def _fields(trace):
    # Count a literal marker, never a legal finding. An unsupported or
    # annotated name is not edited to pass the narrower two-parser screen.
    name, number = trace.pair
    _require(companies.valid_number(number))
    parsed = official_names.parse(name, companies.FORMS) if trace.same_text else None
    strict = companies.corporate_name(name) if parsed else None
    marker = bool(parsed and not source_positions.MIXED.search(companies._fold(name)))
    corporate = bool(marker and strict and strict[0] == parsed["form"] and parsed["name"] == name
                     and not parsed["annotation"] and not parsed["abbreviation"])
    joint = corporate and trace.fiscal_heading and trace.event_date
    return dict(position_and_role=True, same_pair=trace.same_text,
                explicit_form=marker, corporate_form=corporate,
                fiscal_heading=trace.fiscal_heading, event_date=trace.event_date,
                literal_status=trace.literal_status,
                joint_documentary=joint, joint_with_status=joint and trace.literal_status)


def _measure(traces, selected, expected, isolated):
    # Reconcile the entire target multiset, including rows that could
    # never contribute to a positive field count. No positional zip with
    # fiscal output, name-based join or borrowing from the other role.
    seen, pairs, measured = set(), defaultdict(Counter), []
    for trace in traces:
        source = selected[trace.role]["source_key"]
        _require(source in expected and trace.positions)
        for point in trace.positions:
            _require(point not in seen)
            seen.add(point)
        pairs[source][trace.pair] += 1
        if trace.pair in isolated[source]:
            measured.append((source, _fields(trace)))
    targets = {s["source_key"] for s in selected.values() if s["source_key"] in prior.TARGETS}
    _require(targets and pairs == {s: expected[s] for s in targets})
    return measured, len(targets)


def _coverage(measured, masked):
    """Publish national marginals only. Protect all joint cells, not just each margin."""
    _require(len(measured) == 1178)
    published = {}
    basis = []
    for field in measured[0][1]:
        trial = basis + [field]
        partitions = Counter()
        hidden = defaultdict(Counter)
        for source, values in measured:
            profile = tuple(values[k] for k in trial)
            _require(all(type(v) is bool for v in profile))
            partitions[profile] += 1
            if source in masked:
                hidden[profile][source] += 1
        # Do not isolate a previously masked series by subtracting known
        # per-series counts. Keep at least two such series in each split.
        if min(partitions.values()) < 10 or any(
                len(group) < 2 or not prior._safe(group.total(), sum(prior.TARGETS[s] for s in group))
                for group in hidden.values()):
            published[field] = None
        else:
            published[field] = sum(values[field] for _, values in measured)
            basis = trial
    return published


def run(store, path, current, supplement, *, on_columns=None):
    """Reuse all three protected fiscal loops. Only the opt-in callback may access the archive."""
    result = dict(publication_approved=False, recoverable_cards=None)
    previous = logging.root.manager.disable
    stage = "baseline"
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            expected, isolated, masked = _baseline(path, current, supplement)
            stage = "sources"
            _require(isinstance(store, Inputs))
            verified, measured, holds = 0, [], set()
            evidence = {}
            for area, read in READERS.items():
                step = "inputs"
                try:
                    items = [s for s in current if s["authority_key"] == area]
                    selected = {s["population_scope"]: s for s in items}
                    roles = {"listed"} if area == "varese" else {"listed", "applicant"}
                    _require(set(selected) == roles and len(selected) == len(items))
                    parts = store._documents(area, selected)
                    step = "reader"
                    traces = list(read(parts, selected))
                    step = "positions"
                    profiles, n = _measure(traces, selected, expected, isolated)
                    verified += n
                    measured.extend(profiles)
                    if on_columns is not None:
                        evidence[area] = (selected, traces)
                except Exception:
                    holds.add(step)
            result.update(rows=1362, isolated=1178, verified_series=verified)
            if holds:
                # A partial report must not expose a small difference when
                # compared with a later, complete pass.
                return dict(result, status="held_sources", stages=sorted(holds))
            _require(verified == 11 and len(store._copies) == len(store._plan) == 38)
            stage = "fields"
            coverage = _coverage(measured, masked)
            report = dict(result, status="compared", inputs=38, coverage=coverage)
            if on_columns is not None:
                stage = "columns"
                on_columns(report, evidence)
            return report
    except Exception:
        return dict(result, status="held_" + stage)
    finally:
        if isinstance(store, Inputs):
            store.close()
        logging.disable(previous)
