"""Reconcile each selected series to published observations, never log literals."""
from collections import Counter, defaultdict
import json
import re

from white_list_archive.publishing import companies, structural_rows
from white_list_archive.publishing.official_names import structured, parse, PARTNERS, MIXED


from white_list_archive.publishing.source_positions import literal, codes, tokens, PERSONAL, OUTCOME


def detail(record):
    return (record["source_status"], companies._date(record.get("observed_listing_date")),
            companies._date(record.get("observed_expiry_date")), companies._date(record.get("application_date")),
            tuple(companies._sections(record.get("requested_activities", []))))


def difference(records, group):
    """Match literal source observations before consuming unnamed occurrences."""
    # The reviewed register can exclude two proven headers. Keep the original
    # indices of all surviving positions, including positions after the gap.
    headers = set()
    if (group["key"] == structural_rows.SOURCE and group["date"] == structural_rows.DAY
            and group["total"] == 399 and len(records) == 401):
        for i, record in enumerate(records, 1):
            if (record.get("source_row_ordinal") != i or
                    record.get("capture_sha256") != "bundle:" + structural_rows.BUNDLE):
                raise ValueError("Pordenone ordinal or bundle mismatch")
            if structural_rows.excluded(record):
                headers.add(i)
        if headers != set(structural_rows.HEADERS):
            raise ValueError("Pordenone headers missing")
    buckets = defaultdict(list)
    for i, record in enumerate(records, 1):
        if record["source_key"] != group["key"] or record["reference_date"] != group["date"]:
            raise ValueError("Wrong source edition")
        if i not in headers:
            buckets[(companies._identifier(record), *detail(record))].append((i, record))
    if len(records) - len(headers) != group["total"]:
        raise ValueError("Source population changed")
    used = {int(r["position"].split("/")[-1]) for r in group["rows"] if "position" in r}
    if headers & used:
        raise ValueError("Published position refers to an excluded header")
    for item in sorted(group["rows"], key=lambda r: not r["name"]):
        if "position" in item:
            continue
        signature = (item["identifier"], item["status"], item["listed"], item["expiry"],
                     item["application"], tuple(item["sections"]))
        pool = buckets[signature]
        if not pool:
            raise ValueError("Observation mismatch")
        name = item.get("source_name", item["name"])
        index = next((i for i, (_, r) in enumerate(pool) if r["name"] == name), None)
        if index is None and len({r["name"] for _, r in pool}) > 1:
            pool.pop()
            buckets[signature] = [(0, r) for _, r in pool]
        else:
            pool.pop(index if index is not None else -1)
    return [pair for pool in buckets.values() for pair in pool if pair[0] not in used]


def project(records, group, counts, skip):
    entries = []
    for ordinal, record in difference(records, group):
        if (group["key"], ordinal) in skip:
            counts["already_proposed"] += 1
            continue
        form = literal(record["name"], companies)
        status, listed, expiry, application, sections = detail(record)
        if not ordinal or form is None or not re.fullmatch(r"[a-z][a-z_]{0,60}", status):
            counts["mixed_or_ambiguous"] += 1
            continue
        ids = codes(record, companies)
        identifier = ids[0]["value"] if len(ids) == 1 and len(record["identifiers"]) == 1 and ids[0]["valid"] else ""
        pos = f'{group["key"]}/{group["date"]}/{ordinal}'
        outcome = record.get("outcome_raw", "")
        source_status = outcome if outcome.isprintable() and OUTCOME.fullmatch(outcome) else status
        row = dict(position=pos, status_text=source_status, name=record["name"], form=form, status=status,
                   identifier=identifier, source_codes=ids, listed=listed, expiry=expiry,
                   application=application, sections=list(sections))
        entries.append([group["key"], group["date"], row])
        counts["visible"] += 1
        counts["no_form"] += int(not form)
        counts["multiple"] += int(len(ids) > 1)
        counts["invalid"] += int(any(not i["valid"] for i in ids))
        counts["no_identifiers"] += int(not record["identifiers"])
        counts["personal"] += int(any(PERSONAL.fullmatch(v) for v in tokens(record)))
        if status not in companies.STATUS:
            counts["status_" + status] += 1
    return entries


def batch(records, groups, keys, skip=()):
    rows = defaultdict(list)
    for r in records:
        if r["source_key"] in keys:
            rows[r["source_key"]].append(r)
    counts = Counter()
    output = []
    for group in groups:
        if group["key"] in keys:
            output.extend(project(rows.pop(group["key"]), group, counts, skip))
    if rows:
        raise ValueError("Missing selected edition")
    return sorted(output, key=companies.encode), counts


def proposals(records, keys):
    from company_index import reason
    result = []
    for r in records:
        if r["source_key"] not in keys:
            continue
        number = companies._identifier(r)
        if not number or parse(r["name"], companies.FORMS):
            continue
        fields = structured(r["name"], companies.FORMS)
        if not fields or reason(r, number, fields, {r["name"]}) != "admitted":
            continue
        row = dict(fields, identifier=number, status=r["source_status"],
                   listed=companies._date(r.get("observed_listing_date")),
                   expiry=companies._date(r.get("observed_expiry_date")),
                   application=companies._date(r.get("application_date")),
                   sections=companies._sections(r.get("requested_activities", [])))
        result.append([r["source_key"], r["reference_date"], row])
    return result


