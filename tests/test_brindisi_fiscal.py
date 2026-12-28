import json
from pathlib import Path

import pytest

@pytest.fixture
def br(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import brindisi_fiscal
    return brindisi_fiscal


def test_selected_originals_only(br, monkeypatch):
    folder = Path("data/publication")
    trial = json.loads((folder / "archive_trials/brindisi-2026-12-18.json").read_bytes())
    pair = [dict(s, presences=s["expected_source_rows"], digest_basis="raw",
                 date_basis="source_reference") for s in trial["config"]["sources"]]
    monkeypatch.setattr(br.presences, "exports",
                        lambda _: {"presenze.json": json.dumps({"series": pair})})
    assert br.selection(folder) == trial
    for changes in (dict(sha256="4452fabf8e1fc9b27a8403330ab4539a593c1289f46f249547b42b3c29cf42b3"),
                    dict(population_scope="listed"), dict(presences=31), dict(date_basis="observation")):
        old = pair[1]
        pair[1] = dict(old, **changes)
        with pytest.raises(ValueError, match="scope"):
            br.selection(folder)
        pair[1] = old
    pair.append(pair[-1])
    with pytest.raises(ValueError, match="selection"):
        br.selection(folder)


def test_two_readers_recover_only_complete_consistent_identifiers(br):
    row = dict(name="Test", identifier_field_raw="01234 567897", identifiers=[])
    match = dict(name="Test", identifier="01234567897")
    result, reason, aligned = br.review(row, [match, match])
    assert aligned and reason == "verified_spacing" and result["identifiers"] == ["01234567897"]
    assert row["identifiers"] == [] and result["identifier_field_raw"] == row["identifier_field_raw"]
    for bad in [dict(name="Other"), dict(identifier="01234567899"), dict(identifier="01234 567897")]:
        assert br.review(row, [match, dict(match, **bad)])[0] == row
    for raw in ("123456789", "1234567890", "01234567898", "01234567897 / 12345678903"):
        original = dict(row, identifier_field_raw=raw)
        assert not br.review(original, [dict(match, identifier=raw)])[0]["identifiers"]
    assert br.review(dict(row, identifier_field_raw="123456789"), [match])[1] == "nine_digits"


def test_repeated_sections_count_once_and_never_expose_source_text(br):
    row = dict(record_locator="one", name="Private", identifiers=[],
               identifier_field_raw="RSSMRA85 T10A562S")
    page = [(1, 1, 3, 5, "Private"), (5, 1, 8, 5, "RSSMRA85T10A562S"),
            (8, 1, 12, 5, "unrelated")]
    places = [dict(page=n, grid=1, name=(0, 0, 4, 6), identifier=(4, 0, 9, 6)) for n in (1, 2)]
    rows, trace, counts = br.audit([row], {"one": places}, [page, page])
    assert counts["rows"] == counts["aligned"] == counts["cf_valid"] == 1
    assert len(trace["one"]["locations"]) == 2
    assert rows[0]["identifiers"] == ["RSSMRA85T10A562S"]
    assert "Private" not in str(counts) and "RSSMRA" not in str(counts)


def test_both_labels_must_be_supported_and_valid_separately(br):
    multiple = dict(name="Test", identifiers=["01234567897", "12345678903"],
                    identifier_field_raw="C.F. 01234567897 P.IVA 12345678903")
    assert br.review(multiple, [])[1] == "multiple"
    metrics = br.measure([multiple])
    assert metrics["cf_valid"] == metrics["vat_valid"] == metrics["both_valid"] == 1
    assert metrics["confirmed_single"] == 0
    metrics = br.measure([dict(identifier_field_raw="CF/P.IVA 01234567897"),
                          dict(identifier_field_raw="CF 12345678901 P.IVA 01234567897")])
    assert metrics["mixed_number_valid"] == metrics["vat_valid"] == 1
    assert metrics["both"] == 1 and metrics["cf_valid"] == metrics["both_valid"] == 0
