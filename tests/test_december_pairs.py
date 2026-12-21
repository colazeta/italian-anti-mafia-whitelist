from types import SimpleNamespace
import pytest
from white_list_archive.parsers import december_pairs as reader


def test_carry_requires_exact_page_and_field_mask():
    prior = ['X', 'Y', 'CF', 'I', 'date', 'expiry']
    tail = ['', '', 'example', '', '', '']
    assert reader.carry(prior,20,tail)[2] == 'CF example'
    for page in [19,21,27]:
        with pytest.raises(ValueError):
            reader.carry(prior,page,tail)
    with pytest.raises(ValueError):
        reader.carry(prior,20,['name', *tail[1:]])


def test_opening_uses_alternating_page_geometry():
    page = SimpleNamespace(height=500, extract_words=lambda: [
        dict(x0=265,x1=275,top=46,text='test')])
    assert reader.opening(page,2,False,[])[0]=='test'
    assert reader.opening(page,3,False,[])[1]=='test'


def test_changed_bytes_never_reuse_the_page_rules():
    for key, (day, _, sha, *_) in reader.PINS.items():
        owner, suffix = key.split('-')
        cfg = dict(source_key=key, reference_date=day, sha256=sha, authority_key=owner,
                   parser=key.replace('-', '_'), register_key=owner+'-ordinary',
                   population_scope='listed' if suffix=='listed' else 'applicant')
        with pytest.raises(ValueError):
            reader.require_binding(cfg,b'different')
