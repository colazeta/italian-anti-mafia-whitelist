"""Private, non-additive PDF witnesses for Monza and Ragusa."""
from collections import Counter, defaultdict
from contextlib import closing
from io import BytesIO
import json

import check_monza_observation as mb
import fiscal_access_sources as sources
import fiscal_ragusa_sections as rg
from fiscal_paired_requests import BASE, _read, _retain, _require, bound, companies, consultation, dossier, fiscal, residue

DECEMBER = "0bff9dd2d9f88ad6fef7435c10202a862aa19339657c6dcc1cc9fe2a8876458d"


def _literal(left, right):
    if (len(left) != 7 or len(right) != 7 or None in left or None in right
            or left[2] != right[2] or left[4:] != right[4:]):
        return None
    values = tuple(map(bound._display, left))
    if values == tuple(map(bound._display, right)) and values[0] and values[1] and values[3]:
        return values


def _december(raw):
    import fitz
    import pdfplumber

    # A new document can only corroborate. Do not copy its heading,
    # classification, dates or text into the October selection.
    all_rows, by_value, labels = [], defaultdict(list), set()
    with fitz.open(stream=raw, filetype="pdf") as doc, pdfplumber.open(BytesIO(raw)) as other:
        _require(0 < len(doc) == len(other.pages) <= 350)
        for i, source in enumerate(other.pages):
            page = doc[i]
            tables, peers = source.find_tables(), page.find_tables().tables
            if len(tables) != 1 or len(peers) != 1:
                return [], {}, "unknown"
            left, right = tables[0], peers[0]
            a, b = left.extract(), right.extract()
            if not a or len(a) != len(b):
                return [], {}, "unknown"
            header = tuple(map(mb._compact, a[0]))
            if (header != tuple(map(mb._compact, b[0])) or header[:2] != mb._HEADER[:2]
                    or header[3:] != mb._HEADER[3:]):
                return [], {}, "unknown"
            labels.add(header[2])
            top = 147.6
            for j, (one, two, x, y) in enumerate(zip(left.rows, right.rows, a, b, strict=True)):
                try:
                    top = mb._geometry(one.cells, two.cells, top)
                except ValueError:
                    return [], {}, "unknown"
                if not j:
                    continue
                loc = DECEMBER, i, one.cells[0][1] if one.cells[0] else -1
                all_rows.append((loc, x, y))
                if None in one.cells or page.first_annot or page.first_widget:
                    continue
                literal = _literal(x, y)
                if literal and all(mb._blank(page, one.cells[k]) == (not x[k]) for k in (4, 5, 6)):
                    by_value[literal].append(loc)
            source.close()
    return all_rows, by_value, "blank" if labels == {""} else "other"


