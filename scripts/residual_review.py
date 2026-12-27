"""Reconcile each selected series to published observations, never log literals."""
from collections import Counter, defaultdict
import json
import re

from white_list_archive.publishing import companies
from white_list_archive.publishing.official_names import structured, parse, PARTNERS, MIXED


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


def census(replacements, keys):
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
    by_key = defaultdict(list)
    for r in records:
        by_key[r["source_key"]].append(r)
    totals, markers, vacant, extra = Counter(), Counter(), Counter(), Counter()
    seen = set()
    for s in published["series"]:
        k = s["key"]
        if k not in active:
            continue
        if (k in seen or len(by_key[k]) != active[k]["presences"] or s["date"] != active[k]["reference_date"]
                or any(r["reference_date"] != s["date"] for r in by_key[k])):
            raise ValueError("Unmatched scope")
        seen.add(k)
        covered = Counter((r["identifier"], r["status"], r["listed"], r["expiry"], r["application"],
                           tuple(r["sections"])) for r in s["rows"])
        left = []
        for r in by_key[k]:
            sig = (companies._identifier(r), r["source_status"], companies._date(r.get("observed_listing_date")),
                   companies._date(r.get("observed_expiry_date")), companies._date(r.get("application_date")),
                   tuple(companies._sections(r.get("requested_activities", []))))
            if covered[sig]:
                covered[sig] -= 1
            else:
                left.append(r)
        rest = Counter()
        for sig, n in covered.items():
            rest[sig[0]] += n
        for r in left:
            number = companies._identifier(r)
            if rest[number]:
                rest[number] -= 1
                extra["fallback"] += 1
                continue
            why, marker = category(r)
            totals[why] += 1
            if marker:
                markers[why] += 1
            vacant[s["authority"]] += 1
        if sum(rest.values()):
            raise ValueError("Unmatched identities")
    documentary = Counter()
    for entry in national["series"]:
        if entry.get("coverage") == "documentary_only":
            documentary[entry["authority_key"]] += entry["presences"]
    expected = sum(s["presences"] for s in active.values())
    expected -= sum(len(s["rows"]) for s in published["series"] if s["key"] in active)
    if (seen != set(active) or sum(totals.values()) != expected
            or expected + sum(documentary.values()) != national["total"] - sum(len(s["rows"]) for s in published["series"])):
        raise ValueError("Unbalanced census")
    return dict(total=sum(totals.values()), documentary=documentary, reasons=totals, explicit=markers, largest=vacant.most_common(10),
                matches=extra, baseline=companies.digest(body), base_count=len(base),
                base_sha=companies.digest(companies.encode(sorted(base, key=companies.encode))))
