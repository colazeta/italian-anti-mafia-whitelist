"""Directory-only publication can reuse the same verified national projection."""
import json
from pathlib import Path
import shutil

import pytest

from white_list_archive.publishing import presences


PUBLICATION = Path(__file__).resolve().parents[1] / 'data/publication'


def _candidate(tmp_path):
    folder = tmp_path / 'data/publication'
    (folder / 'archive_trials').mkdir(parents=True)
    for name in (*presences.SELECTION, *presences.PARTIAL):
        trial = Path('archive_trials') / (name + '.json')
        shutil.copyfile(PUBLICATION / trial, folder / trial)
    for name in presences.PARTIAL:
        path = Path('docs/publication/societa/editions') / (name + '.json')
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PUBLICATION.parents[1] / path, tmp_path / path)
    shutil.copyfile(PUBLICATION / 'multi_prefecture_pilot.json', folder / 'multi_prefecture_pilot.json')
    manifest = json.loads((PUBLICATION / 'public_snapshot.json').read_bytes())
    # The protected run determines the tag and the JSON generation timestamp.
    manifest['release_tag'] = 'public-data-123456789-1'
    manifest['files']['prefectures.json'] = {'sha256': 'b' * 64, 'bytes': 63200}
    manifest['files']['prefectures.csv'] = {
        'sha256': 'ed54354a00fa771bb69807c8a5039ca418401f90415d885aa3ad3fac695c2fa9',
        'bytes': 25169,
    }
    (folder / 'public_snapshot.json').write_text(json.dumps(manifest))
    return folder


def test_directory_only_handoff_preserves_both_exports(tmp_path):
    candidate = _candidate(tmp_path)
    assert presences.exports(candidate) == presences.exports(PUBLICATION)


@pytest.mark.parametrize('change', [
    'registry.json', 'registry.csv', 'history.json', 'prefectures.csv', 'config', 'trial',
])
def test_unrelated_data_cannot_inherit_directory_approval(tmp_path, change):
    folder = _candidate(tmp_path)
    if change == 'config':
        path = folder / 'multi_prefecture_pilot.json'
    elif change == 'trial':
        path = folder / 'archive_trials' / (next(iter(presences.SELECTION)) + '.json')
    else:
        path = folder / 'public_snapshot.json'
    payload = json.loads(path.read_bytes())
    if change in ('config', 'trial'):
        payload['unreviewed'] = True
    else:
        payload['files'][change]['sha256'] = '0' * 64
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match='Unverified trial or baseline'):
        presences.exports(folder)