def _monza(store, path, current, supplement):
    index = dossier._products(path, current)
    groups = dossier.national._groups(path, current, supplement)
    targets = {s["source_key"]: s for s in current if s["authority_key"] == sources.MONZA}
    _require(len(targets) == 2 and all(s["sha256"] == mb.DIGEST and s["reference_date"] == mb.OBSERVED
                                       and s["source_url"] == mb.URL for s in targets.values()))
    raw = dossier._original(store, dict(sha256=mb.DIGEST, byte_size=mb.SIZE))
    grid, literals = [], {}

    def inspect(page, boxes, left, right, aligned):
        loc = mb.DIGEST, page.number, boxes[0][1]
        grid.append((loc, left, right))
        if aligned and not page.first_annot and not page.first_widget:
            literals[loc] = _literal(left, right)

    traces = list(sources._monza([raw], None, witness=inspect))
    _require(Counter(t.role for t in traces) == {"listed": 116, "applicant": 49})
    other, peers, heading = _december(dossier._original(store, dict(sha256=DECEMBER, byte_size=1037539)))
    compared = groups.copy()
    confirmed, links = {}, []
    for key, item in targets.items():
        role = item["population_scope"]
        scope = fiscal.key(item)
        rows = groups[scope]
        selected = {t.pair: t for t in traces if t.role == role}
        _require(Counter((r["name"], r["identifier_field_raw"]) for r in rows) == Counter(selected.keys()))
        compared[scope] = []
        for record in rows:
            pair = record["name"], record["identifier_field_raw"]
            trace = selected[pair]
            point, = trace.positions
            loc = mb.DIGEST, *point[1:]
            cells = literals.get(loc)
            if cells and len(peers.get(cells, ())) == 1:
                witness, = peers[cells]
                links.append((key, loc, witness))
                # The blank-headed value is only a uniqueness and collision veto.
                # Role and date come solely from the headed October cells.
                day = 6 if role == "listed" else 4
                if cells[day] and cells[2] == pair[1] and bound._display(pair[0]) == cells[0]:
                    confirmed[key, pair[1]] = loc, witness, cells, day
                    record = dict(record, name=cells[0])
            compared[scope].append(record)
    reviews = []
    residue._classify(targets, compared, reviews=reviews)
    candidates = [r for r in reviews if (r[0], r[2]) in confirmed]
    view, peer = (dossier._Review(targets, candidates) for _ in range(2))
    view.compare(compared, index)
    for reader, rows in ((view, grid), (peer, other)):
        for loc, left, right in rows:
            reader.observe(loc, left)
            reader.observe(loc, right)
    for key, name, number, queue in candidates:
        loc, witness, cells, day = confirmed[key, number]
        _require(queue == "source_review" and cells[0] == name)
        if number not in peer.veto and peer.places[number] == {witness}:
            view.add(key, loc, cells, (0, 2, day), True, True)
    return bound._extend(store, current, view, {}, BASE, 77112, 333), links, heading


def _full_cells(left, right, third, columns):
    # The word stream has no spaces. Require literal punctuation, case
    # and spacing independently on both full-cell extractions.
    return all(rg.reader._text(left[k]) == rg.reader._text(right[k])
               and left[k] and (bound._display(left[k]) == bound._display(value) if k in (0, 1)
                                else left[k] == value.strip(bound.EDGE))
               for k, value in zip(columns, third, strict=True))


def _cells(raw, digest, entries, *, applicant=False):
    import fitz
    import pdfplumber
    import pypdfium2 as pdfium

    rows = iter(entries)
    headed = not applicant
    with pdfplumber.open(BytesIO(raw)) as doc, closing(pdfium.PdfDocument(raw)) as peer, \
            fitz.open(stream=raw, filetype="pdf") as controls:
        _require(len(doc.pages) == len(peer) == len(controls))
        for p, page in enumerate(doc.pages):
            with closing(peer[p]) as other, closing(other.get_textpage()) as text:
                width, height = other.get_size()
                aligned = (page.rotation == other.get_rotation() == controls[p].rotation and abs(width-page.width) < .25
                           and abs(height-page.height) < .25 and not controls[p].first_annot
                           and not controls[p].first_widget)
                for t, table in enumerate(page.find_tables()):
                    data = table.extract()
                    if applicant and p == t == 0:
                        heading = dossier._header(data[:2], "applicant")
                        headed = bool(heading and heading[1] == (0, 3, 5))
                    for i, (grid, cells) in enumerate(zip(table.rows, data, strict=True)):
                        if len(cells) == 1 or (not p and not t and (i < 2 or (len(cells) == 9 and i < 5))):
                            continue
                        left, right, geometry, agreed, clear = next(rows)
                        _require(tuple((c or "").strip() for c in cells) == left)
                        cols = (0, 1, 3, 5) if applicant else (0, 1, len(left)-4, len(left)-3, len(left)-2)
                        exact = False
                        if (headed and aligned and geometry and agreed and clear and not left[-1] and not right[-1]
                                and not any(left[2:-4]) and not any(right[2:-4])):
                            third = []
                            for j in cols:
                                rect = fitz.Rect(grid.cells[j]) * controls[p].derotation_matrix
                                box = rect * ~controls[p].transformation_matrix
                                third.append(text.get_text_bounded(*box, errors="strict"))
                            exact = _full_cells(left, right, third, cols)
                        yield (digest, p+1, t+1, i+1), left, right, exact
            page.close()
    _require(next(rows, None) is None)


