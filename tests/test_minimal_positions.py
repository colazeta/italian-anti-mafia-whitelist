import pytest
from white_list_archive.publishing.minimal_positions import minimise


def test_disjoint_projection():
    assert minimise({'listed': 18}, [{'status': 'listed'}]*8, 18) == {'listed': 10}
    assert minimise({'listed': 8}, [{'status': 'listed'}]*8, 8) == {}
    with pytest.raises(ValueError):
        minimise({'listed': 10}, [{'status': 'pending'}], 10)


def test_complementary_suppression():
    assert minimise({'listed': 50, 'pending': 11}, [{'status': 'pending'}]*2, 61) == {'withheld': 59}
    assert minimise({'unknown': 18}, [], 18) == {'withheld': 18}


def test_exact_dated_savona_partial_corporate_and_documentary_total():
    from white_list_archive.publishing.documentary_depth import savona_source, source_cells
    def group(src, rows):
        return dict(key=src['source_key'], authority=src['authority_key'], register=src['register_key'],
                    population=src['population_scope'], date=src['reference_date'], url=src['source_url'],
                    total=src['presences'], rows=rows)
    listed=savona_source('savona-listed')
    rows=[dict(status='listed')]*134
    assert source_cells(listed,group(listed,rows)) == {'withheld':303}
    # Global identity conflicts lower only the individual subset.
    assert source_cells(listed,group(listed,rows[:-1])) == {'withheld':304}
    # Deliberately empty PR preview includes no names, but counts the source observations.
    assert source_cells(listed,group(listed,[])) == {'withheld':437}
    applicant=savona_source('savona-applicants')
    assert source_cells(applicant,group(applicant,[])) == {'documented_request':29}
    for wrong in (group(listed,rows+[dict(status='listed')]), group(listed,[dict(status='pending')]),
                  dict(group(listed,rows),date='2026-12-18'), None):
        with pytest.raises(ValueError):
            source_cells(listed,wrong)
    with pytest.raises(ValueError):
        source_cells(dict(listed,sha256='a'*64),group(listed,rows))
    with pytest.raises(ValueError):
        source_cells(applicant,group(applicant,[dict(status='listed')]))



def test_exact_oristano_excludes_unheaded_rows_and_preserves_approved_subset():
    from white_list_archive.publishing.documentary_depth import oristano_source, source_cells
    def group(src, total, rows):
        return dict(key=src['source_key'], authority=src['authority_key'], register=src['register_key'],
                    population=src['population_scope'], date=src['reference_date'], url=src['source_url'],
                    total=total, rows=rows)
    listed = oristano_source('oristano-listed')
    applicant = oristano_source('oristano-applicants')
    rows = [dict(status='listed')]*117
    assert source_cells(listed, group(listed, 353, rows)) == {'withheld':166}
    assert source_cells(listed, group(listed, 353, rows[:-1])) == {'withheld':167}
    assert source_cells(applicant, group(applicant, 19, [dict(status='pending')]*8)) == {'documented_request':11}
    for wrong in (group(listed, 283, rows), group(listed, 353, rows+[dict(status='listed')]),
                  group(listed, 353, [dict(status='pending')]), None):
        with pytest.raises(ValueError):
            source_cells(listed, wrong)
    for bad in (dict(listed, presences=353), dict(listed, sha256='a'*64), dict(listed, reference_date='2026-12-10')):
        with pytest.raises(ValueError):
            source_cells(bad, group(listed, 353, rows))
