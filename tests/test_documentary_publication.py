import pytest
from test_reviewed_publication_isolation import script

audit = script('verify_documentary_publication')


def shell():
    return {key: (audit.ROOT/'public-site'/key).read_bytes() for key in audit.SHELL}


def test_only_verified_documentary_edition_has_a_stable_identity():
    files = shell()
    seen = []
    def fetch(url, limit):
        assert url.startswith(audit.PAGES_URL)
        name = url.split('?')[0].split('/')[-1]
        seen.append(name)
        return b'old' if len(seen) == 1 else files[name]
    result = audit.confirm(audit.PAGES_URL, files, fetch=fetch, sleep=lambda n: None)
    assert seen == [audit.SHELL[0], *audit.SHELL]
    assert result['documentary_comparison_verified'] == audit.validate(files)
    assert result['registry_publications_attributed'] == 0 and result['privacy_note_verified']


def test_stale_assets_and_unreviewed_fields_block_confirmation():
    files = shell()
    with pytest.raises(ValueError, match='origin'):
        audit.confirm('https://example.org/', files)
    with pytest.raises(ValueError, match='integrity'):
        audit.confirm(audit.PAGES_URL, files, fetch=lambda *a: b'stale', sleep=lambda n: None)
    for extra in [b'"unknown":1,', b'"listed":223,']:
        with pytest.raises(ValueError, match='comparison'):
            audit.validate({**files, 'robots.js': files['robots.js'].replace(b'"listed":223', extra+b'"listed":223')})
    with pytest.raises(ValueError, match='privacy'):
        audit.validate({**files, 'index.html': b''})
