"""Read exact selected workbooks in memory. No publication or database writes."""
from collections import defaultdict
from datetime import datetime

from depth_workbooks import PAIRS, pins, checked, require, CaptureCatalogue, load_catalogued_capture


def terni(raw):
    import depth_terni as t
    rows, formulas, physical = t._grid(raw)
    expected = t._legacy(rows, physical)
    groups = defaultdict(list)
    for i, (name, seat, _, code, start, _, _) in rows.items():
        if not (t._clean(name) and t._clean(seat) and isinstance(start, datetime)
                and all(physical.get((i, j)) is not None for j in (1, 2))
                and t._FIRST.date() <= start.date() <= datetime(2026, 12, 21).date()):
            continue
        # The exact legacy group already uses the cached date. It defines
        # membership only. Never read a computed name, seat or identifier.
        require((i, 1) not in formulas)
        require((i, 2) not in formulas)
        require((i, 4) not in formulas)
        groups[t._clean(name), t._clean(seat), start.date()].append((name, code))
    require(set(groups) == expected)
    require(all(len({code for _, code in group}) == 1 for group in groups.values()))
    return {"listed": [group[0] for group in groups.values()]}


def mantova(raw):
    import depth_mantova as m
    m.review(raw)
    rows = m.base._xml_rows(raw)
    _, formulas = m._layout(raw)
    _, listed, applicants = m._select(rows, formulas)
    return {role: [(rows[i][0], rows[i][3]) for i in sorted(indices)]
            for role, indices in (("listed", listed), ("applicant", applicants))}


def vicenza(listed, applicants):
    import depth_vicenza as v
    profile = v.profile_28(listed, applicants)
    def table(raw, role):
        return v._table(raw, role, [0], partitions=v._PARTITIONS_28, current=True)
    applications = table(applicants, "applicant")
    veto = {v._name(row["name"]) for _, _, row in applications}
    accepted = []
    v._analyse(table(listed, "listed"), "listed", veto, cutoff=v._CAPTURE_28, accepted=accepted)
    require(len(accepted) == profile["listed"] and len(applications) == profile["applicant"])
    # The applicant workbook has no fiscal column. Never borrow a listing code.
    return {"listed": [(r["name"], r["identifier"]) for r in accepted],
            "applicant": [(r["name"], None) for _, _, r in applications]}


READERS = {"terni": terni, "mantova": mantova, "vicenza": vicenza}


def project(area, series, cohorts, proofs):
    selected = [s for s in series if s["authority_key"] == area]
    require(len(selected) == len(cohorts) and {s["population_scope"] for s in selected} == set(cohorts))
    result = []
    for item in selected:
        role = item["population_scope"]
        pin = proofs[role]
        require(item["coverage"] == "documentary_only" and item["digest_basis"] == "raw"
                and item["sha256"] == pin["sha256"] and item["source_url"] == pin["url"]
                and item["reference_date"] == pin["day"] and item["presences"] == len(cohorts[role]))
        for name, code in cohorts[role]:
            require(isinstance(name, str) and name.strip() and (code is None or type(code) in (str, int, float)))
            # Only literal text can support an identifier. No padding or conversion.
            result.append(dict(item, name=name, identifier_field_raw=code if isinstance(code, str) else ""))
    return result


def replay(store, area, series):
    key = "vicenza-28" if area == "vicenza" else area
    docs, proofs = [], {}
    for (source, cid), pin in zip(PAIRS[key], pins(key), strict=True):
        manifest, _ = load_catalogued_capture(CaptureCatalogue(store), source_key=source, capture_id=cid)
        require(manifest["resource_url"] == manifest["resolved_url"] == pin["url"]
                and manifest["sha256"] == pin["sha256"] and manifest["byte_size"] == pin["byte_size"])
        docs.append(checked(store.read_verified(manifest), pin))
        proof = dict(pin, day=manifest["captured_at"][:10])
        proofs["listed" if len(docs) == 1 else "applicant"] = proof
    if area == "mantova":
        proofs["applicant"] = proofs["listed"]
    return project(area, series, READERS[area](*docs), proofs)
