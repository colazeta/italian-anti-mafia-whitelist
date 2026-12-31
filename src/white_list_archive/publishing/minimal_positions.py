"""Lossless multiplicities for the permitted, unlinkable view of residual positions."""
from collections import Counter, defaultdict
import json
from pathlib import Path

from . import presences


SAFE = {'listed', 'pending', 'renewal_update_in_progress', 'renewal_requested'}


def minimise(counts, corporate, total):
    remaining = Counter(counts)
    remaining.subtract(row['status'] for row in corporate)
    if sum(counts.values()) != total or any(n < 0 for n in remaining.values()):
        raise ValueError('Impossible corporate subtraction')
    remaining = +remaining
    # Do not publish even the larger cells when subtraction could disclose
    # a rare status. The series total and corporate total are already public.
    if remaining and (min(remaining.values()) < 10 or remaining.keys() - SAFE):
        return {'withheld': sum(remaining.values())}
    return dict(remaining)


def render(folder, archive, companies):
    folder = Path(folder)
    national = json.loads(presences.exports(folder, archive)['presenze.json'])
    return render_selected(folder, archive, companies, national)


def render_selected(folder, archive, companies, national):
    """Reuse the checked export from the same company build."""
    statuses = defaultdict(Counter)
    from .structural_rows import excluded
    for row in json.loads(archive)['records']:
        if excluded(row):
            continue
        statuses[row['source_key']][row['source_status']] += 1
    for stem in presences.SELECTION:
        trial = json.loads((folder/'archive_trials'/(stem+'.json')).read_bytes())
        if presences.fingerprint(trial) != presences.SELECTION[stem]:
            raise ValueError('Unbound source statuses')
        for key, update in trial['changes'].items():
            statuses[key] = Counter(update['statuses'])
    return partition(national, companies, statuses)


def partition(national, companies, statuses):
    by_key = {s['key']: s for s in companies['series']}
    result = {}
    public = 0
    for row in national['series']:
        key = row['source_key']
        if row.get('coverage') == 'documentary_only':
            from .documentary_depth import source_cells
            group = by_key.get(key)
            result[key] = dict(date=row["reference_date"], cells=source_cells(row, group))
            public += len(group["rows"]) if group else 0
            continue
        info = by_key[key]
        partial = row.get('coverage') == 'corporate_only'
        if partial and len(info['rows']) != row['presences']:
            raise ValueError('Partial corporate readback changed')
        if any(info[k] != row[f] for k, f in (
                ('date','reference_date'),('population','population_scope'),
                ('register','register_key'),('authority','authority_key'))):
            raise ValueError('Corporate and national selection out of sync')
        public += len(info['rows'])
        if partial:
            result[key] = dict(date=info['date'], cells={})
            continue
        if info['total'] != row['presences']:
            raise ValueError('Full series size changed')
        result[key] = dict(date=info['date'], cells=minimise(statuses[key], info['rows'], info['total']))
    residual = sum(sum(item['cells'].values()) for item in result.values())
    if public + residual != national['total']:
        raise ValueError('National partition mismatch')
    return presences.encode(dict(schema_version=1, corporate=public, minimal=residual, series=result))
