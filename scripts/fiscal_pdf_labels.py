"""Rebind complete wrapped PDF labels to archived date and literal receipts."""
from collections import Counter, defaultdict

from fiscal_paired_requests import bound, companies, consultation, dossier, fiscal, residue, _require, _retain

AREAS = {"verbano-cusio-ossola": 73, "trieste": 39, "isernia": 42}
BASE = "8befa3ac6e900c24fff39a5e4af00774c006b8f90cb9dcbbd39b878c0c8d8192"
SIZE, COUNT = 77112, 333


class _Dated(dossier._Review):
    def __init__(self, targets, reviews, stamps):
        super().__init__(targets, reviews)
        self.stamps = stamps

    def reason(self, code, dates):
        return super().reason(code, self.stamps)


def _reflow(targets, groups, dates):
    comparison = groups.copy()
    stamps = defaultdict(list)
    for key, source in targets.items():
        scope = fiscal.key(source)
        rows = comparison[scope] = []
        for record in groups[scope]:
            raw = record["name"]
            cell = record["identifier_field_raw"]
            name = dossier._display(raw)
            stamps[key, name, cell].extend(dates[key, raw, cell])
            rows.append(dict(record, name=name))
    return comparison, stamps


def retain(store, path, current, supplement):
    index = dossier._products(path, current)
    sources, groups, _ = dossier._selection(path, current, supplement)
    dates = dossier._dates(store, sources, groups)
    targets = {k: v for k, v in sources.items() if v["authority_key"] in AREAS}
    _require(len(targets) == 3 and {v["authority_key"]: v["presences"] for v in targets.values()} == AREAS)
    comparison, stamps = _reflow(targets, groups, dates)
    reviews = []
    residue._classify(targets, comparison, reviews=reviews)
    _require(all(q == "dossier_review" for *_, q in reviews))
    view = _Dated(targets, reviews, stamps)
    view.compare(comparison, index)
    plan = dossier._plan(sources)
    dossier._physical(store, {k: plan[k] for k in targets}, view)
    # Both original rectangles must independently give the same entire
    # display string, including punctuation. Never infer a missing space.
    links = []
    for code, (key, name, _) in view.pairs.items():
        fields = view.fields[code]
        if len(fields) != 1:
            continue
        field, = fields
        loc, cols = field.location
        if (view.layout.get(loc) == name and field.name and dossier._display(field.name) == name
                and stamps[key, name, code] == [field.day] and field.day and field.semantic):
            fields[0] = field._replace(name=name, corroborated=True)
            if code not in view.veto and view.places[code] == {loc}:
                links.append((key, loc, cols))
        else:
            view.veto.add(code)
    payload = bound._extend(store, current, view, {}, BASE, SIZE, COUNT)
    result = dict(status="held", publications=0)
    if len(links) >= 10:
        digest, reused = _retain(store, dict(schema_version=1, method="pdf_full_labels_v1",
                                            selection=dossier.national.SELECTION, positions=sorted(links),
                                            publication_approved=False))
        result.update(status="private", membership=digest, membership_reused=reused)
    n = len(payload["observations"])
    if n > COUNT:
        body = companies.encode(payload)
        _require(COUNT+10 <= n <= COUNT+len(links) and len(body) <= consultation.LIMIT)
        snapshot, reused = _retain(store, payload)
        _require(snapshot == companies.digest(body))
        origins = {companies.encode(bound.proof._origin(s)): k for k, s in targets.items()}
        batches = Counter()
        for row in payload["observations"]:
            origin = companies.encode({k: v for k, v in row.items() if k != "name"})
            if origin in origins:
                batches[origins[origin]] += 1
        _require(sum(batches.values()) == n-COUNT and all(v >= 10 for v in batches.values()))
        result.update(batches=dict(batches), count=n, sha256=snapshot, bytes=len(body), reused=reused)
    return result
