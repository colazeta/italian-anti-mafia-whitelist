"""Read-only Brescia comparison. No row transfer, identity inference or promotion."""
import json
from hashlib import sha256

from white_list_archive.publishing import edition_manifest as versions, presences
from white_list_archive.publishing.edition_projections import read_exports


def _replace(rows, trial):
    replacements = {}
    for source in trial['config']['sources']:
        key = source['source_key']
        change = trial['changes'][key]
        row = {k: source[k] for k in presences.FIELDS[:-1]}
        row.update(presences=source['expected_source_rows'], **presences._provenance(source))
        if (row['sha256'] != change['sha256'] or row['presences'] != change['count']
                or row['reference_date'] != change['reference_date']):
            raise ValueError('Unbound replacement')
        replacements[key] = row
    if len(replacements) != 2 or set(replacements) != set(trial['changes']):
        raise ValueError('Incomplete replacement')
    return [replacements.get(row['source_key'], row) for row in rows]


def _controls(before, after, keys, expected):
    def index(rows):
        return {r['source_key']: r for r in rows}

    left, right = index(before), index(after)
    if (len(left) != len(before) or len(right) != len(after) or left.keys() != right.keys()
            or len(left) != expected + len(keys)
            or {k for k in left if left[k] != right[k]} != keys):
        raise ValueError('Control series drift')
    return len(left) - len(keys)


def compare(folder, receipt):
    def read(path):
        return json.loads((folder / path).read_bytes())

    previous, successor = versions.BRESCIA_15, versions.BRESCIA_22
    old = read('archive_trials/' + previous.stem + '.json')
    new = read('archive_trials/' + successor.stem + '.json')
    selected = presences.exports(folder)
    summary = versions.compare_pair(versions.V1, selected['presenze.json'], previous, old,
                                    successor, new, receipt)
    national = read_exports(selected)
    manifest = read('public_snapshot.json')
    config = read('multi_prefecture_pilot.json')
    if (presences.fingerprint(manifest) != new['trial']['baseline_manifest_sha256']
            or presences._trial_baseline(manifest, config) != old['trial']['baseline_manifest_sha256']
            or presences.fingerprint(config) != presences._SOURCE_CONFIG):
        raise ValueError('Unverified common base')

    # Compare both substitutions on the same historical configuration first.
    # The wider register also includes other reviewed editions and partial sources.
    keys = set(new['changes'])
    sources = config['sources']
    controls = _controls(_replace(sources, old), _replace(sources, new), keys, 140)
    rows = _replace(national['series'], new)
    trial = dict(national, series=rows, total=sum(row['presences'] for row in rows),
                 latest=max(row['reference_date'] for row in rows if row['date_basis'] == 'source_reference'))
    presences._check_selection(trial)
    files = presences.render(trial)
    checked = read_exports(files)
    if checked != trial or checked['total'] != summary['simulated_total']:
        raise ValueError('National simulation mismatch')
    unchanged = _controls(national['series'], checked['series'], keys, 186)
    return dict(summary, historical_controls=controls, extended_controls=unchanged,
                simulated_sha256={name: sha256(raw).hexdigest() for name, raw in files.items()})
