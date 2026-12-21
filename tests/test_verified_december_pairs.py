import json
from pathlib import Path

import pytest

from white_list_archive.parsers import december_pairs, verified_december_pairs


@pytest.mark.parametrize('stem', ['cagliari-2026-12-13', 'lucca-2026-12-15'])
def test_frozen_originals(tmp_path, stem):
    trial = json.loads((Path('data/publication/archive_trials') / (stem + '.json')).read_text())
    path = tmp_path / 'other.pdf'
    path.write_bytes(b'changed')
    for cfg in trial['config']['sources']:
        key = cfg['source_key']
        assert december_pairs.PINS[key][2] == cfg['sha256']
        with pytest.raises(ValueError, match='Wrong source role'):
            verified_december_pairs.parse(path, cfg, key + '-other')
        with pytest.raises(ValueError, match='Unbound PDF profile'):
            verified_december_pairs.parse(path, cfg, key)
