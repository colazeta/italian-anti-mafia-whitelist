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
    assert result['registry_publications_attributed'] == 0 and result['privacy_note_verified'] and result['rights_contact_verified']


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

@pytest.mark.parametrize('before,after', [
    (b'mailto:' + audit.INBOX, b'mailto:invalid@example.test'),
    (b'>' + audit.INBOX + b'</a>', b'>invalid@example.test</a>'),
    (b'mailto:' + audit.INBOX, b'mailto:' + audit.INBOX + b'?body=record'),
    (b'id="privacy-controller"', b''),
    (b'id="privacy-objection"', b''),
    (audit.GUIDANCE, b'#'),
    (b'id="privacy-contact"', b'id="privacy-contact" id="privacy-contact"'),
])
def test_rights_notice_cannot_lose_contact_or_prefill_personal_details(before, after):
    files = shell()
    changed = files['index.html'].replace(before,after)
    with pytest.raises(ValueError,match='privacy'):
        audit.validate({**files,'index.html':changed})


def test_rights_links_do_not_carry_record_parameters():
    files = shell()
    for element in (b'detail-rights', b'registry-reuse'):
        before = b'id="' + element + b'" href="#privacy"'
        with pytest.raises(ValueError,match='privacy'):
            audit.validate({**files, 'app.js':files['app.js'].replace(before,b'href="#privacy?record=123"')})


def test_historical_assessments_link_to_current_contact_without_rewriting_proof():
    root = audit.ROOT / 'docs/publication'
    hub = (root / 'valutazione-riuso.md').read_text(encoding='utf-8')
    assert audit.PAGES_URL + '#privacy' in hub
    assert '(criteri-riuso.md)' in hub and (root / 'criteri-riuso.md').is_file()
    sheets = list((root / 'riuso').glob('*/scheda.md'))
    assert sheets
    for sheet in sheets:
        data = sheet.read_bytes()
        assert b'/docs/publication/valutazione-riuso.md)' in data
        assert audit.INBOX not in data
