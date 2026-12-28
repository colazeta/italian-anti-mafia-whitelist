from pathlib import Path
from types import SimpleNamespace
import pytest


def test_savona_retains_held_fields_without_assigning_status(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import savona_fiscal as sv
    r = dict(source_fields={"physical_locator": "page-1!2"}, name="", identifier_field_raw="",
             source_status="other_or_unknown")
    item = SimpleNamespace(page=1, row=2, cells=["1", "Esempio", "", "", "01234567897"])
    row, = sv.attach([r], [item], {(1, 2)})
    assert row["name"] == "Esempio" and row["reader_review"]
    assert row["identifiers"] == ["01234567897"] and row["source_status"] == r["source_status"]
    assert not r["name"]
    item.row = 3
    with pytest.raises(ValueError):
        sv.attach([r], [item], set())


def test_physical_balance(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import reconcile_successors as res

    def row(n, name, value):
        return dict(record_locator=str(n), name=name, identifier_field_raw=value,
                    source_fields=dict(fiscal_cells=[value]))

    base = [row(0, "Example", "01234567897")]
    rows = [row(1, "Example", "01234567897"), row(2, "EXAMPLE", "01234567897"),
            row(3, "Other", "12345678903"), row(4, "Short", "123")]
    counts, decisions, held = res.compare(rows, base)
    assert counts["matched"] == counts["unseen"] == counts["repeat_rows"] == 1
    assert held == ["4"] and len(decisions) == 2
    rows[1]["name"] = "Conflict"
    assert res.compare(rows, base)[0]["ambiguous"] == 2


def test_matera_text_literals_only():
    from white_list_archive.parsers.successor_candidates import literal
    assert literal(SimpleNamespace(data_type="f", value='="01234567897"')) == "01234567897"
    for value in ("=1+1", "=A2", '="012"&"34"'):
        assert not literal(SimpleNamespace(data_type="f", value=value))
    assert not literal(SimpleNamespace(data_type="n", value=1234567897))


def test_matera_columns_and_ambiguous_names(monkeypatch):
    from white_list_archive.parsers.successor_candidates import matera_layout
    labels = ["prefetturacompetente", "ragionesociale", "codicefiscale"]
    assert matera_layout(labels) == (0, 2, 1)
    assert matera_layout(labels + ["cf"]) is None
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import reconcile_successors as res
    rows = [dict(record_locator=str(n), name="Example", source_fields=dict(fiscal_cells=[code]))
            for n, code in enumerate(("01234567897", "12345678903"))]
    assert res.compare(rows, [dict(name="Other")])[0]["ambiguous"] == 2
