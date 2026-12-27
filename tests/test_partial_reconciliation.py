import pytest
from white_list_archive.acquisition.partial_reconciliation import dates, document_only, reconcile


def test_partial_is_not_authorisation():
    args = dict(slots=6, parsed=3, excluded=2, pages=3,
                flags={'unclassified_text': 1, 'unclassified_page': 1},
                exceptions=[(1, 2, 'unclassified_text'), (3, 0, 'unclassified_page')],
                chronology={'edition': '2026-12-18'})
    result = reconcile(**args)
    assert result['quarantined_rows'] == result['quarantined_pages'] == 1
    assert result['register'] == result['companies'] == 'hold'
    assert not result['distribution']
    for change in (dict(slots=7), dict(flags={'section_order': 1}),
                   dict(exceptions=args['exceptions'] * 2), dict(pages=2),
                   dict(parsed=True), dict(exceptions=[])):
        with pytest.raises(ValueError):
            reconcile(**{**args, **change})


def test_observation_is_not_edition():
    assert dates(first_observed='2026-12-21')['edition_date'] is None
    with pytest.raises(ValueError):
        dates(first_observed='2026-12-21', last_verified='2026-12-20')


def test_document_only():
    rows = [dict(section='i', attachment_sha256='a', geometry=dict(
        state='geometry_only', pages=3, pages_with_tables=2, physical_table_row_slots=8))]
    pins = [('i', 'a')]
    out = document_only(rows, pins)
    assert out['aggregate'] == 'document_only' and not out['distribution']
    assert 'parsed' not in out
    for bad in ([], [('ii', 'a')], [('i', 'b')], pins * 2):
        with pytest.raises(ValueError):
            document_only(rows, bad)
    rows[0]['geometry']['state'] = 'unverified'
    with pytest.raises(ValueError):
        document_only(rows, pins)
