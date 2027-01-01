"""Private check of the verified Brescia successor. Return only protected counts."""
from collections import Counter, defaultdict

from white_list_archive.publishing import companies, source_positions
from company_index import reason
from residual_review import detail


def require(condition):
    if not condition:
        raise ValueError("Unreconciled Brescia occurrence")


def summary(counts, expected):
    """Suppress small cells and their complement, including the final subtotal."""
    require(sum(counts.values()) == expected and all(type(n) is int and n >= 0 for n in counts.values()))
    visible = {k: n for k, n in counts.items() if n >= 10}
    rest = expected - sum(visible.values())
    if 0 < rest < 10 and visible:
        rest += visible.pop(min(visible, key=visible.get))
    if rest:
        visible["withheld"] = rest
    return dict(checked=expected, groups=visible if expected >= 10 else {})


def signature(item):
    return (item["identifier"], item["form"], item["status"], item["listed"],
            item["expiry"], item["application"], tuple(item["sections"]))


def split(records, projection, *, candidates=None, exclusions=None):
    """Reconstruct corporate membership from source flags, before any name repair."""
    variants = defaultdict(set)
    sources = defaultdict(list)
    for row in records:
        number = companies._identifier(row)
        form = companies.corporate_name(row["name"]) if number else None
        if number:
            variants[number].add(form[2] if form else None)
        sources[row["source_key"]].append((row, number, form))

    additional = {}
    represented = Counter()
    for group in projection["series"]:
        key, day = group["key"], group["date"]
        members = sources.pop(key)
        require(len(members) == group["total"])
        expected = Counter()
        for ordinal, (row, number, form) in enumerate(members, 1):
            require(row["reference_date"] == day)
            decision = reason(row, number, form, variants[number])
            if decision == "admitted":
                identity = (number, form[0], *detail(row))
                expected[(identity, form[1])] += 1
                if candidates is not None and not form[1]:
                    candidates[(key, day, identity)].append(row)
                represented[(key, row["source_status"])] += 1
            else:
                locator = key, day, ordinal
                additional[locator] = row
                if exclusions is not None:
                    exclusions[locator] = decision
        require(expected == Counter((signature(item), item["name"]) for item in group["rows"]))
    require(not sources)
    return represented, additional


DESIGNATION_HOLDS = {"unrecognised_suffix", "name_or_form_conflict"}


def designation_review(additional, exclusions, expected):
    """Classify literal evidence only. Never repair a row or infer eligibility."""
    from white_list_archive.publishing.official_names import MIXED, PARTNERS, parse

    require(additional.keys() == exclusions.keys())
    counts = Counter()
    for locator, cause in exclusions.items():
        if cause not in DESIGNATION_HOLDS:
            continue
        name = additional[locator]["name"]
        if MIXED.search(companies._fold(name)):
            counts["mixed_marker"] += 1
            continue
        fields = parse(name, companies.FORMS)
        if not fields:
            counts["unresolved_text"] += 1
        elif fields["form"] in PARTNERS:
            counts["partnership_review"] += 1
        else:
            require(fields["form"] in companies.FORMS)
            counts["corporate_form_review"] += 1
    return summary(counts, expected)


def designation_constraints(records, additional, exclusions, expected, *, partners=None):
    """Check recognized holds against every variant in both source populations."""
    from white_list_archive.publishing.official_names import PARTNERS, parse

    variants = defaultdict(set)
    ordinals = Counter()
    recognized = []
    require(additional.keys() == exclusions.keys())
    for row in records:
        key = row["source_key"]
        ordinals[key] += 1
        locator = key, row["reference_date"], ordinals[key]
        number = companies._identifier(row)
        fields = parse(row["name"], companies.FORMS) if number else None
        if number:
            variants[number].add((fields["form"], companies._fold(fields["name"])) if fields else None)
        if exclusions.get(locator) in DESIGNATION_HOLDS:
            require(row == additional[locator] and number)
            if fields:
                recognized.append((locator, row, number, fields))

    counts = {group: Counter() for group in expected}
    for locator, row, number, fields in recognized:
        group = "partnership" if fields["form"] in PARTNERS else "corporate"
        if len(variants[number]) != 1:
            cause = "variant_hold"
        elif reason(row, number, fields, variants[number]) != "admitted":
            cause = "field_hold"
        else:
            cause = "technical_match_only"
            if partners is not None and group == "partnership":
                partners[locator] = (row, number, fields)
        counts[group][cause] += 1
    return {group: summary(counts[group], total) for group, total in expected.items()}


