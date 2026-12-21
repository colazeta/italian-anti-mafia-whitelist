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
    'biella-2026-12-14': 'ddc1f895a89b949a6a490713150300e9eb086e331d1279033a38910f60547c5b',
    'como-2026-12-15': '8d3ee6fa42d8eb9d1539308a41c5cb3a3b65d890a2a66d2ebd44d42696933197',
    'taranto-2026-12-18-rcb6684e66ff7aa35': '0505fcb1ead73199b12a07f98a949a225b0325097fc520c206cecba97a5cda8b',
    'potenza-2026-12-20': '96bf18534c1025858fd3257c18a50a01eba9d000d935b9b704326d45d55f096e',
    'brescia-2026-12-15': '13be4ef7582a946fce68d1d665853e18c7a42122bd0b41005c0e1e36a6746629',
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
    # Only the directory changed between these two releases. The complete
    # historical registry and all seven input series have identical bytes.
    prior = 'cb82e24c9785df4a8974ae8fb477084f48dc8c7d9a20173236d47af18550a150'
    rebased = {'biella-2026-12-14', 'como-2026-12-15', 'taranto-2026-12-18-rcb6684e66ff7aa35'}
    active = 'ed46578abb6ca1a44d2820013d0010535646ec1a83594aaef2d7d94f8b3373f0'
    for stem, trial in trials.items():
        expected = prior if stem in rebased and baseline == active else baseline
        if fingerprint(trial) != SELECTION[stem] or trial['trial']['baseline_manifest_sha256'] != expected:
            raise ValueError('Unverified trial or baseline')
        pair = trial['config']['sources']
        roles = sorted(s['population_scope'] for s in pair)
        if roles not in (['applicant', 'listed'], ['listed_and_applicant']):
            raise ValueError('Incomplete pair')
        totals = Counter()
        for s in pair:
            key = s['source_key']
            old = current[key]
            change = trial['changes'][key]
            if (key in updated or s['reference_date'] <= old['reference_date']
                    or any(old[k] != s[k] for k in ('authority_key', 'population_scope', 'register_key'))
                    or change['count'] != s['expected_source_rows']
                    or sum(change['statuses'].values()) != change['count']
                    or min(change['statuses'].values()) < 0
                    or (min(change['statuses'].values()) < 10 and stem != 'biella-2026-12-14')):
                raise ValueError('Conflicting or unsafe replacement')
            current[key] = s
            updated.add(key)
            totals.update(change['statuses'])
        if min(totals.values()) < 10:
            raise ValueError("Unsafe authority total")
    rows = []
    for key, s in sorted(current.items()):
        row = {k: s[k] for k in FIELDS[:-1]}
        if any(not v or v.lstrip().startswith(('=', '+', '-', '@')) for v in row.values()):
            raise ValueError('Unsafe series metadata')
        rows.append(dict(row, presences=s['expected_source_rows']))
    editions = [r['reference_date'] for r in rows if r['source_key'] != 'potenza-combined']
    return dict(schema_version=1, series=rows, authorities=len({r['authority_key'] for r in rows}),
                total=sum(r['presences'] for r in rows), latest=max(editions))


# Only independently released corporate rows. No quarantine counts as presence.
PARTIAL = {
    'oristano-2026-12-09': ('7d785c4cbb05c4bf203d95b364376688c8377105869955116bccfb744343fc6e',
        {"oristano-applicants":8,"oristano-listed":117}),
    'savona-2026-12-18': ('626133ef2d1a5c2eb2d9846b40d8465e8edb3891e66e1aefd4d5e28b367b5741',
        {"savona-applicants":0,"savona-listed":135}),
    'venezia-2026-12-18': ('ac2d63c759fa04a0f281d5f40a915d7ea00d12476b2c6fefe174a562f0255830',
        {"venezia-applicants":166,"venezia-listed":496}),
}


def add_partial(data, folder):
    occupied = {r['authority_key'] for r in data['series']}
    for stem, (sha, counts) in PARTIAL.items():
        trial = json.loads((folder/'archive_trials'/(stem+'.json')).read_bytes())
        pin = json.loads((folder.parent.parent/'docs/publication/societa/editions'/(stem+'.json')).read_bytes())
        authority = stem.split('-2026-')[0]
        sources = trial['config']['sources']
        if (fingerprint(trial) != sha or pin['trial_sha256'] != sha
                or pin['decision'] != 'company_index_only' or authority in occupied
                or trial['trial']['expansion_authorities'] != [authority]
                or sorted(s['population_scope'] for s in sources) != ['applicant','listed']
                or set(counts) != {s['source_key'] for s in sources} or sum(counts.values()) <= 0):
            raise ValueError('Unverified partial coverage')
        for s in sources:
            key = s['source_key']
            n = counts[key]
            if (s['authority_key'] != authority or type(n) is not int
                    or not 0 <= n <= trial['changes'][key]['count']):
                raise ValueError('Unsafe partial population')
            row = {k:s[k] for k in FIELDS[:-1]}
            data['series'].append(dict(row, presences=n, coverage='corporate_only'))
            data['total'] += n
        occupied.add(authority)
    data['series'].sort(key=lambda s:s['source_key'])
    data['authorities'] = len(occupied)
    data['partial_authorities'] = len(PARTIAL)
    data['latest'] = max(data['latest'], *(r['reference_date'] for r in data['series'] if r.get('coverage')))
    return data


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
    from .observations import append_observations
    return render(append_observations(add_partial(data, folder)))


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
    writer = csv.DictWriter(out, fieldnames=(*FIELDS, "coverage", "date_basis", "source_url", "sha256"))
    writer.writeheader()
    writer.writerows({'coverage': 'national', **r} for r in data['series'])
    return dict(zip(FILES, (encode(data), out.getvalue().encode())))
