"""National presence register. A series total represents all its observations.
Never export identifiers, document positions, dates of individual events or text.
"""
from collections import Counter
import csv
from datetime import date
import hashlib
import io
import json
from pathlib import Path
import re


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

# These selected reference dates document a capture/check only. Keep the
# exceptions edition-specific: a successor may carry an explicit date.
# Evidence: last_source_update_basis in the pilot or the pinned trial.
OBSERVED = {
    'aosta-listed': '2026-09-17', 'aosta-applicants': '2026-09-17',
    'arezzo-listed': '2026-09-10', 'arezzo-applicants': '2026-09-10',
    'cremona-combined': '2026-09-18',
    'crotone-listed': '2026-09-11', 'crotone-applicants': '2026-09-11',
    'ferrara-provincial-listed': '2026-09-20', 'ferrara-provincial-applicants': '2026-09-20',
    'ferrara-reconstruction-listed': '2026-09-20',
    'gorizia-listed': '2026-09-13', 'gorizia-applicants': '2026-09-13',
    'grosseto-listed': '2026-09-19', 'grosseto-applicants': '2026-09-19',
    'lodi-listed': '2026-09-27', 'lodi-applicants': '2026-09-21',
    'milano-combined': '2026-09-21',
    'piacenza-listed': '2026-09-21', 'piacenza-applicants': '2026-09-21',
    'potenza-combined': '2026-12-20',
}


def _digest(value):
    if not isinstance(value, str) or not re.fullmatch('[a-f0-9]{64}', value):
        raise ValueError('Invalid source digest')
    return value


def _provenance(source):
    """Only public landing pages and the actual approval key, never parser notes."""
    mode = source.get('approval_mode', 'raw_sha256')
    if mode == 'semantic_sha256':
        basis, digest = 'semantic', source.get('semantic_sha256')
    elif mode == 'raw_sha256' and 'resources' in source:
        members = source['resources']
        if not members:
            raise ValueError('Empty source bundle')
        # Same ordered member contract as public_national_registry._bundle_digest.
        payload = ''.join(_digest(members[k]['sha256']) for k in sorted(members))
        basis, digest = 'bundle', hashlib.sha256(payload.encode('ascii')).hexdigest()
        if source['sha256'] != 'bundle:' + digest:
            raise ValueError('Source bundle mismatch')
    elif mode == 'raw_sha256':
        basis, digest = 'raw', source.get('sha256')
    else:
        raise ValueError('Unknown approval mode')
    observed = (OBSERVED.get(source['source_key']) == source['reference_date']
                or source.get('last_source_update_basis') ==
                'First recorded acquisition of the exact document. Official edition date unknown.')
    return dict(source_url=source['source_page_url'], sha256=_digest(digest), digest_basis=basis,
                date_basis='observation' if observed else 'source_reference')


# Original section decisions used only by the first-observation replay.
# The national export accepts the reviewed replacements as one unit.
_LINKED_GROUPS = {
    'salerno': ('listed', 215, 'raw',
                '000b4155ad1c636c997e870a0e9c339f41964ffc1c47468467db16eabef695b1'),
    'sondrio': ('applicant', 27, 'raw',
                'ffe38a0973a4a2842a9cdd1d625d197cb76e65bbd74f7a23cb3afdb7784a9325'),
    'varese': ('listed', 79, 'semantic',
                '48de2eebe40eaf0611e12b24b549fbd49d1751e3c0e91ee07092273b9559bf6a'),
}


