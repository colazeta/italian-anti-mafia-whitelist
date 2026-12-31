"""One observation per frozen Ragusa group. Require every original section."""
from collections import defaultdict
from io import BytesIO

import depth_ragusa as reader
import fiscal_bound_sheets as bound
from fiscal_bound_sheets import companies, consultation, dossier, fiscal, residue, _require, _retain
from fiscal_sequence_sheets import BASE

LISTED = "ragusa-listed-observed-20261226"
REQUESTS = "ragusa-observed-20261221"


def _cells(raw, digest, entries):
    import fitz
    import pdfplumber

    # Repeat the approved physical traversal. Pair the second reading by
    # rectangle, never by ordinal in the sorted national supplement.
    rows = iter(entries)
    with pdfplumber.open(BytesIO(raw)) as doc, fitz.open(stream=raw, filetype="pdf") as other:
        for p, page in enumerate(doc.pages):
            for t, table in enumerate(page.find_tables()):
                for i, (grid, cells) in enumerate(zip(table.rows, table.extract(), strict=True)):
                    if len(cells) == 1 or (not p and not t and (i < 2 or (len(cells) == 9 and i < 5))):
                        continue
                    left, right, geometry, agreed, clear = next(rows)
                    _require(tuple((c or "").strip() for c in cells) == left)
                    cols = (0, len(left)-4, len(left)-3, len(left)-2)
                    exact = (geometry and agreed and clear and not left[-1] and not right[-1]
                             and not any(left[2:-4]) and not any(right[2:-4])
                             and dossier._pdf_agreement(other[p], grid.cells, left, cols, layout=True))
                    yield (digest, p+1, t+1, i+1), left, right, exact
            page.close()
    _require(next(rows, None) is None)


def _identity(row):
    return reader._text(row[0]), reader._text(row[1]), *row[-4:-1]


def _unanimous(identity, hits):
    """No majority rule. One disagreement, even in a single section, vetoes the group."""
    if not hits or len({loc[0] for loc, *_ in hits}) != len(hits):
        return None
    spellings = set()
    for _, left, right, exact in hits:
        if not exact or _identity(left) != identity or _identity(right) != identity:
            return None
        name = bound._display(left[0])
        if not name or not name.isprintable() or "".join(name.split()) != identity[0]:
            return None
        spellings.add((name, bound._display(left[1])))
    return next(iter(spellings))[0] if len(spellings) == 1 else None


def _projection(store, path, current, supplement, *, replay=None):
    index = dossier._products(path, current)
    sources, groups, _ = dossier._selection(path, current, supplement)
    plan = dossier._plan(sources)
    source = sources[LISTED]
    _require(source["presences"] == 209 and source["population_scope"] == "listed"
             and sources[REQUESTS]["presences"] == 42)
    pins = [*plan[LISTED], *plan[REQUESTS]]
    docs = [dossier._original(store, pin) for pin in pins]
    grids = [reader._document(k, raw) for k, raw in zip(reader.census.COUNTS, docs, strict=True)]
    applications = grids[-1][0]
    accepted = set()
    stats = reader._counts([(rows, legacy or all(signals)) for rows, legacy, signals in grids[:-1]],
                           applications, accepted)
    scope = fiscal.key(source)
    selected = groups[scope]
    _require(stats["listed"] == len(accepted) == len(selected) == 209 and stats["applicant"] == 42
             and [(r["name"], r["identifier_field_raw"]) for r in selected]
             == [(name, code) for name, _, code, _, _ in sorted(accepted)])
    members = defaultdict(list)
    physical = []
    cells = _cells if replay is None else replay.cells
    for pin, raw, (rows, legacy, signals) in zip(pins[:-1], docs[:-1], grids[:-1], strict=True):
        for loc, left, right, exact in cells(raw, pin["sha256"], rows):
            physical.append((loc, left, right))
            identity = _identity(left)
            if identity in accepted:
                _require(legacy or all(signals))
                members[identity].append((loc, left, right, exact))
    _require(len(physical) == stats["listed_rows"] == 657 and members.keys() == accepted
             and sum(map(len, members.values())) == 209 + stats["listed_repetitions"])
    compared = groups.copy()
    compared[scope] = []
    eligible, links = {}, []
    for row, identity in zip(selected, sorted(accepted), strict=True):
        hits = members[identity]
        places = tuple(sorted(loc for loc, *_ in hits))
        _require(len({p[0] for p in places}) == len(places))
        links.append(places)
        name = _unanimous(identity, hits)
        if name:
            code = identity[2]
            _require(code not in eligible)
            eligible[code] = (places, name, identity[3])
            row = dict(row, name=name)
        compared[scope].append(row)
    reviews = []
    targets = {LISTED: source}
    residue._classify(targets, compared, reviews=reviews)
    view = dossier._Review(targets, [r for r in reviews if r[2] in eligible])
    view.compare(compared, index)
    for loc, left, right in physical:
        view.observe(loc, left)
        view.observe(loc, right)
    for i, (left, right, *_) in enumerate(applications, 1):
        for cells in (left, right):
            view.observe((pins[-1]["sha256"], i), cells)
    for code, (key, name, queue) in view.pairs.items():
        places, original, day = eligible[code]
        _require(key == LISTED and name == original and queue == "source_review")
        if view.places[code] != set(places) or code in view.veto:
            continue
        # The complete tuple of physical coordinates is the locator for
        # this already selected observation. No new grouping by name/code.
        view.places[code] = {places}
        view.fields[code].append(dossier._Field((places, (0, -4, -3)), name, code, reader._date(day), True, True))
    if replay is not None:
        return replay.finish(store, current, view, members, docs[-1], applications, sources[REQUESTS],
                             compared, physical, index)
    payload = bound._extend(store, current, view, {}, BASE, 66670, 294)
    membership = dict(schema_version=1, method="ragusa_section_membership_v1", source=source,
                      counterpart=sources[REQUESTS], groups=sorted(links), publication_approved=False)
    return payload, membership


def retain(store, path, current, supplement):
    payload, membership = _projection(store, path, current, supplement)
    count = len(payload["observations"])
    _require(count == 294 or 304 <= count <= 503)
    digest, reused = _retain(store, membership)
    result = dict(status="private", membership=digest, groups=209, membership_reused=reused, publications=0)
    if count > 294:
        body = companies.encode(payload)
        _require(len(body) <= consultation.LIMIT)
        snapshot, reused = _retain(store, payload)
        _require(snapshot == companies.digest(body))
        result.update(count=count, sha256=snapshot, bytes=len(body), reused=reused)
    return result
