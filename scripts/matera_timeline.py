"""Reconcile intermediate Matera files with a pinned private receipt, without event attribution."""
from collections import Counter, defaultdict
from datetime import datetime
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path

import matera_review as mt

# Version-specific receipts. These are independent captures, not inferred common editions.
REVIEW = "3364fad525dce5d74e787cef948ec27dd74676b1a794f1e973a75daae2e6d2b5"
ROOT = "https://prefettura.interno.gov.it/sites/default/files/54/"
HISTORY = {
    "listed_1": ("listed", (ROOT+"2026-09/elenco-imprese-iscritte-aggiornato-al-21-settembre.xlsx",
                            "6ed7291e-6ab0-48a3-b045-2eec3dcb24a5", 34112,
                            "e62cc4dd3ba9997a6145611220f5ea97ff2297a1995a2364ce4b0816c2bea871")),
    "listed_2": ("listed", (ROOT+"2026-10/elenchi-imprese-iscritte-settembre-2026.xlsx",
                            "7cce5280-49b5-4137-9a4e-0f9c368cd64f", 37367,
                            "53966757c0432c5395abcba86083273bed31a533add236cb2bca56a6c4b55d71")),
    "requests": ("applicant", (ROOT+"2026-09/elenco-imprese-richiedenti-iscrizione-settembre-2026.xlsx",
                               "6f48f4e2-e884-41d3-b403-7d2c1b8b9d08", 12621,
                               "49767b4dc3471ff2313ef78b9d814d22819c0d4e2682d775ff5007ba0ab12086")),
}


def review(store):
    response = store.client.get_object(Bucket=store.config.bucket,
        Key=f"history/v1/observations/{REVIEW}.json.gz")["Body"]
    try:
        with gzip.GzipFile(fileobj=response) as f:
            raw = f.read(8_000_001)
    finally:
        response.close()
    if len(raw) > 8_000_000 or sha256(raw).hexdigest() != REVIEW:
        raise ValueError("Unverified comparison")
    data = json.loads(raw)
    if (data["schema_version"] != 1 or data["method"] != "matera_paired_review_v1"
            or data["publication_approved"] is not False or len(data["journal"]) != 387
            or any(data["originals"][k]["sha256"] != pin[3] for k,pin in mt.PINS.items())):
        raise ValueError("Review boundary changed")
    return data


def identity(row):
    facts = row["source_fields"]["confirmed"]
    code = mt.compact(facts["fiscal"])
    if mt.check(code, "cf") != "pass" or not mt.prior.name(row):
        raise ValueError("Incomplete identity hypothesis")
    return code, mt.prior.name(row)


def join(journal, files):
    """Count once per current row, with all earlier positions retained in the private evidence."""
    index_code, index_name = defaultdict(set), defaultdict(set)
    by_address = {}
    for key, records in files.items():
        for row in records:
            code, name = identity(row)
            address = key, row["record_locator"]
            if address in by_address:
                raise ValueError("Repeated locator in historical file")
            by_address[address] = row
            index_code[code].add(address)
            index_name[name].add(address)
    summary, trace, distinct = Counter(), [], defaultdict(set)
    for item in journal:
        row = item["row"]
        code, name = identity(row)
        addresses = sorted(index_code.get(code,set()) | index_name.get(name,set()))
        same = [a for a in addresses if identity(by_address[a]) == (code,name)]
        if len(addresses) != len(same) or len({a[0] for a in same}) != len(same):
            result = "review"
            if len(addresses) != len(same):
                reason = "disagreeing_fields"
            else:
                status_pairs = [(k, by_address[k,loc]["source_fields"]["confirmed"].get("status"))
                                for k,loc in same]
                if (len(set(status_pairs)) == len(same)
                        and all(status in {"listed","request","update"} for _,status in status_pairs)):
                    reason = "same_identity_distinct_states"
                else:
                    reason = "same_identity_unresolved"
            summary["review_" + reason] += 1
        elif not same:
            result = "no_hit"
        else:
            result = "confirmed"
        group = item["result"]
        summary["all_" + result] += 1
        summary[group + "_" + result] += 1
        if group == "absent":
            distinct[identity(row)].add(result)
        if result == "confirmed":
            for key, _ in same:
                summary[group + "_also_" + key] += 1
            if group == "absent":
                summary["absent_pattern_" + "_".join(sorted(a[0] for a in same))] += 1
        trace.append(dict(current=row["record_locator"], role=item["role"],
                          previous=group, intermediate=addresses, comparison=result))
    if (len(trace) != len(journal)
            or len({(i["role"],i["current"]) for i in trace}) != len(trace)):
        raise ValueError("Current locator mismatch")
    for outcomes in distinct.values():
        result = next(iter(outcomes)) if len(outcomes) == 1 else "review"
        summary["distinct_absent_" + result] += 1
    return dict(summary), trace