def national_forms(series, partners, *, held=None):
    """Check the production form veto outside the two replaced series."""
    prior = {"brescia-listed": 2191, "brescia-applicants": 996}
    seen = set()
    forms = defaultdict(set)
    names = defaultdict(set)
    for group in series:
        key = group["key"]
        require(key not in seen)
        seen.add(key)
        if key in prior:
            require(group["authority"] == "brescia" and group["date"] == "2026-12-15"
                    and group["total"] == prior[key])
            continue
        for item in group["rows"]:
            forms[item["identifier"]].add(item["form"])
            if held is not None:
                names[item["identifier"]].add(companies._fold(item["name"]))
    require(set(prior) <= seen)
    counts = Counter()
    for (key, day, _), (_, number, fields) in partners.items():
        require(key in prior and day == "2026-12-22" and number and fields["form"])
        other = forms.get(number, set())
        if held is not None:
            literal = companies._fold(fields["name"])
            # An empty external name is a suppression, never a match.
            if not literal or other - {fields["form"]} or names.get(number, set()) - {literal}:
                held.add(number)
        counts["form_hold" if other - {fields["form"]} else "no_form_veto"] += 1
    return dict(other_series=len(seen) - 2, occurrences=summary(counts, len(partners)),
                publication_approved=False)


def pinned_form_review(partners, *, held=None):
    """Use the exact index verified by deployment 53078593409, in memory only."""
    import json
    from white_list_archive.publishing import public_snapshot, public_artifact

    size = 22238078
    pin = "9979542168bc86255434b5813adc9afc1db81d6de8840666e505d1a68847f8fc"
    raw = public_snapshot.download(public_snapshot.PAGES_URL + "data/companies.json", size)
    require(len(raw) == size and companies.digest(raw) == pin)
    index = json.loads(raw)
    public_artifact.validate_index(index)
    require(len(index["series"]) == 159)
    return national_forms(index["series"], partners, held=held)


def verify_occurrences(records, remaining, projection, locations):
    """Compare indexed observations with source occurrences outside the residual set."""
    groups = {group["key"]: group for group in projection["series"]}
    require(len(groups) == len(projection["series"]))
    expected = Counter()
    ordinals = Counter()
    residual = remaining.copy()
    for row in records:
        key, day = row["source_key"], row["reference_date"]
        require(key in groups and groups[key]["date"] == day)
        ordinals[key] += 1
        position = key, day, ordinals[key]
        if position in residual:
            require(residual.pop(position) == row)
            continue
        number = companies._identifier(row)
        require(number)
        expected[(key, day, number, *detail(row))] += 1
    require(not residual)

    observed = Counter()
    seen = set()
    for number, references in locations.items():
        require(number and references)
        for key, offset in references:
            require(key in groups and (key, offset) not in seen)
            group = groups[key]
            require(type(offset) is int and 0 <= offset < len(group["rows"]))
            seen.add((key, offset))
            item = group["rows"][offset]
            require(item["identifier"] == number)
            observed[(key, group["date"], number, *signature(item)[2:])] += 1
    require(len(seen) == sum(len(group["rows"]) for group in groups.values()))
    require(observed == expected)


def verify_supplement(build, records, projection, outside):
    """Reconcile the filtered copy against the already verified source build."""
    import json
    from white_list_archive.publishing import edition_projections, minimal_positions

    national = edition_projections.read_exports(build.exports)
    require(national == build.national and national["total"] == len(records))
    keys = {row["source_key"] for row in national["series"]}
    require(keys == {group["key"] for group in projection["series"]})
    statuses = defaultdict(Counter)
    for row in records:
        statuses[row["source_key"]][row["source_status"]] += 1
    require(set(statuses) == keys)
    locations = edition_projections.identifier_index(projection)
    residual = json.loads(minimal_positions.partition(national, projection, statuses))
    require(residual["minimal"] == outside)
    require(sum(map(len, locations.values())) == residual["corporate"])
    require(residual["corporate"] + outside == len(records))
    return locations


