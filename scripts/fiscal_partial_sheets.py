"""Private source coordinates for disjoint cohorts. No personal data in reports."""
from collections import Counter, defaultdict
import json

import fiscal_access_dossier as dossier
import fiscal_access_eligibility as proof
import fiscal_activity_groups as activity
from fiscal_activity_groups import prior, _require
from fiscal_sequence_sheets import BASE
from recover_five_cells import _read, _retain

companies = prior.companies


def _links(targets, rest, singles, batches, records, veto, fields):
    """Keep the original group boundaries, including every hold and its reason."""
    links, seen = [], set()

    def add(positions, kind, outcome):
        (scope, digest), = {(scope, digest) for scope, digest, _ in positions}
        source = scope[2]
        _require(scope == prior.key(targets[source]) and targets[source]["sha256"] == digest
                 and not seen.intersection(positions) and len(positions) == len(set(positions)))
        seen.update(positions)
        links.append(dict(source_key=source, sha256=digest, kind=kind, outcome=outcome,
                          locations=sorted(p[2] for p in positions)))

    for row, in singles:
        pos = prior._position(row)
        add([pos], "isolated", fields[pos][0])
    sizes = defaultdict(list)
    for batch in batches:
        outcome = activity._classify(batch, records, veto)
        sizes[outcome].append(len(batch))
        add(batch, "activity", outcome)
    _require(len(singles) == 112 and len(seen) == 595 and activity.complete(activity._summary(sizes)))
    _require(len(rest) == 1597 and seen <= rest)
    # The complement is an ungrouped queue. A physical locator alone
    # supplies neither a fiscal binding nor a publication decision.
    for position in rest-seen:
        add([position], "unresolved", "held")
    _require(seen == rest)
    return sorted(links, key=companies.encode)


def _eligible(row, evidence, stems, view, prior_stems):
    name, code = prior._pair(row)
    heading, _, dates = evidence
    stem = dossier._stem(name)
    return (heading in prior.SINGLE[:2] and dates and all(dates)
            and stems[stem] == 1 and stem not in prior_stems and code not in view.veto
            and not dossier.residue._literal_screen(name, code)
            and dossier._privacy(name) and not proof._RESTRICTION.search(companies._fold(name))
            and dossier.receipts.six.spezia_reason(name, dossier.source_positions.literal(name, companies))
            == "candidate")


def _sheets(store, index, targets, groups, singles, fields):
    previous = _read(store, BASE)
    rows = json.loads(previous)["observations"]
    _require(len(previous) == 66670 and len(rows) == 294)
    old = {dossier._stem(r["name"]) for r in rows}
    pairs = [(r["source_key"], *prior._pair(r), "source_review") for r, in singles]
    view = dossier._Review(targets, pairs)
    _require(len(view.pairs) == len(pairs) == 112)
    view.compare(groups, index)
    stems = Counter(dossier._stem(r.get("name")) for series in groups.values() for r in series)
    additions = defaultdict(list)
    for row, in singles:
        if _eligible(row, fields[prior._position(row)], stems, view, old):
            source = row["source_key"]
            item = targets[source]
            _require(item["date_basis"] == "source_reference"
                     and item["source_url"].startswith("https://prefettura.interno.gov.it/"))
            additions[source].append(dict(authority=item["authority_name"], role=item["population_scope"],
                                          reference_date=item["reference_date"], source_url=item["source_url"],
                                          name=row["name"]))
    # The reference date is NOT an observation date. Keep a separate schema
    # until the mixed partition and wording are reviewed for publication.
    selected = []
    for key, batch in additions.items():
        residual = targets[key]["presences"] - prior.mixed.CARDS[key]
        if 10 <= len(batch) <= residual and dossier.national._safe(len(batch), residual):
            selected.extend(batch)
    if not selected or not dossier.national._safe(len(selected), 112):
        return None
    _require(len({dossier._stem(r["name"]) for r in selected}) == len(selected))
    return dict(schema_version=1, method="isolated_reference_date_v1", national=dossier.national.SELECTION,
                previous=BASE, observations=sorted(selected, key=companies.encode), publication_approved=False)


def retain(store, path, current, supplement):
    index = dossier._products(path, current)
    targets, cards = prior._products(path, current)
    _require(activity._digest(targets) == activity.TARGETS)
    groups = dossier.national._groups(path, current, supplement)
    _require(len(groups) == 188 and sum(map(len, groups.values())) == 85088)
    copies = prior._Copies(store)
    observations = prior.mixed._physical(copies, targets, groups)
    rest, candidates = prior._residual(observations, cards, groups)
    singles, repeated, reasons = prior._cohorts(groups, observations, rest, candidates)
    fields = prior._fields(copies, targets, singles+repeated)
    headings = Counter(fields[prior._position(row)][0] for row, in singles)
    for group in repeated:
        reasons[prior._split([fields[prior._position(r)] for r in group])] += len(group)
    baseline = dict(status="compared", series=6, selected=2518, cards=921,
                    one_to_one=509, equal_multiplicity=412, minimal=1597, detailed=85088,
                    publication_approved=False, recoverable_cards=None, decision_only_cards=None,
                    writes=0, approvals=0, publications=0, single_pair=112, repeated=521,
                    headings=prior._summary(headings, prior.SINGLE, 112),
                    reasons=prior._summary(reasons, prior.REPEATED, 521))
    _require(activity._digest(baseline) == activity.PROFILE)
    batches, needed = activity._select(targets, repeated, fields)
    records, veto = activity._read(copies.cache, targets, needed, fields)
    links = _links(targets, rest, singles, batches, records, veto, fields)
    payload = dict(schema_version=1, method="partial_activity_membership_v1",
                   national=dossier.national.SELECTION, targets=activity.TARGETS, links=links,
                   binding_approved=False, publication_approved=False)
    sheets = _sheets(store, index, targets, groups, singles, fields)
    digest, reused = _retain(store, payload)
    result = dict(status="private", positions=1597, membership=digest, reused=reused, publications=0)
    if sheets:
        snapshot, _ = _retain(store, sheets)
        n = len(sheets["observations"])
        safe = all(not 0 < abs(n-a) < 10 for a in (*prior.ANCHORS["single_heading"], 57, 55))
        result.update(snapshot=snapshot, count=n if safe else None)
    return result
