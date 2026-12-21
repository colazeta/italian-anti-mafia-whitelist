"""National presence register. A series total represents all its observations.
Never export identifiers, document positions, dates of individual events or text.
"""
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path


SELECTION = {
    'brindisi-2026-12-18': 'd0755f8ab2aa98ee39c9837401c4913c28dd3ca9cf9ee432828e1b09a5628a04',
    'cagliari-2026-12-13': '4c05146bb905c1a92162ba0abf0f8ba11c13680b1e6254b51f31ffc926d1f9ef',
    'lucca-2026-12-15': 'b5ab85243db42cfaa91d15c4935d2f05e6840fd1524df9b0fde1746d3f180a9e',
}
FIELDS = ('authority_key', 'authority_name', 'register_key', 'source_key',
          'population_scope', 'reference_date', 'presences')
FILES = ('presenze.json', 'presenze.csv')


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def fingerprint(value):
    return hashlib.sha256(encode(value)).hexdigest()


def project(sources, trials, baseline):
    current = {s['source_key']: s for s in sources}
    if len(current) != len(sources) or set(trials) != set(SELECTION):
        raise ValueError('Duplicate or missing series selection')
    updated = set()
    for stem, trial in trials.items():
        if fingerprint(trial) != SELECTION[stem] or trial['trial']['baseline_manifest_sha256'] != baseline:
            raise ValueError('Unverified trial or baseline')
        pair = trial['config']['sources']
        if len(pair) != 2 or {s['population_scope'] for s in pair} != {'listed', 'applicant'}:
            raise ValueError('Incomplete pair')
        for s in pair:
            key = s['source_key']
            old = current[key]
            change = trial['changes'][key]
            if (key in updated or s['reference_date'] <= old['reference_date']
                    or any(old[k] != s[k] for k in ('authority_key', 'population_scope', 'register_key'))
                    or change['count'] != s['expected_source_rows']
                    or sum(change['statuses'].values()) != change['count']
                    or min(change['statuses'].values()) < 10):
                raise ValueError('Conflicting or unsafe replacement')
            current[key] = s
            updated.add(key)
    rows = []
    for key, s in sorted(current.items()):
        row = {k: s[k] for k in FIELDS[:-1]}
        if any(not v or v.lstrip().startswith(('=', '+', '-', '@')) for v in row.values()):
            raise ValueError('Unsafe series metadata')
        rows.append(dict(row, presences=s['expected_source_rows']))
    return dict(schema_version=1, series=rows, authorities=len({r['authority_key'] for r in rows}),
                total=sum(r['presences'] for r in rows), latest=max(r['reference_date'] for r in rows))


def exports(folder, registry=None):
    folder = Path(folder)
    sources = json.loads((folder/'multi_prefecture_pilot.json').read_bytes())['sources']
    manifest = json.loads((folder/'public_snapshot.json').read_bytes())
    if registry is not None:
        if hashlib.sha256(registry).hexdigest() != manifest['files']['registry.json']['sha256']:
            raise ValueError('Historical selection changed')
        counts = Counter((r['source_key'], r['reference_date']) for r in json.loads(registry)['records'])
        if counts != {(s['source_key'], s['reference_date']): s['expected_source_rows'] for s in sources}:
            raise ValueError('Historical series mismatch')
    trials = {k: json.loads((folder/'archive_trials'/(k+'.json')).read_bytes()) for k in SELECTION}
    data = project(sources, trials, fingerprint(manifest))
    return render(data)


def preview(registry):
    """For unselected candidate builds only, count exactly their own records."""
    by_key = {}
    for record in json.loads(registry)['records']:
        row = {field: record[field] for field in FIELDS[:-1]}
        key = (row['source_key'], row['reference_date'])
        group = by_key.setdefault(key, dict(row, presences=0))
        if any(group[k] != value or value.lstrip().startswith(('=', '+', '-', '@'))
               for k, value in row.items()):
            raise ValueError('Unsafe or ambiguous candidate group')
        group['presences'] += 1
    rows = [by_key[key] for key in sorted(by_key)]
    return render(dict(schema_version=1, series=rows, authorities=len({r['authority_key'] for r in rows}),
                       total=sum(r['presences'] for r in rows), latest=max(r['reference_date'] for r in rows)))


def render(data):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=FIELDS)
    writer.writeheader()
    writer.writerows(data['series'])
    return dict(zip(FILES, (encode(data), out.getvalue().encode())))


def public_positions(national, companies):
    """Match only the approved corporate subset of the selected edition."""
    from .companies import validate
    validate(companies)
    by_key = {s['key']: s for s in companies['series']}
    selected = {}
    for entry in national['series']:
        key = entry['source_key']
        series = by_key.get(key)
        if series and all(entry[k] == series[v] for k, v in (
                ('authority_key', 'authority'), ('register_key', 'register'),
                ('population_scope', 'population'), ('reference_date', 'date'),
                ('presences', 'total'))):
            selected[key] = series['rows']
    return selected


def access_report(national, companies):
    selected = public_positions(national, companies)
    counts = Counter()
    for entry in national['series']:
        counts[entry['authority_key']] += len(selected.get(entry['source_key'], ()))
    return dict(total=national['total'], public_positions=sum(counts.values()),
                matching_series=len(selected), authorities=sum(n > 0 for n in counts.values()),
                pilots={k: counts[k] for k in ('brindisi', 'cagliari', 'lucca')})