def verify_residual_channel(records, trial, remaining, retained):
    """Rebuild the residual channel from the filtered index, without a skip list."""
    from residual_review import batch

    keys = {group["key"] for group in trial["series"]}
    rebuilt, counts = batch(records, trial["series"], keys)
    require(len(rebuilt) == counts["visible"])
    require(Counter(map(companies.encode, rebuilt)) == Counter(map(companies.encode, retained)))
    causes = check_entries(remaining, rebuilt)
    require(set(causes) <= {"literal_review"})
    require(causes["literal_review"] == counts["mixed_or_ambiguous"])


def verify_channel_names(before, after, entries, retained, partners):
    """Conserve named observations across channels, including repeated numbers."""
    def observations(index, residual):
        counts = Counter()
        for group in index["series"]:
            for item in group["rows"]:
                name = item["name"]
                require(isinstance(name, str))
                literal = (item.get("source_name") or name) if name else ""
                counts[(group["key"], group["date"], item["status"],
                        item["identifier"], literal)] += 1
        for key, day, item in residual:
            require(item["name"])
            counts[(key, day, item["status"], item["identifier"], item["name"])] += 1
        return counts

    expected = observations(before, entries)
    visible = {item["position"] for _, _, item in entries}
    for (key, day, ordinal), (row, number, fields) in partners.items():
        require(fields["name"] and fields["source_name"] == row["name"])
        position = f"{key}/{day}/{ordinal}"
        if position not in visible:
            # A held literal may be parseable by the separate corporate reader.
            # Account for it privately without disclosing a complementary cell.
            require(source_positions.literal(row["name"], companies) is None)
            expected[(key, day, row["source_status"], number, row["name"])] += 1
    require(observations(after, retained) == expected)


def partner_trial(records, reviewed, partners, additional, entries, *, held=None, build=None):
    """Simulate the local supplement on a copy. Keep all source occurrences."""
    from contextlib import redirect_stdout
    from copy import deepcopy
    from io import StringIO

    from company_index import apply_official
    from white_list_archive.publishing.official_names import PARTNERS, candidates

    initial = len(partners)
    if held is not None:
        require(held <= {number for _, number, _ in partners.values()})
        partners = {pos: value for pos, value in partners.items() if value[1] not in held}
    active = {group["key"]: group["date"] for group in reviewed["series"]}
    expected = Counter()
    remaining = additional.copy()
    for locator, (row, number, fields) in partners.items():
        key, day, _ = locator
        require(active.get(key) == day and remaining.pop(locator, None) == row)
        status, listed, expiry, application, sections = detail(row)
        item = dict(fields, identifier=number, status=status, listed=listed, expiry=expiry,
                    application=application, sections=list(sections))
        expected[companies.encode([key, day, item])] += 1
    proposed, _ = candidates(records, set(active), companies, reason)
    selected = [entry for entry in proposed if entry[2]["form"] in PARTNERS
                and (held is None or entry[2]["identifier"] not in held)]
    require(Counter(map(companies.encode, selected)) == expected)
    trial = deepcopy(reviewed)
    with redirect_stdout(StringIO()):
        result = apply_official(trial, selected, active)
    require(result["added"] == len(partners))
    for before, after in zip(reviewed["series"], trial["series"], strict=True):
        delta = Counter(map(companies.encode, after["rows"]))
        delta.subtract(map(companies.encode, before["rows"]))
        require(delta == Counter(companies.encode(item) for key, _, item in selected
                                 if key == before["key"]))
    moved = {f"{key}/{day}/{ordinal}" for key, day, ordinal in partners}
    retained = [entry for entry in entries if entry[2]["position"] not in moved]
    require(set(check_entries(remaining, retained)) <= {"literal_review"})
    total = sum(len(group["rows"]) for group in trial["series"])
    require(total + len(remaining) == len(records))
    if held is not None:
        # Do not expose a small hold by subtraction from the local trial.
        counts = Counter({"compatible": len(partners), "held": initial - len(partners)})
        result = dict(occurrences=summary(counts, initial), reconciled=total + len(remaining),
                      publication_approved=False)
        if build is not None:
            locations = verify_supplement(build, records, trial, len(remaining))
            verify_occurrences(records, remaining, trial, locations)
            verify_residual_channel(records, trial, remaining, retained)
            verify_channel_names(reviewed, trial, entries, retained, partners)
            result["channel_names_verified"] = True
            result["residual_channel_verified"] = True
            result["indexed_occurrences_verified"] = True
            result["coordinated_verified"] = True
        return result
    return dict(checked=len(partners), corporate=total, outside=len(remaining),
                publication_approved=False)


