"""Reproduce selected replacements in the evidence environment. No row exports."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import json
import logging
import os

from company_index import SELECTOR, diagnose, reviews
from replay_companies import _verified_pair
from white_list_archive.publishing.presences import SELECTION, exports


def measure():
    national = json.loads(exports(SELECTOR.parent)['presenze.json'])
    totals = Counter()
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
        stats = diagnose(scope, projection, projection, {'series': selected})
        totals.update(stats['first_failure'])
        seen.update(keys)
    if editions != set(SELECTION):
        raise ValueError('Missing reviewed replacement')
    return dict(replayed_series=len(seen), exclusions=sum(totals.values()),
                reasons=dict(totals), publications=0)


if __name__ == '__main__':
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, 'w') as sink, redirect_stdout(sink), redirect_stderr(sink):
            result = measure()
    except (Exception, SystemExit):
        raise SystemExit('Replacement diagnosis unavailable') from None
    print(json.dumps(result, sort_keys=True))
