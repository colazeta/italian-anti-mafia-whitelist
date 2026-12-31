from collections import Counter

import pytest

from white_list_archive.publishing.access_audit import national_balance


def test_access_is_grouped_across_roles():
    rows = [('a', '', '', 'one', '', 'national', 4, 4, 0),
            ('a', '', '', 'two', '', 'national', 7, 0, 7),
            ('b', '', '', 'three', '', 'documentary_only', 8, 0, 8),
            ('c', '', '', 'four', '', 'national', 1, 1, 0)]
    counts = Counter(total=20, corporate=5, minimal=15, documentary_only=8, national=7)
    assert national_balance(counts, rows) == dict(
        authorities=3, series=4, all_visible=1, partly_visible=1, no_visible=['b'],
        residual_by_authority=[('b', 8), ('a', 7)], documentary_residual=8,
        national_residual=7)
    with pytest.raises(ValueError, match='Invalid national'):
        national_balance(counts, rows + rows[:1])
    with pytest.raises(ValueError, match='drift'):
        national_balance(counts, rows[:-1])
