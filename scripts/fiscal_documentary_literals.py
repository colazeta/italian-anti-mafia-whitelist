"""Reproducible, private field projections. Never substitute these for source observations."""
from collections import Counter, defaultdict
import re

import fiscal_documentary_fields as previous
import fiscal_documentary_routes as first
from fiscal_documentary_routes import _require, companies, dossier, fiscal
from white_list_archive.publishing import official_names, source_positions

EXPECTED = {"format_review": 312, "spacing": 164, "literal_form": 417}
SPACE = re.compile(r"[ \t\r\n\v\f\xa0]+")
LABEL = re.compile(r"(?:C ?F|COD(?:ICE)? FISC(?:ALE)?|P ?I(?: ?V ?A)?|PART(?:ITA)? I ?V ?A)")
SEP = re.compile(r"[ \t\r\n\v\f\xa0./:|,;()&–—-]+")


def _display(text):
    """Only collapse within-cell whitespace. Preserve punctuation, case, and accents."""
    result = SPACE.sub(" ", text).strip(" ")
    if result and result.isprintable() and result == first.recovery._name(text):
        return result


def _literal(row):
    """Check all spans, including repetitions, without assigning a scheme."""
    if row.get("fiscal_hold") or row.get("reader_review"):
        return None
    raw = row.get("identifier_field_raw") or ""
    values = [v.get("raw_value") if isinstance(v, dict) else v for v in row.get("identifiers") or ()]
    if not values or not companies.valid_number(values[0]) or any(v != values[0] for v in values):
        return None
    number = values[0]
    hits = list(fiscal.TOKEN.finditer(raw))
    if not hits and SPACE.sub("", raw) == number and values == [number]:
        return number, [(0, len(raw))], "wrapped"
    if not hits or [h.group() for h in hits] != values:
        return None
    spans = [h.span() for h in hits]
    parts = []
    end = 0
    for start, stop in spans:
        parts.append(raw[end:start])
        end = stop
    parts.append(raw[end:])
    labels = SEP.sub(" ", " ".join(parts)).strip().upper()
    if labels and not re.fullmatch(rf"{LABEL.pattern}(?: (?:E )?{LABEL.pattern})*", labels):
        return None
    if not labels and any(re.search(r"[+=@-]", part) for part in (parts[0], parts[-1])):
        return None
    if re.match(r"[=+@-]", raw.lstrip()):
        return None
    return number, spans, "repeated" if len(hits) > 1 else "single"


def _sheet(source, inputs, selected):
    """The main replay already bound all workbook memberships to the private receipt."""
    import fiscal_workbooks as books
    (raw, grid), = inputs
    _require(companies.digest(raw) == source["sha256"])
    positions = []
    pairs = books.terni_groups(*grid, members=positions)["listed"]
    _require(len(pairs) == len(selected) == len(positions) == 383)
    rows, formulas, _ = grid
    blocked = dossier._terni_hidden(raw) | {i for i, _ in formulas}
    result = {}
    for n, (pair, group, record) in enumerate(zip(pairs, positions, selected, strict=True), 1):
        if record.get("fiscal_hold"):
            continue
        name, raw_value = pair
        _require(record["name"] == name and
                 record["identifier_field_raw"] == (raw_value if isinstance(raw_value, str) else ""))
        if (group and not blocked.intersection(group) and isinstance(raw_value, str)
                and all(rows[i][3] == raw_value and isinstance(rows[i][0], str)
                        and _display(rows[i][0]) == _display(name) for i in group)):
            # An entire A/B/E group is one occurrence. Never pick a favourite D cell.
            result[n] = [(1, i, 1, 4) for i in group]
    return result


class _Word:
    """Collect only aligned cells from the existing two-reader Word reconciler."""
    def __init__(self):
        self.pairs = defaultdict(list)

    def observe(self, location, cells):
        pass

    def add(self, *args):
        pass

    def wanted(self, source, value):
        return False

    def padding(self, source, loc, left, right, row, cols):
        a, b, _ = cols
        if not all(isinstance(r[k], str) for r in (left, right, row) for k in (a, b)):
            return
        if (_display(left[a]) == _display(right[a]) == _display(row[a])
                and left[b].strip(" ") == right[b].strip(" ") == row[b]):
            self.pairs[_display(row[a]), row[b]].append((loc[1], a+1, b+1))