def _check_selection(data):
    """Reconcile the disjoint projections before writing either serialization."""
    rows = data['series']
    if len({s['source_key'] for s in rows}) != len(rows):
        raise ValueError('Duplicate national series')
    from . import documentary_depth
    documentary_depth.validate(rows)
    for row in rows:
        if type(row['presences']) is not int or row['presences'] < 0:
            raise ValueError('Invalid series count')
        if date.fromisoformat(row['reference_date']).isoformat() != row['reference_date']:
            raise ValueError('Non-ISO source date')
        _digest(row['sha256'])
        authority = row['authority_key']
        if not re.fullmatch('[a-z0-9-]+', authority):
            raise ValueError('Invalid authority key')
        if authority in documentary_depth.DECISIONS or authority in {"savona", "oristano", "venezia"}:
            continue  # Entire grouping, including source URLs, already checked.
        if authority == 'la-spezia' and row.get('coverage') == 'documentary_only':
            # This observation is the HTML document itself. No wildcard HTML
            # route or mutable official-page identity applies to later versions.
            if row != dict(
                authority_key='la-spezia', authority_name='Prefettura della Spezia',
                register_key='la-spezia-white-list', source_key='la-spezia-observed-20261226',
                population_scope='applicant', reference_date='2026-12-26',
                presences=13, coverage='documentary_only', date_basis='observation',
                source_url=('https://prefettura.interno.gov.it/it/prefetture/spezia/'
                            'elenco-ditte-hanno-richiesto-iscrizione-alla-white-list'),
                sha256='c1b8b81d88f283e74ddde34735a4753938aff464d9de40afb98472f1baa07bb7',
                digest_basis='raw',
            ):
                raise ValueError('Unreviewed La Spezia HTML observation')
            continue
        if row.get('coverage') == 'documentary_only':
            prefix = 'https://prefettura.interno.gov.it/sites/default/files/'
        elif authority == 'aosta':
            prefix = 'https://www.regione.vda.it/prefettura/Antimafia/white_list/'
        else:
            slug = {'bolzano-bozen': 'bolzano', 'pesaro-e-urbino': 'pesaro-urbino'}.get(authority, authority)
            prefix = f'https://prefettura.interno.gov.it/it/prefetture/{slug}/'
        url = row['source_url']
        if (not url.startswith(prefix) or '..' in url or
                not re.fullmatch('[A-Za-z0-9._/-]+', url[len(prefix):])):
            raise ValueError('Unexpected public source URL')
    if (sum(s['presences'] for s in rows) != data['total']
            or len({s['authority_key'] for s in rows}) != data['authorities']
            or len({s['authority_key'] for s in rows if s.get('coverage', 'national') != 'national'})
            != data['partial_authorities']):
        raise ValueError('National totals mismatch')


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def fingerprint(value):
    return hashlib.sha256(encode(value)).hexdigest()


# Only the tag and prefectures files change on these directory releases.
# Their CSV is deterministic. Their JSON also carries the build time.
_TRIAL_BASE = 'ed46578abb6ca1a44d2820013d0010535646ec1a83594aaef2d7d94f8b3373f0'
_DIRECTORY_CSVS = (
    {'bytes': 25169, 'sha256': 'ed54354a00fa771bb69807c8a5039ca418401f90415d885aa3ad3fac695c2fa9'},  # Massa-Carrara
    {'bytes': 25374, 'sha256': '8c529f1bca565b10d838ca0c671875fb2bb9a3d0f4d9c4167455d36bb6f541e9'},  # Livorno and Pavia
    {'bytes': 25479, 'sha256': '4ded6e41b5bb177c58d4ec8d6bd3122329017c3f2f74d9502d569e42db160189'},  # Terni
    {'bytes': 25701, 'sha256': 'cccddbab23df9ec936b2d2396818c6d4e4e847f14644901a6c4a5b1f09fa372d'},  # Mantova and Monza e della Brianza
)
_HISTORICAL_FILES = '2f5a5fca71126797743373bd5a64a53ebfc9c384aaa394019e1fdb837cbc1f20'
_SOURCE_CONFIG = 'd36860ead30810f7b02c40653d6707c43b872fe5d6794acb9c650a73401fa282'


def _trial_baseline(manifest, config):
    """Reuse the reviewed trials only on pinned directory transitions."""
    selected = fingerprint(manifest)
    if selected == _TRIAL_BASE:
        return selected

    from .public_snapshot import validate_manifest
    validate_manifest(manifest)
    files = manifest['files']
    history = {key: files[key] for key in ('registry.csv', 'registry.json', 'history.json')}
    if (files['prefectures.csv'] in _DIRECTORY_CSVS
            and fingerprint(history) == _HISTORICAL_FILES
            and fingerprint(config) == _SOURCE_CONFIG):
        return _TRIAL_BASE
    # A different selection still requires each trial to match its own baseline.
    return selected


def project(sources, trials, baseline):
    current = {s['source_key']: s for s in sources}
    if len(current) != len(sources) or set(trials) != set(SELECTION):
        raise ValueError('Duplicate or missing series selection')
    updated = set()
    # Only the directory changed between these two releases. The complete
    # historical registry and all seven input series have identical bytes.
    prior = 'cb82e24c9785df4a8974ae8fb477084f48dc8c7d9a20173236d47af18550a150'
    rebased = {'biella-2026-12-14', 'como-2026-12-15', 'taranto-2026-12-18-rcb6684e66ff7aa35'}
    for stem, trial in trials.items():
        expected = prior if stem in rebased and baseline == _TRIAL_BASE else baseline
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
        rows.append(dict(row, presences=s['expected_source_rows'], **_provenance(s)))
    editions = [r['reference_date'] for r in rows if r['date_basis'] == 'source_reference']
    return dict(schema_version=1, series=rows, authorities=len({r['authority_key'] for r in rows}),
                total=sum(r['presences'] for r in rows), latest=max(editions, default=''))