def corporate_holds(additional, exclusions):
    """One primary corporate exclusion per occurrence, independent of reuse rights."""
    groups = {
        "identifier": {"missing_id", "multiple_ids", "raw_label_or_mismatch", "id_format_or_check"},
        "designation": DESIGNATION_HOLDS,
        "field_review": {"contact_or_shape", "other_field"},
        "identity": {"identity_conflict"},
        "status": {"status"},
    }
    require(additional.keys() == exclusions.keys())
    counts = Counter()
    for cause in exclusions.values():
        matches = [key for key, reasons in groups.items() if cause in reasons]
        require(len(matches) == 1)
        counts[matches[0]] += 1
    return summary(counts, len(additional))


def check_entries(additional, entries):
    """Consume each source ordinal once. A missing match is a hold, never a deletion."""
    remaining = additional.copy()
    for key, day, item in entries:
        ordinal = int(item["position"].rsplit("/", 1)[-1])
        locator = key, day, ordinal
        require(locator in remaining and item["position"] == f"{key}/{day}/{ordinal}")
        row = remaining.pop(locator)
        status, listed, expiry, application, sections = detail(row)
        codes = source_positions.codes(row, companies)
        number = (codes[0]["value"] if len(codes) == len(row["identifiers"]) == 1
                  and codes[0]["valid"] else "")
        outcome = row.get("outcome_raw", "")
        label = outcome if outcome.isprintable() and source_positions.OUTCOME.fullmatch(outcome) else status
        form = source_positions.literal(row["name"], companies)
        require(form is not None and item == dict(
            position=f"{key}/{day}/{ordinal}", name=row["name"], form=form, status=status,
            status_text=label, listed=listed, expiry=expiry, application=application,
            sections=list(sections), identifier=number, source_codes=codes))
    causes = Counter()
    for row in remaining.values():
        if source_positions.literal(row["name"], companies) is None:
            causes["literal_review"] += 1
        elif row["source_status"] not in companies.STATUS:
            causes["status_review"] += 1
        else:
            causes["match_review"] += 1
    require(len(entries) + sum(causes.values()) == len(additional))
    return causes


def classify(records, blanks):
    """Diagnose every unrepaired occurrence without selecting a conflicting name."""
    from white_list_archive.publishing.official_names import MIXED, parse
    candidates = defaultdict(list)
    for row in records:
        key = row["source_key"], row["reference_date"], companies._identifier(row)
        if key in blanks:
            candidates[key].append(row)
    result = Counter()
    for key, count in blanks.items():
        rows = candidates[key]
        require(rows)
        if len(rows) != count or len({r["name"] for r in rows}) != 1:
            cause = "multiplicity"
        else:
            name = rows[0]["name"]
            fields = parse(name, companies.FORMS)
            if not fields:
                cause = "mixed_marker" if MIXED.search(companies._fold(name)) else "unresolved_text"
            elif any(reason(r, key[2], fields, {name}) != "admitted" for r in rows):
                cause = "source_hold"
            else:
                cause = "mismatch"
        result[cause] += count
    return result


