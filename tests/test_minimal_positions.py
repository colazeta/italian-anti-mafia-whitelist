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
