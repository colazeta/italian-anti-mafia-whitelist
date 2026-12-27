"""Reproduce selected replacements in the evidence environment. No row exports."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
import json
import logging
import os

from company_index import SELECTOR, diagnose, reviews, suffix_group
from suffix_markers import breakdown
from white_list_archive.publishing import companies
from replay_companies import _verified_pair
from white_list_archive.publishing.presences import SELECTION, exports


def measure(*, bundle=False, revised=False, official=False, exact=False):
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
    if official:
        return updated if exact else names
    if bundle:
        return new if revised else payload
    return dict(exact_count=len(corporate) + len(local_entries), exact_bytes=len(updated),
                exact_sha=companies.digest(updated), local_fields=dict(local_stats),
                official_sha=companies.digest(names), official_bytes=len(names), official_count=len(corporate),
                official_fields=dict(metrics), analysis=dict(analysis), revised_sha=companies.digest(new), revised_bytes=len(new),
                revised_count=len(extended), cohort_sha256=companies.digest(payload), cohort_bytes=len(payload),
                suffix_markers=dict(detail), qualified_for_review=qualified,
                replayed_series=len(seen), exclusions=sum(totals.values()),
                reasons=dict(totals), publications=0)


if __name__ == '__main__':
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, 'w') as sink, redirect_stdout(sink), redirect_stderr(sink):
            result = measure()
    except (Exception, SystemExit):
        raise SystemExit('Replacement diagnosis unavailable') from None
    print(json.dumps(result, sort_keys=True))