class _Ragusa:
    cells = staticmethod(_cells)

    @staticmethod
    def finish(store, current, view, members, raw, applications, item, compared, physical, index):
        links = [tuple(sorted(loc for loc, *_ in hits)) for identity, hits in members.items()
                 if rg._unanimous(identity, hits)]
        listed = bound._extend(store, current, view, {}, BASE, 77112, 333)
        key = rg.REQUESTS
        _require(item["sha256"] == companies.digest(raw) and item["population_scope"] == "applicant")
        scope = fiscal.key(item)
        rows = list(_cells(raw, item["sha256"], applications, applicant=True))
        _require(len(rows) == len(compared[scope]) == 42)
        revised, accepted = [], {}
        for record, (loc, left, right, exact) in zip(compared[scope], rows, strict=True):
            _require(record["name"] == left[0] and record["identifier_field_raw"] == left[3])
            if exact and not left[4] and not right[4] and rg.reader._date(left[5]):
                record = dict(record, name=bound._display(left[0]))
                accepted[record["name"], left[3]] = loc, left
            revised.append(record)
        compared[scope] = revised
        reviews = []
        residue._classify({key: item}, compared, reviews=reviews)
        applicants = dossier._Review({key: item}, reviews)
        applicants.compare(compared, index)
        for loc, left, right, *_ in [*physical, *rows]:
            applicants.observe(loc, left)
            applicants.observe(loc, right)
        for _, name, number, queue in reviews:
            if (name, number) in accepted:
                loc, left = accepted[name, number]
                _require(queue == "source_review")
                applicants.add(key, loc, [name, *left[1:]], (0, 3, 5), True, True)
        requests = bound._extend(store, current, applicants, {}, BASE, 77112, 333)
        return listed, requests, links


def retain(store, path, current, supplement):
    base = json.loads(_read(store, BASE))["observations"]
    original = {companies.encode(row) for row in base}
    _require(len(original) == len(base) == 333)
    result = dict(publications=0)
    additions = []
    for area in ("monza", "ragusa"):
        try:
            if area == "monza":
                data, links, header = _monza(store, path, current, supplement)
                result["december_column"] = header
                products = (data,)
            else:
                listed, requests, links = rg._projection(store, path, current, supplement, replay=_Ragusa)
                products = (listed, requests)
            batch = []
            for product in products:
                records = product["observations"]
                _require(original <= {companies.encode(r) for r in records})
                batch.extend(r for r in records if companies.encode(r) not in original)
            if len(links) >= 10:
                digest, _ = _retain(store, dict(schema_version=1, method=area+"_pdf_witness_v1",
                                                selection=dossier.national.SELECTION, links=sorted(links),
                                                publication_approved=False))
                result[area] = digest
            else:
                result[area] = "held"
            additions.extend(batch)
        except (Exception, SystemExit) as exc:
            import traceback
            lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__) if f.filename == __file__]
            result[area] = ["blocked", type(exc).__name__, lines]
    if any(isinstance(v, list) and v[0] == "blocked" for v in result.values()):
        result["incomplete"] = True
    if additions:
        rows = sorted(base+additions, key=companies.encode)
        _require(len({dossier._stem(r["name"]) for r in rows}) == len(rows))
        counts = Counter((r["authority"], r["role"]) for r in additions)
        _require(all(v >= 10 for v in counts.values()))
        payload = dict(schema_version=1, observations=rows)
        body = companies.encode(payload)
        _require(len(body) <= consultation.LIMIT)
        digest, reused = _retain(store, payload)
        _require(digest == companies.digest(body))
        result.update(count=len(rows), bytes=len(body), sha256=digest, reused=reused,
                      batches=sorted(counts.items()))
    return result
