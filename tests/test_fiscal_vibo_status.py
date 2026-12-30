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


@pytest.mark.parametrize(("column", "cause"), [
    (0, "request_fields"), (3, "no_exact_code"), (6, "listing_fields"),
    (8, "wording"), (9, "additional_fields"),
])
def test_one_documentary_cause(column, cause):
    a, b = sample()
    for pair in b[0][1:11]:
        for row in pair:
            row[column] = "changed"
    assert audit._compare(a, b)["held_by_reason"] == {cause: 10}


def test_ambiguity_precedes_disagreement_and_small_breakdowns_stay_private():
    a, b = sample()
    extra = deepcopy(b[0][:11])
    b.append(extra)
    for first, second in extra[1:]:
        second[3] = None
    assert audit._compare(a, b)["held_by_reason"] == {"repeated": 10}
    extra.pop()
    b[0][10][1][8] = "changed"
    result = audit._compare(a, b)
    assert result["held"] == 10 and "held_by_reason" not in result


def test_different_readers_never_classified_as_documentary_change():
    a, b = sample()
    for pos, pair in enumerate(b[0][1:11]):
        pair[1][3 if pos % 2 else 8] = None
    assert audit._compare(a, b)["held_by_reason"] == {"reader_difference": 10}


def test_two_readers_locate_code_on_different_rows():
    a, b = sample()
    rows = [pair[1] for pair in b[0][1:11]]
    codes = [r[3] for r in rows]
    for r, code in zip(rows, codes[1:] + codes[:1], strict=True):
        r[3] = code
    assert audit._compare(a, b)["held_by_reason"] == {"reader_difference": 10}


def test_coordinates_require_exact_agreement_and_do_not_follow_row_order():
    a, b = sample()
    for pair in b[0][1:11]:
        for row in pair:
            row[8] = "changed"
    matches = []
    assert audit._compare(a, b, matches=matches)["agreed"] == 208
    assert len(matches) == 208 and matches[0] == ((1, 2), (1, 219))
    assert matches[-1] == ((1, 209), (1, 12))


def test_literal_on_both_documents_and_both_readers():
    from fiscal_vibo_sheets import _confirmed
    from test_fiscal_minimal_review import number
    sample_row = ["Fixture Impianti Srl", "Test", "", number(4), "I", "02/12/2026", "ISTRUTTORIA", "", ""]
    pair = (sample_row, [sample_row[i] for i in (0, 3, 5)])
    witness = (sample_row[:6]+["", ""]+sample_row[6:], pair[1].copy())
    assert _confirmed(pair, witness) == tuple(pair[1])
    for column, value in [(0, "FIXTURE IMPIANTI SRL"), (3, number(3)), (5, "15/12/2026"),
                          (6, "01/12/2026"), (8, "Istruttoria sospesa"), (9, "test")]:
        changed = deepcopy(witness)
        changed[0][column] = value
        assert _confirmed(pair, changed) is None
    witness[1][0] = "Fixture Impianti SRL"
    assert _confirmed(pair, witness) is None
