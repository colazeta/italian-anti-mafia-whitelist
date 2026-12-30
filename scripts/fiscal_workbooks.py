"""Read exact selected workbooks in memory. No publication or database writes."""
from collections import defaultdict
from datetime import datetime

from depth_workbooks import PAIRS, pins, checked, require, CaptureCatalogue, load_catalogued_capture


FORMULA_HOLD = object()
CONFLICT_HOLD = object()


def terni(raw):
    import depth_terni as t
    return terni_groups(*t._grid(raw))


def terni_groups(rows, formulas, physical, *, members=None):
    import depth_terni as t
    expected = t._legacy(rows, physical)
    groups = defaultdict(list)
    for i, (name, seat, _, code, start, _, _) in rows.items():
        if not (t._clean(name) and t._clean(seat) and isinstance(start, datetime)
                and all(physical.get((i, j)) is not None for j in (1, 2))
                and t._FIRST.date() <= start.date() <= datetime(2026, 12, 21).date()):
            continue
        # Reproduce the frozen A/B/E group exactly. The seat and date are
        # grouping keys only, never fiscal evidence or exported attributes.
        if (i, 1) in formulas or (i, 4) in formulas:
            code = FORMULA_HOLD
        groups[t._clean(name), t._clean(seat), start.date()].append((name, code, i))
    require(set(groups) == expected)
    result = []
    for group in groups.values():
        values = {code for _, code, _ in group}
        if members is not None:
            members.append([i for _, _, i in group])
        if FORMULA_HOLD in values:
            result.append((None, FORMULA_HOLD))
        elif len(values) != 1:
            result.append((group[0][0], CONFLICT_HOLD))
        else:
            result.append(group[0][:2])
    return {"listed": result}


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
            if code is FORMULA_HOLD:
                require(area == "terni" and role == "listed" and name is None)
                result.append(dict(item, fiscal_hold="formula"))
                continue
            require(isinstance(name, str) and name.strip())
            if code is CONFLICT_HOLD:
                require(area == "terni" and role == "listed")
                result.append(dict(item, name=name, fiscal_hold="conflict"))
                continue
            require(code is None or type(code) in (str, int, float))
            # Only literal text can support an identifier. No padding or conversion.
            result.append(dict(item, name=name, identifier_field_raw=code if isinstance(code, str) else ""))
    return result


def terni_capture(manifest, receipt, pin):
    # Job 160649426035: identical workbook, later catalogue observation.
    require(manifest["captured_at"] == "2026-12-26T00:27:54.983917+00:00"
            and receipt["catalogue_record_sha256"] == "37f46052165911c171f330a6e0a8132921a870e812448c86c7be3f3ed1ceef2e"
            and manifest["sha256"] == pin["sha256"] == "968ea88fe9c5f0e0d011fdb14982d703be2f2075ce21bda1162b33b72f58f494"
            and pin["observed_on"] == "2026-12-21" and pin["count"] == 383 and pin["role"] == "listed")
    return dict(pin, day=pin["observed_on"], recaptured_at=manifest["captured_at"])


def replay(store, area, series, *, terni_input=None, vicenza_input=None):
    key = "vicenza-28" if area == "vicenza" else area
    docs, proofs = [], {}
    for (source, cid), pin in zip(PAIRS[key], pins(key), strict=True):
        manifest, receipt = load_catalogued_capture(CaptureCatalogue(store), source_key=source, capture_id=cid)
        require(manifest["resource_url"] == manifest["resolved_url"] == pin["url"]
                and manifest["sha256"] == pin["sha256"] and manifest["byte_size"] == pin["byte_size"])
        docs.append(checked(store.read_verified(manifest), pin))
        proof = (terni_capture(manifest, receipt, pin) if area == "terni"
                 else dict(pin, day=manifest["captured_at"][:10]))
        proofs["listed" if len(docs) == 1 else "applicant"] = proof
    if area == "mantova":
        proofs["applicant"] = proofs["listed"]
    if terni_input is not None:
        import depth_terni
        require(area == "terni" and not terni_input)
        raw, = docs
        grid = depth_terni._grid(raw)
        selected = project(area, series, terni_groups(*grid), proofs)
        terni_input.append((raw, grid))
        return selected
    selected = project(area, series, READERS[area](*docs), proofs)
    if vicenza_input is not None:
        require(area == "vicenza" and not vicenza_input and len(docs) == 2)
        vicenza_input.extend(docs)
    return selected


def national_literals(supplement):
    """Structure the exact Vicenza replay for measure() only. Keep the raw audit inputs intact."""
    from white_list_archive.publishing import companies, documentary_depth

    rows = [r for r in supplement if r["authority_key"] == "vicenza"]
    if not rows:
        return supplement
    sources = {s["population_scope"]: s for s in documentary_depth.groups("vicenza")}
    if {s["source_key"] for s in sources.values()} != {
            "vicenza-listed-observed-20261228", "vicenza-observed-20261228"}:
        return supplement
    seen = set()
    for row in rows:
        role = row["population_scope"]
        source = sources[role]
        require(source.items() <= row.items()
                and row.keys() == source.keys() | {"name", "identifier_field_raw"})
        value = row["identifier_field_raw"]
        if role == "applicant":
            require(value == "")
            continue
        require(role == "listed" and companies.valid_number(value) and value not in seen)
        seen.add(value)
    require(len(seen) == 265 and len(rows) == 360)
    # No normalisation or scheme inference. Other reviews replay the raw
    # supplement, including the fixed national preimage for access checks.
    return [dict(row, identifiers=[row["identifier_field_raw"]])
            if row["authority_key"] == "vicenza" and row["population_scope"] == "listed"
            else row for row in supplement]