def binding_outcomes(candidates, reviewed):
    """Only bind an entire blank signature group, never an arbitrary subset."""
    from white_list_archive.publishing.official_names import parse

    targets = Counter((group["key"], group["date"], signature(item))
                      for group in reviewed["series"] for item in group["rows"] if not item["name"])
    results = Counter()
    for key, count in targets.items():
        rows = candidates.get(key, ())
        require(len(rows) == count)
        if count != 1:
            results["ambiguous_occurrence"] += count
            continue
        row, = rows
        fields = parse(row["name"], companies.FORMS)
        number, form = key[2][:2]
        if not fields or fields["form"] != form:
            results["text_or_form_review"] += 1
        elif reason(row, number, fields, {row["name"]}) != "admitted":
            results["source_hold"] += 1
        else:
            results["unique_candidate"] += 1
    return results


def verify_name_changes(before, after, candidates):
    """Bind each restored name to its source signature without pairing by order."""
    from white_list_archive.publishing.official_names import parse

    key, day = before["key"], before["date"]
    require((key, day) == (after["key"], after["date"]))
    original = Counter((signature(item), item["name"]) for item in before["rows"])
    reviewed = Counter((signature(item), item["name"]) for item in after["rows"])
    removed = original - reviewed
    require(all(not name for _, name in removed))
    expected = Counter()
    for (identity, _), count in removed.items():
        rows = candidates.get((key, day, identity), ())
        require(len(rows) == count and len({row["name"] for row in rows}) == 1)
        fields = parse(rows[0]["name"], companies.FORMS)
        require(fields and fields["form"] == identity[1] and fields["name"])
        expected[(identity, fields["name"])] += count
    require(reviewed - original == expected)
    return sum(expected.values())


def reconcile(records, original, reviewed, names, entries, *, build=None):
    candidates = defaultdict(list)
    exclusions = {}
    represented, additional = split(records, original, candidates=candidates, exclusions=exclusions)
    causes = check_entries(additional, entries)
    # All three allowed statuses below satisfy the residual reader's status rule.
    # Every omitted position must therefore have a rejected literal.
    require(not (set(causes) - {"literal_review"}))
    require(len(additional) == 1333 and sum(represented.values()) == 1841)
    for (key, _, _), row in additional.items():
        represented[(key, row["source_status"])] += 1
    require(represented == Counter({("brescia-listed", "listed"): 2048,
                                    ("brescia-listed", "renewal_update_in_progress"): 156,
                                    ("brescia-applicants", "pending"): 970}))
    blanks = Counter()
    recovered = 0
    for before, after in zip(original["series"], reviewed["series"], strict=True):
        recovered += verify_name_changes(before, after, candidates)
        for item in after["rows"]:
            if not item["name"]:
                blanks[(after["key"], after["date"], item["identifier"])] += 1
    require(sum(blanks.values()) == 38 and recovered == 585)
    unresolved = Counter(names)
    require(unresolved.pop("restored", 0) + unresolved.pop("repeated", 0) == 585)
    require(set(unresolved) <= {"mixed_marker", "unresolved_text", "multiplicity", "source_hold", "mismatch"})
    require(classify(records, blanks) == unresolved)
    # Never disclose the size or composition of the small complementary hold.
    partners = {}
    constraints = designation_constraints(records, additional, exclusions,
                                          {"corporate": 25, "partnership": 246}, partners=partners)
    require(len(partners) == 161)
    held = set()
    forms = pinned_form_review(partners, held=held)
    return dict(restored_names_verified=recovered, names=summary(unresolved, 38), additional_checked=len(additional),
                corporate_holds=corporate_holds(additional, exclusions),
                designation_review=designation_review(additional, exclusions, 621),
                designation_constraints=constraints,
                national_forms=forms,
                national_trial=partner_trial(records, reviewed, partners, additional, entries, held=held, build=build),
                local_trial=partner_trial(records, reviewed, partners, additional, entries),
                occurrence_binding=summary(binding_outcomes(candidates, reviewed), 38),
                additional_review_required=bool(causes), reconciled=sum(represented.values()),
                publication_approved=False)
