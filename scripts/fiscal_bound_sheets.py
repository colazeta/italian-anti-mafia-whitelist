"""Private replay of fully bound Word, worksheet and prefixed PDF cells."""
from collections import Counter, defaultdict
import json

import fiscal_access_dossier as dossier
import fiscal_access_eligibility as proof
import fiscal_terni_literals as terni
from fiscal_access_dossier import companies, fiscal, national, residue, _require
from recover_five_cells import _read, _retain
from white_list_archive.publishing import consultation

BASE = "75685aa798c54ee1b189c3b7ac10eecc4d05bf1086c88026f879eca24458db87"
SIZES = {"rovigo": 327, "terni": 383, "verona": 214, "novara": 254}
EDGE = " \t\r\n\x0b\xa0"


def _display(value):
    return dossier._display(value.strip(EDGE)) if isinstance(value, str) else value


def _comparison(targets, groups):
    # Keep the original label and cell for the mandatory physical comparison.
    # No normalised number from any other series can enter the Verona branch.
    comparison = groups.copy()
    originals = {}
    for key, source in targets.items():
        scope = fiscal.key(source)
        rows = []
        for record in groups[scope]:
            row = record
            if "fiscal_hold" not in row:
                name, value = record["name"], record["identifier_field_raw"]
                code = value
                if source["authority_key"] in ("terni", "novara"):
                    plain = value.strip(" \t\r\n\xa0")
                    if companies.valid_number(plain):
                        code = plain
                if source["authority_key"] == "verona" and value.startswith("IT"):
                    if not (companies.valid_number(value[2:]) and record.get("identifiers") == [value[2:]]):
                        rows.append(record)
                        continue
                    code = value[2:]
                row = dict(record, name=_display(name), identifier_field_raw=code)
                if companies.valid_number(code):
                    originals.setdefault((key, code), []).append((name, value))
            rows.append(row)
        comparison[scope] = rows
    return comparison, originals


class _Bound(dossier._Review):
    def __init__(self, targets, reviews, originals):
        super().__init__(targets, reviews)
        self.originals = {}
        for key, _, code, queue in reviews:
            (pair,) = originals[key, code]
            _require(queue == "source_review" and _display(pair[0]) == self.pairs[code][1])
            self.originals[key, pair[1]] = (pair[0], code)
        _require(len(self.originals) == len(reviews) == len(self.pairs))

    def wanted(self, source, value):
        return isinstance(value, str) and (source, value) in self.originals

    def add(self, source, location, row, columns, agreed, semantic):
        label, number, stamp = columns
        raw = row[number]
        if not self.wanted(source, raw):
            return
        stored, code = self.originals[source, raw]
        name = _display(row[label])
        # Permit layout padding only when both the retained name and the
        # physical cell give precisely the same words, case and punctuation.
        same = name == _display(stored)
        self.fields[code].append(dossier._Field((location, columns), name, code, dossier._stamp(row[stamp]),
                                                agreed and same, semantic and same))

    def padding(self, source, loc, left, right, row, cols):
        name, code, date = cols
        if (self.wanted(source, row[code]) and _display(left[name]) == _display(right[name]) == row[name]
                and all(left[k].strip(EDGE) == right[k].strip(EDGE) == row[k] for k in (code, date))):
            self.layout[loc] = row[name]

    @staticmethod
    def parallel_row(row, other):
        # The frozen Verona replay binds each table and row by geometry,
        # sequence and ink, including the first-page numbering column.
        import check_verona_observation as verona

        cells = row[-5:]
        return (len(other) == 6 and all(c is not None for c in (*cells, *other))
                and verona._candidate(cells) and cells[2] == other[3] and cells[4] == other[5]
                and all(_display(a) == _display(b) for a, b in zip(cells, other[1:], strict=True)))

    @staticmethod
    def terni_header(first):
        labels = [companies._fold(str(c or "")).replace(" ", "") for c in first[10]]
        accepted = ({"DENOMINAZIONE", "RAGIONESOCIALE", "DENOMINAZIONEIMPRESA", "IMPRESA",
                     "DENOMINAZIONERAGIONESOCIALE", "DENOMINAZIONEDITTA"},
                    {"CFPIVA", "PIVACF", "CODICEFISCALEPARTITAIVA", "PARTITAIVACODICEFISCALE",
                     "CODICEFISCALE", "PARTITAIVA", "PIVA", "CF", "CODICEFISCALEEPARTITAIVA"},
                    {"DATAISCRIZIONE", "DATADIISCRIZIONE", "DATAPRIMAISCRIZIONE"},
                    {"DATASCADENZA", "DATADISCADENZA", "SCADENZA", "DATASCADENZAISCRIZIONE"})
        return (all([i for i, text in enumerate(labels) if text in choices] == [column]
                    for column, choices in zip((0, 3, 4, 5), accepted, strict=True))
                and not any("DOMANDA" in text or "ISTANZA" in text or "RICHIESTA" in text for text in labels))


