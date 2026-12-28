"""Directory-only publication can reuse the same verified national projection."""
import json
from pathlib import Path
import shutil

import pytest

from white_list_archive.publishing import presences


PUBLICATION = Path(__file__).resolve().parents[1] / 'data/publication'


@pytest.fixture(params=[
    {'bytes': 25169, 'sha256': 'ed54354a00fa771bb69807c8a5039ca418401f90415d885aa3ad3fac695c2fa9'},
    {'bytes': 25374, 'sha256': '8c529f1bca565b10d838ca0c671875fb2bb9a3d0f4d9c4167455d36bb6f541e9'},
    {'bytes': 25479, 'sha256': '4ded6e41b5bb177c58d4ec8d6bd3122329017c3f2f74d9502d569e42db160189'},
    {'bytes': 25701, 'sha256': 'cccddbab23df9ec936b2d2396818c6d4e4e847f14644901a6c4a5b1f09fa372d'},
], ids=['massa-carrara', 'livorno-pavia', 'terni', 'mantova-monza'])
def directory_candidate(tmp_path, request):
    folder = tmp_path / 'data/publication'
    (folder / 'archive_trials').mkdir(parents=True)
    for name in (*presences.SELECTION, *presences.PARTIAL):
        trial = Path('archive_trials') / (name + '.json')
        shutil.copyfile(PUBLICATION / trial, folder / trial)
    proof = Path('documentary/venezia-2026-12-18.json')
    (folder / proof).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PUBLICATION / proof, folder / proof)
    vibo = Path('documentary/vibo-listed-2026-12-28.json')
    shutil.copyfile(PUBLICATION / vibo, folder / vibo)
    vicenza = Path('documentary/vicenza-2026-12-28.json')
    shutil.copyfile(PUBLICATION / vicenza, folder / vicenza)
    spezia = Path('documentary/la-spezia-2026-12-26.json')
    shutil.copyfile(PUBLICATION / spezia, folder / spezia)
    for name in presences.PARTIAL:
        path = Path('docs/publication/societa/editions') / (name + '.json')
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PUBLICATION.parents[1] / path, tmp_path / path)
    shutil.copyfile(PUBLICATION / 'multi_prefecture_pilot.json', folder / 'multi_prefecture_pilot.json')
    manifest = json.loads((PUBLICATION / 'public_snapshot.json').read_bytes())
    # The protected run determines the tag and the JSON generation timestamp.
    manifest['release_tag'] = 'public-data-123456789-1'
    manifest['files']['prefectures.json'] = {'sha256': 'b' * 64, 'bytes': 63200}
    manifest['files']['prefectures.csv'] = request.param
    (folder / 'public_snapshot.json').write_text(json.dumps(manifest))
    return folder


def test_directory_only_handoff_preserves_both_exports(directory_candidate):
    assert presences.exports(directory_candidate) == presences.exports(PUBLICATION)


@pytest.mark.parametrize('change', [
    'registry.json', 'registry.csv', 'history.json', 'prefectures.csv', 'length', 'config', 'trial',
])
def test_unrelated_data_cannot_inherit_directory_approval(directory_candidate, change):
    folder = directory_candidate
    if change == 'config':
        path = folder / 'multi_prefecture_pilot.json'
    elif change == 'trial':
        path = folder / 'archive_trials' / (next(iter(presences.SELECTION)) + '.json')
    else:
        path = folder / 'public_snapshot.json'
    payload = json.loads(path.read_bytes())
    if change in ('config', 'trial'):
        payload['unreviewed'] = True
    elif change == 'length':
        payload['files']['prefectures.csv']['bytes'] += 1
    else:
        payload['files'][change]['sha256'] = '0' * 64
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match='Unverified trial or baseline'):
        presences.exports(folder)


def test_directory_handoff_rejects_changed_documentary_proof(directory_candidate):
    proof = directory_candidate/'documentary/venezia-2026-12-18.json'
    data = json.loads(proof.read_bytes())
    data['roles']['listed']['partition']['calendar'] += 1
    proof.write_text(json.dumps(data))
    with pytest.raises(ValueError, match='Unbound Venezia documentary proof'):
        presences.exports(directory_candidate)

def test_directory_handoff_rejects_changed_vibo_proof(directory_candidate):
    proof = directory_candidate/'documentary/vibo-listed-2026-12-28.json'
    data = json.loads(proof.read_bytes())
    data['observations'] += 1
    proof.write_text(json.dumps(data))
    with pytest.raises(ValueError, match='Unbound Vibo documentary proof'):
        presences.exports(directory_candidate)


def test_directory_handoff_rejects_changed_vicenza_proof(directory_candidate):
    proof = directory_candidate/'documentary/vicenza-2026-12-28.json'
    data = json.loads(proof.read_bytes())
    data['roles']['applicant']['observations'] += 1
    proof.write_text(json.dumps(data))
    with pytest.raises(ValueError, match='Unbound Vicenza documentary proof'):
        presences.exports(directory_candidate)

def test_directory_handoff_rejects_changed_la_spezia_proof(directory_candidate):
    proof = directory_candidate/'documentary/la-spezia-2026-12-26.json'
    data = json.loads(proof.read_bytes())
    data['roles']['listed']['observations'] += 1
    proof.write_text(json.dumps(data))
    with pytest.raises(ValueError, match='Unbound La Spezia documentary proof'):
        presences.exports(directory_candidate)