def residuals(journal, trace):
    """Deduplicate only matching fiscal/name pairs in the residual, without changing rows."""
    if len(journal) != len(trace):
        raise ValueError("Unbalanced comparison")
    result = set()
    for item, link in zip(journal, trace):
        if (item["role"], item["row"]["record_locator"]) != (link["role"], link["current"]):
            raise ValueError("Different row order")
        if item["result"] == "absent" and link["comparison"] == "no_hit":
            result.add(identity(item["row"]))
    return result


def compare_holds(held, later, residual):
    """Use original cells of held rows for review only. Never transfer a value between files."""
    names, codes = defaultdict(list), defaultdict(list)
    for row in later:
        code, name = identity(row)
        names[name].append(row)
        codes[code].append(row)
    summary = Counter()
    by_name, by_code = set(), set()
    for facts in held:
        code = mt.compact(facts["fiscal"])
        name = mt.prior.name(facts)
        if name:
            by_name.add(name)
        if code:
            by_code.add(code)
        matches = names.get(name, [])
        valid = bool(code and mt.check(code, "cf") == "pass")
        summary["field_valid" if valid else "field_other" if code else "field_empty"] += 1
        summary["named" if name else "unnamed"] += 1
        summary["status_" + facts["status"]] += 1
        if not matches:
            outcome = "no_name_match"
        elif len(matches) > 1:
            same_status = [r for r in matches if r["source_fields"]["confirmed"]["status"] == facts["status"]]
            outcome = "multiple_names_one_status" if len(same_status) == 1 else "multiple_names"
        elif valid and identity(matches[0])[0] == code and len(codes[code]) == 1:
            outcome = "same_name_code"
        else:
            outcome = "name_alone" if not valid else "disagreement"
        summary[outcome] += 1
        facts["review_only"] = dict(outcome=outcome, by_name=[r["record_locator"] for r in matches],
            by_code=[r["record_locator"] for r in codes.get(code, [])])
    summary["residual_partial_hits"] = sum(name in by_name or code in by_code for code, name in residual)
    return dict(summary)


def held_grid(held, later, residual):
    """Check every cell, never derive a missing value from another workbook."""
    names, codes = defaultdict(set), defaultdict(set)
    evidence = {}
    for row in later:
        code, name = identity(row)
        loc = row["record_locator"]
        names[name].add(loc)
        codes[code].add(loc)
        evidence[loc] = row["source_fields"]["confirmed"]["status"]
    summary, patterns, links, shapes = Counter(), Counter(), [], Counter()
    checked = set()
    for facts in held:
        fiscal, company = facts["columns"][1:3]
        values = facts["literal_cells"]
        if values.get(fiscal, "") != facts["fiscal"] or values.get(company, "") != facts["name"]:
            raise ValueError("Held cell drift")
        observed, labelled = {}, {}
        for column, value in values.items():
            code = mt.compact(value)
            name = mt.prior.name({"name": value})
            if mt.check(code, "cf") == "pass":
                observed[column] = code
            if name in names:
                labelled[column] = name
            if column in (fiscal, company):
                kind = ("valid" if column in observed else "reference_name" if column in labelled
                        else "blank" if not code else "digits" if code.isascii() and code.isdigit()
                        else "text")
                shapes[column + "_" + kind] += 1
        by_code = {loc for v in observed.values() for loc in codes.get(v, ())}
        by_name = {loc for v in labelled.values() for loc in names.get(v, ())}
        common = by_code & by_name
        eligible = {loc for loc in common if evidence[loc] == facts["status"] == "update"}
        summary["has_valid_token"] += bool(observed)
        summary["has_reference_name"] += bool(labelled)
        summary["has_both_on_row"] += bool(common)
        summary["residual_partial"] += any(code in observed.values() or name in labelled.values()
                                           for code,name in residual)
        checked.update((code,name) for code in observed.values() for name in labelled.values())
        match = None
        if (len(eligible) == 1 and len(observed) == len(labelled) == 1
                and by_code == by_name and not set(observed) & set(labelled)):
            match, = eligible
            patterns[(next(iter(observed)),next(iter(labelled)))] += 1
        link = dict(code_columns=sorted(observed), name_columns=sorted(labelled),
                    by_code=sorted(by_code), by_name=sorted(by_name), candidate=match)
        facts["grid_review"] = link
        links.append(link)
    occurrences = Counter(link["candidate"] for link in links if link["candidate"])
    # A layout is corroborated only for a complete one-to-one block. This
    # supplies private row hypotheses, not a relabelling of the source header.
    targets = {k for k,v in evidence.items() if v == "update"}
    corroborated = (bool(held) and len(patterns) == 1 and set(occurrences) == targets
                    and len(targets) == len(held) and all(v == 1 for v in occurrences.values()))
    for link in links:
        link["block_confirmed"] = corroborated
    return dict(rows=len(held), distinct_targets=len(occurrences), matched=sum(occurrences.values()),
                block_confirmed=corroborated, residual_exact=len(checked & residual),
                counts=dict(summary), header_cells=dict(shapes),
                patterns=[dict(fiscal=f, name=n, rows=c) for (f,n),c in sorted(patterns.items())])


