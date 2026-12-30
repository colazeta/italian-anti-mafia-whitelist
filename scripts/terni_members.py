"""Private Terni source membership. No administrative or publication decision."""
from collections import Counter

import depth_terni as reader
import fiscal_workbooks as workbooks
from fiscal_access_dossier import _require, companies, fiscal, national
from recover_five_cells import _retain

SOURCE = "terni-observed-20261221"


def _evidence(review, record, positions, rows, excluded):
    # Do not let an omitted formula, a hidden row or a second spelling
    # turn an ambiguous group into a unique match.
    if "fiscal_hold" in record:
        return record["fiscal_hold"]
    number = record["identifier_field_raw"]
    if review.pairs.get(number) != (SOURCE, record["name"], "source_review"):
        return "outside_queue"
    if number in review.veto or any(i in excluded for i in positions):
        return "held"
    origins = {(reader.DIGEST, 1, i) for i in positions}
    hits = review.fields[number]
    if (review.places[number] != origins or len(hits) != len(origins)
            or {h.location[0] for h in hits} != origins
            or any(rows[i] != rows[positions[0]] for i in positions)
            or any(h.location[1] != (0, 3, 4) or h.name != record["name"] or h.number != number
                   or not h.corroborated or not h.semantic or not h.day
                   or h.day != rows[positions[0]][4].date().isoformat() for h in hits)):
        return "held"
    if len(positions) > 1:
        # A match of repeated physical rows never overrides the dossier's veto.
        return "same_rows_held"
    return review.reason(number, {})


def recover(grid, review, groups, current):
    item = review.targets[SOURCE]
    pin, = workbooks.pins("terni")
    rows, formulas, physical, excluded = grid
    _require(item in current and item["authority_key"] == "terni"
             and item["sha256"] == reader.DIGEST == pin["sha256"]
             and item["source_key"] == SOURCE and item["population_scope"] == "listed"
             and item["reference_date"] == "2026-12-21" and item["date_basis"] == "observation"
             and item["source_url"] == pin["url"] and item["presences"] == 383)
    members = []
    cohorts = workbooks.terni_groups(rows, formulas, physical, members=members)
    expected = workbooks.project("terni", current, cohorts, {"listed": dict(pin, day=pin["observed_on"])})
    _require(expected == groups[fiscal.key(item)] and len(expected) == len(members) == 383)
    prior = reader._legacy(rows, physical)
    excluded = excluded | {i for i, _ in formulas}
    seen, keys, links = set(), set(), []
    for ordinal, (record, positions) in enumerate(zip(expected, members, strict=True), 1):
        _require(positions and positions == sorted(set(positions)) and not seen.intersection(positions))
        seen.update(positions)
        key, = {(reader._clean(rows[i][0]), reader._clean(rows[i][1]), rows[i][4].date()) for i in positions}
        _require(key in prior and key not in keys)
        keys.add(key)
        reason = _evidence(review, record, positions, rows, excluded)
        links.append(dict(ordinal=ordinal, workbook_rows=positions, review=reason))
    _require(keys == prior and Counter(r.get("fiscal_hold") for r in expected) ==
             {None: 367, "conflict": 12, "formula": 4})
    # Preserve private evidence even for groups below the display threshold.
    n = sum(r["review"] == "privacy_review" for r in links)
    if not national._safe(n, len(links)):
        for row in links:
            if row["review"] == "privacy_review":
                row["review"] = "small_group_review"
    from white_list_archive.publishing.consultation import _origin
    origin = _origin(item)
    _require(sum(_origin(s) == origin for s in current) == 1)
    # Private review only. Never copy a code, seat, note or individual date.
    proposal = [dict(origin, name=r["name"]) for r, link in zip(expected, links, strict=True)
                if link["review"] == "privacy_review"]
    return dict(schema_version=1, source=SOURCE, original=reader.DIGEST, worksheet=1,
                private_review=sorted(proposal, key=companies.encode),
                selection=national.SELECTION, links=links, publication_approved=False)


def retain(store, payload):
    links = payload["links"]
    _require(payload["publication_approved"] is False and payload["source"] == SOURCE
             and payload["original"] == reader.DIGEST and payload["selection"] == national.SELECTION
             and len(links) == 383 and [x["ordinal"] for x in links] == list(range(1, 384)))
    digest, reused = _retain(store, payload)
    _require(digest == companies.digest(companies.encode(payload)) and type(reused) is bool)
    # No breakdown of the suppressed dossier cells, even by subtraction.
    return dict(status="retained_private", observations=len(links), occurrences=sum(
        len(x["workbook_rows"]) for x in links), sha256=digest, reused=reused, publications=0)
