import json
from pathlib import Path
import pytest
from white_list_archive.parsers import brindisi_tables as reader, brindisi_december as pinned
from white_list_archive.publishing.frozen_release import configuration_sha256


def test_december_request_and_role_boundaries(tmp_path):
    trial = json.loads(Path('data/publication/archive_trials/brindisi-2026-12-18.json').read_bytes())
    assert configuration_sha256(trial) == 'd0755f8ab2aa98ee39c9837401c4913c28dd3ca9cf9ee432828e1b09a5628a04'
    source = tmp_path / 'different.pdf'
    source.write_bytes(b'%PDF-other')
    for cfg in trial['config']['sources']:
        assert pinned.PINS[cfg['source_key']][2] == cfg['sha256']
        with pytest.raises(ValueError, match='Unbound PDF'):
            reader.PARSERS[cfg['parser']](source, cfg)
        with pytest.raises(ValueError, match='Unexpected role'):
            reader.PARSERS[cfg['parser']](source, dict(cfg, source_key='other'))
