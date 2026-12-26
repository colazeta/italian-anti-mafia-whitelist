from pathlib import Path
import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_la_spezia
    return depth_la_spezia


def row():
    return ("Test example", "Test seat", "12345678903", "01/05/2020", "01/05/2027", "")


def test_exact_repetition_only_across_distinct_sections(reader):
    r = row()
    assert reader._screen([(1, r, r, True), (2, r, r, True)], [])["listed"] == 1
    assert reader._screen([(1, r, r, True), (2, r, r, True)], [])["listed_repetitions"] == 1
    assert reader._screen([(1, r, r, True)] * 2, [])["listed"] == 0
    assert reader._screen([(1, r, r, True)], [(r[0],)])["listed"] == 0
    assert reader._screen([(1, r, r, True)], [("Other", "", "", r[2])])["listed"] == 0


@pytest.mark.parametrize("i,v", [(2, "0"), (1, ""), (3, "21/12/2027"), (4, "01/02/2025"),
                                (4, "30/02/2027"), (5, "in aggiornamento")])
def test_ambiguous_occurrence_blocks_otherwise_valid_key(reader, i, v):
    a = row()
    b = a[:i] + (v,) + a[i+1:]
    result = reader._screen([(1, a, a, True), (2, b, b, True)], [])
    assert result["listed"] == 0 and result["listed_excluded_rows"] == 2


def test_unlabelled_tables_and_disagreements_never_supply_candidates(reader):
    a = row()
    for entry in ((None, a, a, True), (1, a, a, False), (1, a, a[:4], True)):
        assert reader._screen([entry], [])["listed"] == 0
    with pytest.raises(ValueError):
        reader.diagnostics(b"changed", b"changed")