def replay(store, config, *, held=None):
    import traceback
    receipts, files, profiles, failed = {}, {}, {}, {}
    for key, (role,pin) in HISTORY.items():
        try:
            stage = "catalogue_and_bytes"
            raw, receipts[key] = mt.original(store,pin)
            stage = "capture_date"
            if datetime.fromisoformat(receipts[key]["captured_at"]) >= datetime.fromisoformat("2026-10-16T00:00:00+00:00"):
                raise ValueError("Prior capture changed")
            stage = "scope"
            cfg, = [s for s in config if s["sha256"] == mt.BASE[role]]
            stage = "physical_review"
            retained = []
            rows, profile = mt.inspect(raw,role,cfg,held=retained)
            stage = "validation"
            if not rows or len({r["record_locator"] for r in rows}) != len(rows):
                raise ValueError("Historical row counts")
            for r in rows:
                identity(r)
            if held is not None:
                held[key] = retained
            files[key] = rows
            profiles[key] = dict(profile, rows=len(rows))
        except Exception as exc:
            lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__) if f.filename == mt.__file__]
            failed[key] = dict(stage=stage, lines=lines, error=type(exc).__name__)
    return receipts, files, profiles, failed


def cross_roles(groups):
    """Same name, CF and status can still describe distinct procedures. Do not deduplicate."""
    index = defaultdict(list)
    for role, records in groups.items():
        for row in records:
            index[identity(row)].append((role,row["source_fields"]["confirmed"]["status"]))
    counts = Counter()
    for entries in index.values():
        if len(entries) == 1:
            continue
        by_role = dict(entries)
        if len(entries) != 2 or set(by_role) != {"listed", "applicant"}:
            counts["repeated_in_file"] += 1
            continue
        left, right = by_role["listed"], by_role["applicant"]
        if "unknown" in (left,right):
            counts["unknown_status"] += 1
        else:
            counts[left + "_and_" + right] += 1
        counts["matched_across_files"] += 1
    return dict(counts)


def previous(journal, files, path, supplement):
    """Replay shard 0 slots 2 and 6 of #914. It paired a current file with a historical one."""
    current = {k:[item["row"] for item in journal if item["role"] == k] for k in mt.BASE}
    result = dict(current_cross=cross_roles(current))
    if "requests" not in files:
        return result, {}
    if len(current["listed"]) != 287 or len(files["requests"]) != 40:
        raise ValueError("Frozen population drift")
    groups = dict(listed=current["listed"], applicant=files["requests"])
    series, rows = mt.prior.selected(path)
    scoped = {mt.prior.key(r) for r in supplement}
    if not scoped <= series.keys() or scoped & rows.keys():
        raise ValueError("Supplement overlap")
    for row in supplement:
        rows[mt.prior.key(row)].append(row)
    baseline = {}
    for key, series_row in series.items():
        if key[0] != "matera":
            continue
        role = key[3]
        if (role in baseline or series_row["sha256"] != mt.BASE[role]
                or len(rows[key]) != series_row["presences"]):
            raise ValueError("July selection drift")
        baseline[role] = rows[key]
    local, items, prior_rows = mt.compare(groups, baseline)
    if (len(prior_rows) != 327 or local["listed"]["first"]["unseen"] != 76
            or local["applicant"]["first"]["unseen"] != 1):
        raise ValueError("Historical cohort drift")
    external = mt.national.compare(items, rows, series, area="matera")
    prior_listed = {k:v for k,v in files.items() if k != "requests"}
    earlier, trace = join(prior_rows,prior_listed) if prior_listed else ({},[])
    result.update(historical_cohort=local, historical_cross=cross_roles(groups),
                  historical_external=dict(external), earlier_listed=earlier)
    return result, dict(journal=prior_rows, hypotheses=items, trace=trace, selected=list(series.values()),
                        detailed=[list(k) for k,v in rows.items() if v])


def run(store, path, supplement):
    data = review(store)
    config = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    held = {}
    receipts, files, profiles, failed = replay(store, config, held=held)
    counts, trace = join(data["journal"], files) if files else ({}, [])
    cohorts, targeted = previous(data["journal"], files, path, supplement)
    if not failed:
        current = residuals(data["journal"], trace)
        historical = residuals(targeted["journal"], targeted["trace"])
        cohorts["residual_comparison"] = dict(shared=len(current & historical),
            only_current=len(current - historical), only_historical=len(historical - current))
        cohorts["held_comparison"] = compare_holds(held["listed_1"], files["listed_2"], current | historical)
        cohorts["held_grid"] = held_grid(held["listed_1"], files["listed_2"], current | historical)
    digest = mt.prior.save_snapshot(store, dict(schema_version=1, method="matera_intermediate_v3",
        held=held,
        revision=os.environ["GITHUB_SHA"], receipt=REVIEW, originals=receipts, failed=failed,
        profiles=profiles, counts=counts, rows=files, decisions=trace, cohorts=cohorts, targeted=targeted,
        publication_approved=False, edition_verified=False))
    return dict(counts=counts, profiles=profiles, verified_sha256=digest, failed=failed,
                complete_files=len(files), expected_files=len(HISTORY), **cohorts)