def _locations(store, source, targets, selected, inputs):
    area, role = source["authority_key"], source["population_scope"]
    if area == "terni":
        return _sheet(source, inputs, selected)
    if area in ("venezia", "savona"):
        # In this same replay Venezia projected only cells with PDFium agreement.
        # Savona records a reader veto instead. Verify uniqueness across the whole series.
        pattern = r"page-\d+!group-\d+" if area == "venezia" else r"page-\d+!\d+"
        locs = [(r.get("source_fields") or {}).get("physical_locator") for r in selected]
        counts = Counter(locs)
        return {n: [loc] for n, loc in enumerate(locs, 1)
                if counts[loc] == 1 and re.fullmatch(pattern, loc or "")
                and not selected[n-1].get("reader_review")}
    pairs = defaultdict(list)
    if area == "vicenza":
        for hit in previous._vicenza(store, targets):
            if (hit.role == role and hit.same_text and hit.fiscal_heading and hit.positions
                    and len(hit.positions) == len(hit.columns)):
                pairs[_display(hit.pair[0]), hit.pair[1]].append(hit.positions)
    else:
        _require(area == "rovigo")
        witness = _Word()
        pin, = dossier._pins(source)
        dossier._word(dossier._original(store, pin), source, witness)
        pairs = witness.pairs
    keys = [(_display(r["name"]), r.get("identifier_field_raw")) for r in selected]
    counts = Counter(keys)
    return {i: pairs[k] for i, k in enumerate(keys, 1)
            if counts[k] == 1 and len(pairs.get(k, ())) == 1}


def _classify(name, number, overlap):
    if not name or not dossier._stem(name) or not first.national._label(name):
        return "name_review"
    conflict = overlap(name, number)
    if conflict:
        return conflict
    form = companies.corporate_name(name)
    if not form:
        return "name_review"
    if not form[1] or not dossier._privacy(name):
        return "privacy_review"
    return "semantic_review"


def _review(kind, row, locations, overlap):
    if not locations or row.get("reader_review") or row.get("fiscal_hold"):
        return None, "source_review"
    name = _display(row.get("name") or "")
    literal = _literal(row)
    if not literal:
        return None, "expression_review"
    number, spans, shape = literal
    if first._signals(row) != {number.lstrip("0")}:
        return None, "signal_review"
    if kind == "format_review":
        # Repeated numbers never become single source cells.
        normalized = dict(number=number, spans=spans, shape=shape)
    else:
        if not name:
            return None, "text_review"
        if kind == "spacing":
            _require(name != row["name"])
            normalized = dict(name=name)
        else:
            _require(kind == "literal_form" and name == row["name"])
            parsed = official_names.parse(name, companies.FORMS)
            corporate = companies.corporate_name(name)
            if not parsed or parsed["single_member"]:
                return None, "qualifier_review"
            if (not corporate or corporate[0] != parsed["form"]
                    or source_positions.literal(name, companies) != parsed["form"]):
                return None, "form_review"
            # Store only a corroborated form, never use it to reveal a withheld name.
            normalized = dict(form=parsed["form"])
    return normalized, _classify(name, number, overlap)


def _scope(items, overlap, *, fiscal_only=False):
    tally = Counter()
    selected = defaultdict(list)
    for key, cohort in items.items():
        for item in cohort:
            reason = first._routes(item, overlap)[0]
            tally[reason] += 1
            if reason not in ("field_review", "name_review") or (fiscal_only and reason != "field_review"):
                continue
            row = item["evidence"]
            kind = previous._field(row) if reason == "field_review" else previous._name(row)
            if kind in EXPECTED:
                selected[key].append((kind, item))
    expected = {"format_review": EXPECTED["format_review"]} if fiscal_only else EXPECTED
    _require(tally == previous.BASE and Counter(k for batch in selected.values() for k, _ in batch) == expected)
    return selected


def project(store, current, by_source, groups, overlap, inputs, *, fiscal_only=False):
    targets = {s["source_key"]: s for s in current if s["source_key"] in by_source}
    _require(targets.keys() == by_source.keys() and len(targets) == 9)
    result = []
    for key, items in _scope(by_source, overlap, fiscal_only=fiscal_only).items():
        source = targets[key]
        selected = groups[fiscal.key(source)]
        positions = _locations(store, source, targets, selected, inputs)
        seen = set()
        for kind, item in items:
            i, raw = item["ordinal"], item["evidence"]
            _require(1 <= i <= len(selected) and i not in seen)
            seen.add(i)
            record = selected[i-1]
            _require(all(record.get(k) == v for k, v in raw.items() if k != "physical_locator")
                     and raw.get("physical_locator") == (record.get("source_fields") or {}).get("physical_locator"))
            locations = positions.get(i)
            if fiscal_only:
                normalized, hold = _sequence(raw, locations)
            else:
                normalized, hold = _review(kind, raw, locations, overlap)
            result.append(dict(source=key, digest=source["sha256"], role=source["population_scope"],
                               ordinal=i, locations=locations, kind=kind, original=raw,
                               normalized=normalized, hold=hold, publication_approved=False))
    return result


