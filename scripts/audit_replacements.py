"""Reproduce selected replacements in the evidence environment. No row exports."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
import json
import logging
import os

from company_index import SELECTOR, diagnose, reviews, suffix_group
from suffix_markers import breakdown
from white_list_archive.publishing import companies, documentary_depth as depth
from replay_companies import _verified_pair
from white_list_archive.publishing.presences import SELECTION, exports


def _savona_proof(projection, stats):
    """Prove the proposal changes only blank names in the 23 December derivative."""
    from white_list_archive.publishing.official_names import FIELDS
    allowed = {"restored", "multiplicity", "mixed_marker", "unresolved_text", "source_hold", "mismatch"}
    if (set(stats) - allowed or any(type(n) is not int or n < 0 for n in stats.values())
            or sum(stats.values()) != 51):
        raise ValueError("Unexpected Savona name balance")

    # The reviewed projection has no source_name fields. Reverse only the
    # name enrichments and reproduce its exact bytes, including both roles.
    original = []
    changes = []
    for group in projection["series"]:
        rows = []
        for row in group["rows"]:
            if "source_name" in row:
                if not row["name"] or group["key"] != "savona-listed":
                    raise ValueError("Unexpected Savona name target")
                changes.append([group["key"], group["date"], row])
                row = {k: v for k, v in row.items() if k not in FIELDS}
                row["name"] = ""
            rows.append(row)
        original.append(dict(group, rows=sorted(rows, key=companies.encode)))
    baseline = companies.summary(dict(projection, series=original))
    if (baseline["sha256"] != depth.SAVONA_INDEX_SHA or baseline["corporate"] != 134
            or baseline["identifiers"] != 134 or baseline["names"] != 83
            or len(changes) != stats.get("restored", 0)):
        raise ValueError("Savona projection mismatch")

    payload = companies.encode(sorted(changes, key=companies.encode))
    return dict(edition=depth.SAVONA_DAY, trial_sha256=depth.SAVONA_TRIAL,
                baseline_sha256=baseline["sha256"], cards=134, visible_before=83,
                visible_proposed=83 + len(changes), remaining=51 - len(changes),
                reasons=dict(stats), proposal_bytes=len(payload),
                proposal_sha256=companies.digest(payload), publications=0)


def partial_names(*, diagnostics=None):
    """Only enrich rows already present in the three partial projections."""
    from company_index import restore_edition_names
    from white_list_archive.publishing.presences import PARTIAL
    result = []
    stats = Counter()
    seen = set()
    for path, pin in reviews().values():
        if path.stem not in PARTIAL:
            continue
        sha, counts = PARTIAL[path.stem]
        if pin["trial_sha256"] != sha:
            raise ValueError("Partial edition mismatch")
        registry, projection = _verified_pair(path, pin)
        if {s["key"]: len(s["rows"]) for s in projection["series"]} != counts:
            raise ValueError("Partial population mismatch")
        blanks = [(s["key"], s["date"], row) for s in projection["series"]
                  for row in s["rows"] if not row["name"]]
        outcomes = restore_edition_names(projection, registry["records"], set(counts), allow_repeated=True)
        if diagnostics is not None and path.stem == "savona-2026-12-23":
            if sha != depth.SAVONA_TRIAL or pin["corporate_projection"]["sha256"] != depth.SAVONA_INDEX_SHA:
                raise ValueError("Unbound Savona name review")
            diagnostics["savona_name_review"] = _savona_proof(projection, outcomes)
        stats.update(outcomes)
        result.extend([key, day, row] for key, day, row in blanks if row["name"])
        seen.add(path.stem)
    if seen != set(PARTIAL):
        raise ValueError("Missing partial edition")
    return result, stats


def measure(*, bundle=False, revised=False, official=False, exact=False, partial=False, expanded=False, positions=False):
    replacement_rows = []
    from company_index import restore_edition_names, apply_official
    local_entries = []
    local_stats = Counter()
    from white_list_archive.publishing.official_names import candidates
    from company_index import reason
    corporate = []
    metrics = Counter()
    from form_review import scan
    from company_index import restore_names
    analysis = Counter()
    extended = []
    extra = []
    national = json.loads(exports(SELECTOR.parent)['presenze.json'])
    totals = Counter()
    detail = Counter()
    qualified = 0
    seen = set()
    editions = set()
    for path, pin in reviews().values():
        if path.stem not in SELECTION:
            continue
        trial = json.loads(path.read_bytes())
        keys = set(trial['changes'])
        selected = [s for s in national['series'] if s['source_key'] in keys]
        if (len(selected) != len(keys) or seen & keys
                or any(s['reference_date'] != trial['changes'][s['source_key']]['reference_date']
                       or s['presences'] != trial['changes'][s['source_key']]['count']
                       for s in selected)):
            raise ValueError('Replacement selection mismatch')
        editions.add(path.stem)
        registry, projection = _verified_pair(path, pin)
        # Match the exact scope of companies.project(registry, trial['changes']).
        scope = {'records': [r for r in registry['records'] if r['source_key'] in keys]}
        if expanded or not bundle:
            replacement_rows.extend(scope['records'])
        if official or not bundle:
            entries, counts = candidates(scope["records"], keys, companies, reason)
            corporate.extend(entries)
            metrics.update(counts)
            if exact or not bundle:
                from copy import deepcopy
                copy = deepcopy(projection)
                dates = {s["source_key"]: s["reference_date"] for s in selected}
                apply_official(copy, entries, dates)
                remaining = [(group["key"], group["date"], item) for group in copy["series"]
                             for item in group["rows"] if not item["name"]]
                local_stats.update(restore_edition_names(copy, scope["records"], keys))
                local_entries.extend([key, day, item] for key, day, item in remaining if item["name"])
        additions = defaultdict(list)
        stats = diagnose(scope, projection, projection, {'series': selected}, collect=additions)
        qualified += stats.get("qualified_for_review", 0)
        dates = {s["source_key"]: s["reference_date"] for s in selected}
        extra.extend([key, dates[key], dict(item)] for key, entries in additions.items() for _, item in entries)
        if not bundle or revised:
            outcome, parsed = scan(scope["records"], keys)
            analysis.update(outcome)
            analysis["names"] += restore_names(scope, additions)
            extended.extend([key, dates[key], item] for key, entries in additions.items() for _, item in entries)
            extended.extend([key, dates[key], item] for key, entries in parsed.items() for item in entries)
        detail.update(breakdown(scope["records"], suffix_group))
        totals.update(stats['first_failure'])
        seen.update(keys)
    if editions != set(SELECTION):
        raise ValueError('Missing reviewed replacement')
    if sum(detail.values()) != totals["unrecognised_suffix"]:
        raise ValueError("Incomplete suffix census")
    if len(extra) != qualified:
        raise ValueError("Unbalanced corporate additions")
    payload = companies.encode(sorted(extra, key=companies.encode))
    new = companies.encode(sorted(extended, key=companies.encode))
    names = companies.encode(sorted(corporate, key=companies.encode))
    updated = companies.encode(sorted(corporate + local_entries, key=companies.encode))
    if partial or not bundle:
        diagnostics = {}
        matched, holds = partial_names(diagnostics=None if bundle else diagnostics)
        combined = companies.encode(sorted(corporate + local_entries + matched, key=companies.encode))
        if expanded or not bundle:
            from residual_review import proposals
            additions_v2 = proposals(replacement_rows, seen)
            detailed = companies.encode(sorted(corporate + local_entries + matched + additions_v2, key=companies.encode))
            if positions:
                from residual_review import census
                return census(replacement_rows, seen, package=json.loads(detailed))
            if expanded:
                return detailed
        if partial:
            return combined
    if official:
        return updated if exact else names
    if bundle:
        return new if revised else payload
    from residual_review import census
    delta = []

    def check_national(body, published, selected):
        if "savona_name_review" in diagnostics:
            from savona_national_review import review
            diagnostics["savona_national_review"] = review(body, published, selected, matched)

    audit = census(replacement_rows, seen, collect=delta, review=check_national)
    release = companies.encode(sorted(json.loads(detailed) + delta, key=companies.encode))
    return dict(position_bytes=len(release), position_count=len(json.loads(release)), position_sha=companies.digest(release),
                residual_census=audit, expanded_bytes=len(detailed), expanded_count=len(json.loads(detailed)),
                expanded_sha=companies.digest(detailed), partial_fields=dict(holds), combined_count=len(corporate) + len(local_entries) + len(matched),
                combined_bytes=len(combined), combined_sha=companies.digest(combined),
                exact_count=len(corporate) + len(local_entries), exact_bytes=len(updated),
                exact_sha=companies.digest(updated), local_fields=dict(local_stats),
                official_sha=companies.digest(names), official_bytes=len(names), official_count=len(corporate),
                official_fields=dict(metrics), analysis=dict(analysis), revised_sha=companies.digest(new), revised_bytes=len(new),
                revised_count=len(extended), cohort_sha256=companies.digest(payload), cohort_bytes=len(payload),
                suffix_markers=dict(detail), qualified_for_review=qualified,
                replayed_series=len(seen), exclusions=sum(totals.values()),
                reasons=dict(totals), publications=0, **diagnostics)


if __name__ == '__main__':
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, 'w') as sink, redirect_stdout(sink), redirect_stderr(sink):
            result = measure()
    except (Exception, SystemExit):
        raise SystemExit('Replacement diagnosis unavailable') from None
    print(json.dumps(result, sort_keys=True))
