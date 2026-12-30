"""Synthetic Vibo cross-check. No live access."""
from copy import deepcopy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path("scripts").resolve()))
import fiscal_vibo_status as audit


def sample():
    rows = [[f"fixture {i}", "city", "", f"{i:011d}", "01", "01/01/2026",
             "in istruttoria", "", ""] for i in range(218)]
    wide = [r[:6] + ["", ""] + r[6:] for r in reversed(rows)]
    return [[(audit.HEADER, audit.HEADER)] + [(r, r.copy()) for r in rows]], [
        [(audit.WIDE, audit.WIDE)] + [(r, r.copy()) for r in wide]]


def test_order_and_no_new_population():
    a, b = sample()
    b[0].append(([""] * 11, [""] * 11))
    assert audit._compare(a, b) == dict(scope=218, agreed=218, held=0,
                                        publications=0, agreement_complete=True)


@pytest.mark.parametrize("column", [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
def test_each_difference_is_held(column):
    a, b = sample()
    for pair in b[0][1:11]:
        for row in pair:
            row[column] = "changed"
    assert audit._compare(a, b)["held"] == 10


def test_disputed_duplicates_across_pages_and_small_complement():
    a, b = sample()
    extra = deepcopy(b[0][:2])
    extra[1][0][3] = None
    b.append(extra)
    assert audit._compare(a, b) == dict(scope=218, publications=0, agreement_complete=False)


def test_reader_disagreement_and_changed_population():
    a, b = sample()
    for pair in b[0][1:11]:
        pair[1][8] = "changed"
    assert audit._compare(a, b)["agreed"] == 208
    a[0].pop()
    with pytest.raises(ValueError):
        audit._compare(a, b)


def test_failed_pin_stops_before_pdf():
    class Store:
        def read_verified(self, pin):
            return b"wrong"
    with pytest.raises(ValueError):
        audit.retain(Store(), None, None, None)