# Only independently released corporate rows. No quarantine counts as presence.
PARTIAL = {
    'oristano-2026-12-09': ('7d785c4cbb05c4bf203d95b364376688c8377105869955116bccfb744343fc6e',
        {"oristano-applicants":8,"oristano-listed":117}),
    'savona-2026-12-23': ('fbf49f55332dce2b75af946bb163b73ab4b930b3b53dce106ba7e0af2c92f2b6',
        {"savona-applicants":0,"savona-listed":134}),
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
        if authority == "venezia":
            from .documentary_depth import venezia_proof_counts
            proof = json.loads((folder/'documentary'/(stem+'.json')).read_bytes())
            verified_venezia = venezia_proof_counts(proof, trial, pin)
        for s in sources:
            key = s['source_key']
            n = counts[key]
            if (s['authority_key'] != authority or type(n) is not int
                    or not 0 <= n <= trial['changes'][key]['count']):
                raise ValueError('Unsafe partial population')
            row = {k:s[k] for k in FIELDS[:-1]}
            if authority == "savona":
                from .documentary_depth import SAVONA_TRIAL, SAVONA_INDEX_SHA, SAVONA_COUNTS, savona_source
                document = savona_source(key)
                if (sha != SAVONA_TRIAL or pin['corporate_projection']['sha256'] != SAVONA_INDEX_SHA
                        or n != SAVONA_COUNTS[key][2] or document['presences'] != trial['changes'][key]['count']
                        or document != dict(row, presences=document['presences'], coverage='documentary_only', **_provenance(s))):
                    raise ValueError('Unbound Savona documentary count')
            elif authority == "oristano":
                from .documentary_depth import ORISTANO_TRIAL, ORISTANO_INDEX_SHA, ORISTANO_COUNTS, oristano_source
                document = oristano_source(key)
                if (sha != ORISTANO_TRIAL or pin['corporate_projection']['sha256'] != ORISTANO_INDEX_SHA
                        or n != ORISTANO_COUNTS[key][3] or trial['changes'][key]['count'] != ORISTANO_COUNTS[key][2]
                        or document != dict(row, presences=document['presences'], coverage='documentary_only', **_provenance(s))):
                    raise ValueError('Unbound Oristano documentary count')
            elif authority == "venezia":
                from .documentary_depth import VENEZIA_COUNTS, venezia_source
                document = venezia_source(key)
                if (n != VENEZIA_COUNTS[key][3] or document['presences'] != verified_venezia[key]
                        or document != dict(row, presences=document['presences'], coverage='documentary_only', **_provenance(s))):
                    raise ValueError('Unbound Venezia documentary count')
            else:
                document = dict(row, presences=n, coverage='corporate_only', **_provenance(s))
            data['series'].append(document)
            data['total'] += document['presences']
        occupied.add(authority)
    data['series'].sort(key=lambda s:s['source_key'])
    data['authorities'] = len(occupied)
    data['partial_authorities'] = len(PARTIAL)
    data['latest'] = max((r['reference_date'] for r in data['series']
                          if r['date_basis'] == 'source_reference'), default='')
    return data


def exports(folder, registry=None):
    folder = Path(folder)
    config = json.loads((folder/'multi_prefecture_pilot.json').read_bytes())
    sources = config['sources']
    manifest = json.loads((folder/'public_snapshot.json').read_bytes())
    if registry is not None:
        if hashlib.sha256(registry).hexdigest() != manifest['files']['registry.json']['sha256']:
            raise ValueError('Historical selection changed')
        counts = Counter((r['source_key'], r['reference_date']) for r in json.loads(registry)['records'])
        if counts != {(s['source_key'], s['reference_date']): s['expected_source_rows'] for s in sources}:
            raise ValueError('Historical series mismatch')
    trials = {k: json.loads((folder/'archive_trials'/(k+'.json')).read_bytes()) for k in SELECTION}
    data = project(sources, trials, _trial_baseline(manifest, config))
    from .documentary_depth import vibo_proof_counts, vicenza_proof_counts
    vibo_proof_counts(json.loads((folder/'documentary/vibo-listed-2026-12-28.json').read_bytes()))
    vicenza_proof_counts(json.loads((folder/'documentary/vicenza-2026-12-28.json').read_bytes()))
    from .observations import append_observations
    selection = append_observations(add_partial(data, folder))
    from .structural_rows import adjust_selection
    adjust_selection(selection)
    _check_selection(selection)
    return render(selection)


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
    writer = csv.DictWriter(out, fieldnames=(*FIELDS, "coverage", "date_basis", "source_url", "sha256", "digest_basis"))
    writer.writeheader()
    writer.writerows({'coverage': 'national', **r} for r in data['series'])
    return dict(zip(FILES, (encode(data), out.getvalue().encode())))