def _singletons(store, groups, item, grid):
    rows, formulas, physical, hidden = grid
    payload = json.loads(_read(store, terni.MEMBERSHIP))
    records = groups[fiscal.key(item)]
    fields = terni._project(item, records, payload["links"], (rows, formulas, physical), hidden)
    return {records[f["ordinal"]-1]["identifier_field_raw"]: (item["sha256"], 1, f["rows"][0])
            for f in fields if len(f["rows"]) == 1 and len(f["literals"]) == 1}


def _projection(store, path, current, supplement):
    index = dossier._products(path, current)
    sources, groups, _ = dossier._selection(path, current, supplement)
    targets = {k: s for k, s in sources.items() if s["authority_key"] in SIZES}
    _require(len(targets) == 6 and all(sum(s["presences"] for s in targets.values()
                                         if s["authority_key"] == area) == n for area, n in SIZES.items()))
    comparison, originals = _comparison(targets, groups)
    reviews = []
    residue._classify(targets, comparison, reviews=reviews)
    view = _Bound(targets, reviews, originals)
    view.compare(comparison, index)
    grids = []
    plan = dossier._plan(sources)
    dossier._physical(store, {k: plan[k] for k in targets}, view, terni=grids)
    grid, = grids
    singletons = _singletons(store, groups, targets[terni.members.SOURCE], grid)
    return _extend(store, current, view, singletons, BASE, 47296, 210)


def _extend(store, current, view, singletons, base, size, count):
    targets = view.targets
    raw = _read(store, base)
    rows = json.loads(raw)["observations"]
    _require(consultation.authorised() and len(raw) == size and len(rows) == count)
    prior = {dossier._stem(r["name"]) for r in rows}
    previous = {companies.encode({k: v for k, v in r.items() if k != "name"}) for r in rows}
    origins = Counter(companies.encode(proof._origin(s)) for s in current)
    batches = defaultdict(list)
    for code, (key, name, _) in view.pairs.items():
        hits = view.fields[code]
        if len(hits) != 1:
            continue
        field, = hits
        loc = field.location[0]
        if key == terni.members.SOURCE and singletons.get(code) != loc:
            continue
        if view.layout.get(loc) == field.name == name:
            hits[0] = field._replace(corroborated=True)
        if (view.reason(code, {}) != "privacy_review" or dossier._stem(name) in prior
                or proof._RESTRICTION.search(companies._fold(name))):
            continue
        origin = proof._origin(targets[key])
        encoded = companies.encode(origin)
        _require(origins[encoded] == 1 and encoded not in previous
                 and origin["source_url"].startswith("https://prefettura.interno.gov.it/"))
        batches[key].append(dict(origin, name=name))
    for key, batch in batches.items():
        size = targets[key]["presences"]
        if len(batch) <= size and national._safe(len(batch), size):
            rows.extend(batch)
    _require(len({dossier._stem(r["name"]) for r in rows}) == len(rows))
    return dict(schema_version=1, observations=sorted(rows, key=companies.encode))


def retain(store, path, current, supplement):
    payload = _projection(store, path, current, supplement)
    count = len(payload["observations"])
    if count == 210:
        return dict(status="held", publications=0)
    body = companies.encode(payload)
    _require(220 <= count <= 210+sum(SIZES.values()) and len(body) <= consultation.LIMIT)
    digest, reused = _retain(store, payload)
    _require(companies.digest(body) == digest and type(reused) is bool)
    return dict(status="private", count=count, bytes=len(body), sha256=digest, reused=reused, publications=0)