def report(rows):
    _require(Counter(r["kind"] for r in rows) == EXPECTED)
    result = {}
    for kind, total in EXPECTED.items():
        # Keep the original and the normalized value together in memory only.
        buckets = defaultdict(Counter)
        for row in rows:
            if row["kind"] == kind:
                bucket = "verified" if row["normalized"] else "held"
                buckets[bucket][row["hold"]] += 1
        if any(c.total() < 10 for c in buckets.values()):
            # No exact small count, even by subtraction. Report a conservative bound.
            n = buckets["verified"].total()
            result[kind] = dict(total=total, verified_at_least=min(n, total-10)//10*10)
        else:
            result[kind] = {key: first._safe(counts) for key, counts in buckets.items()}
            _require(sum(sum(v.values()) for v in result[kind].values()) == total)
    return result


def _sequence(row, locations):
    """Recover only source intervals. Leave all whole-cell and national vetoes in force."""
    if not locations or row.get("fiscal_hold") or row.get("reader_review"):
        return None, "source_review"
    raw = row.get("identifier_field_raw") or ""
    if not raw or raw.lstrip().startswith(("=", "+", "-", "@")):
        return None, "expression_review"
    values = [v.get("raw_value") if isinstance(v, dict) else v for v in row.get("identifiers") or ()]
    if not values or not companies.valid_number(values[0]) or any(v != values[0] for v in values):
        return None, "value_review"
    code = values[0]
    hits = list(fiscal.TOKEN.finditer(raw))
    if not hits:
        if len(values) != 1 or SPACE.sub("", raw) != code:
            return None, "span_review"
        spans = [(m.start(), m.end()) for m in re.finditer("[0-9]+", raw)]
        return dict(spans=spans, mode="wrapped"), "layout_review"
    # Check every digit against the frozen structured field. A deduplicated
    # list is allowed only if every literal in the source is exactly equal.
    if len(values) not in (1, len(hits)) or any(m.group() != code for m in hits):
        return None, "value_review"
    if any(c.isnumeric() for c in fiscal.TOKEN.sub("", raw)):
        return None, "extra_digits"
    spans = [m.span() for m in hits]
    sequence = dict(spans=spans, mode="literal")
    if _literal(row) is None:
        return sequence, "label_review"
    if first._signals(row) != {code.lstrip("0")}:
        # Broad matching intentionally also sees windows crossing adjacent
        # literals. Retain the veto for matching; never treat a window as data.
        return sequence, "signal_review"
    return sequence, "semantic_review"


def _restore(raw, projection):
    """Read exactly the retained intervals, never silently sort or deduplicate."""
    intervals = projection["spans"]
    values = []
    end = 0
    for i, j in intervals:
        _require(type(i) is type(j) is int and end <= i < j <= len(raw))
        values.append(raw[i:j])
        end = j
    if projection["mode"] == "wrapped":
        _require("".join(values) == SPACE.sub("", raw))
        values = ["".join(values)]
    else:
        _require(projection["mode"] == "literal"
                 and [list(m.span()) for m in fiscal.TOKEN.finditer(raw)] == [list(v) for v in intervals])
    _require(values and companies.valid_number(values[0]) and len(set(values)) == 1)
    return values


def retain_spans(store, candidates):
    """A private index into the v2 receipt, without names, fiscal strings or new rows."""
    import recover_five_cells as storage

    total = EXPECTED["format_review"]
    _require(len(candidates) == total)
    payload = dict(schema_version=1, method="documentary_literal_spans_v1",
                   parent=first.RECEIPT, entries=[], publication_approved=False, binding_approved=False)
    seen = set()
    outcomes = defaultdict(Counter)
    for row in candidates:
        key = row["source"], row["ordinal"]
        _require(row["kind"] == "format_review" and key not in seen and row["publication_approved"] is False)
        seen.add(key)
        projection, reason = _sequence(row["original"], row["locations"])
        _require(projection == row["normalized"] and reason == row["hold"])
        outcomes["located" if projection else "held"][reason] += 1
        if projection:
            values = _restore(row["original"]["identifier_field_raw"], projection)
            _require({values[0]} == first.recovery._numbers(row["original"]))
            payload["entries"].append(dict(source=key[0], ordinal=key[1], **projection))
    n = len(payload["entries"])
    result = dict(total=total, single_promotions=0, new_cards=0)
    if n >= 10:
        digest, reused = storage._retain(store, payload)
        _require(digest == companies.digest(companies.encode(payload))
                 and storage._read(store, digest) == companies.encode(payload))
        result.update(receipt=digest, reused=reused)
    for key, counts in outcomes.items():
        if counts.total() >= 10:
            detail = first._safe(counts)
            if 0 < total-counts.total() < 10:
                result[key+"_at_least"] = (total-10)//10*10
            else:
                result[key] = detail
    return result