FORM = re.compile(r"\b(?:" + "|".join([*companies.FORMS.values(), *PARTNERS.values()]) + r")\b")


def category(r):
    from company_index import reason
    name = companies._fold(r["name"])
    forms = list(FORM.finditer(name))
    number = companies._identifier(r)
    if not number:
        issue = reason(r, None, None, set())
        if issue == "id_format_or_check":
            token = r["identifiers"][0]
            token = token.get("raw_value") if isinstance(token, dict) else token
            if re.fullmatch(r"[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]", str(token), re.I):
                issue = "personal_pattern"
            elif re.fullmatch(r"\d{11}", str(token)):
                issue = "eleven_invalid"
        return issue, bool(forms)
    item = structured(r["name"], companies.FORMS)
    if item:
        why = reason(r, number, item, {name})
        if why != "admitted":
            return why, bool(forms)
        return ("new_rule" if not parse(r["name"], companies.FORMS) else "reconcile"), bool(forms)
    if len(forms) > 1:
        return "multiple_forms", True
    if forms:
        return ("mixed" if MIXED.search(name) else "form_text"), True
    if re.search(r"\b(?:DITTA|INDIVIDUALE|TITOLARE|IMPRESA INDIVIDUALE)\b", name):
        return "individual_marker", False
    if re.search(r"\b(?:CONSORZIO|COOP|COOPERATIVA|SOCIETA|S S|ONLUS|ASSOCIAZIONE|FONDAZIONE|SOCIETÀ|CONSORTILE)\b", name):
        return "collective_clue", False
    if re.search(r"\bDI\b", name):
        return "di_without_form", False
    return "no_form", False


def census(replacements, keys, *, package=None, collect=None, review=None):
    from company_index import SELECTOR, snapshot, REVIEWED_REGISTRY
    manifest = json.loads(SELECTOR.read_bytes())
    spec = manifest["files"]["registry.json"]
    raw = snapshot.download(snapshot.PAGES_URL + "data/registry.json", spec["bytes"])
    snapshot.verify(raw, spec, "registry.json")
    if companies.digest(raw) != REVIEWED_REGISTRY:
        raise ValueError("Changed baseline")
    body = snapshot.download(snapshot.PAGES_URL + "data/companies.json", 200_000_000)
    from white_list_archive.publishing.public_artifact import validate_index
    published = json.loads(body)
    validate_index(published)
    from white_list_archive.publishing.presences import exports
    national = json.loads(exports(SELECTOR.parent)["presenze.json"])
    active = {s["source_key"]: s for s in national["series"] if s.get("coverage", "national") == "national"}
    original = set(active) - keys
    records = [r for r in json.loads(raw)["records"] if r["source_key"] in original]
    base = proposals(records, original)
    records.extend(replacements)
    ordinal = Counter()
    skip = set()
    for row in replacements:
        k = row["source_key"]
        ordinal[k] += 1
        if proposals([row], keys):
            skip.add((k, ordinal[k]))
    changes, changed = batch(replacements, published["series"], keys, skip)
    if package is not None:
        if companies.digest(body) != "19a18840fd878e9e8fb548130409ce262c670a40b6e29010acf7b0e13a0f5535":
            raise ValueError("Different reference edition")
        return companies.encode(sorted(package + changes, key=companies.encode))
    main, stats = batch(records, published["series"], original)
    by_key = defaultdict(list)
    for r in records:
        by_key[r["source_key"]].append(r)
    totals, markers, vacant, extra = Counter(), Counter(), Counter(), Counter()
    seen = set()
    for s in published["series"]:
        k = s["key"]
        if k not in active:
            continue
        if (k in seen or s["total"] != active[k]["presences"]
                or len(by_key[k]) != s["total"] + structural_rows.correction(active[k])
                or s["date"] != active[k]["reference_date"]
                or any(r["reference_date"] != s["date"] for r in by_key[k])):
            raise ValueError("Unmatched scope")
        seen.add(k)
        for _, r in difference(by_key[k], s):
            why, marker = category(r)
            totals[why] += 1
            if marker:
                markers[why] += 1
            vacant[s["authority"]] += 1
    documentary = Counter()
    covered = {s["key"]: len(s["rows"]) for s in published["series"]}
    for entry in national["series"]:
        if entry.get("coverage") == "documentary_only":
            documentary[entry["authority_key"]] += entry["presences"] - covered.get(entry["source_key"], 0)
    expected = sum(s["presences"] for s in active.values())
    expected -= sum(len(s["rows"]) for s in published["series"] if s["key"] in active)
    if (seen != set(active) or sum(totals.values()) != expected
            or expected + sum(documentary.values()) != national["total"] - sum(len(s["rows"]) for s in published["series"])):
        raise ValueError("Unbalanced census")
    if collect is not None:
        collect.extend(changes)
    if review is not None:
        review(body, published, national)
    return dict(observations=stats, replacements=changed, proof=companies.digest(companies.encode(main)),
                total=sum(totals.values()), documentary=documentary, reasons=totals, explicit=markers, largest=vacant.most_common(10),
                matches=extra, baseline=companies.digest(body), base_count=len(base),
                base_sha=companies.digest(companies.encode(sorted(base, key=companies.encode))))
