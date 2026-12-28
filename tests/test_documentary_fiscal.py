import json
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import documentary_fiscal
    return documentary_fiscal


def test_six_selected_pdfs_no_sector_copy_or_successor(audit):
    series = [audit.depth.pdf_source(a + "-observed-20261221") for a in audit.PINS]
    assert sum(audit.scope(a, series)["presences"] for a in audit.PINS) == 1272
    assert sum(pin[2] for pin in audit.PINS.values()) == 633
    assert len({pin[4] for pin in audit.PINS.values()}) == len({pin[5] for pin in audit.PINS.values()}) == 6
    item = audit.scope("rimini", series)
    for change in (dict(sha256="0"*64), dict(presences=473), dict(population_scope="applicant"),
                   dict(date_basis="source_reference"), dict(reference_date="2026-04-01")):
        with pytest.raises(ValueError):
            audit.scope("rimini", [dict(item, **change)])
    with pytest.raises(ValueError):
        audit.scope("rimini", series + [item])


@pytest.mark.parametrize("heading, expected", [
    ("Codice fiscale/Partita IVA", "mixed"), ("P.I. / C.F.", "mixed"),
    ("Codice fiscale", "cf"), ("P.IVA", "vat"), ("Codice fiscale del titolare", None),
])
def test_exact_headers(audit, heading, expected):
    assert audit.scheme(heading) == expected


def reading(*values):
    return dict(cells=list(values), second=["".join(v.split()).upper() for v in values])


def test_paired_numeric_schemes_keep_raw_values_and_leading_zero(audit):
    row, flags = audit.project([reading("01234567897", "12345678903")], [(0, "cf"), (1, "vat")])
    metrics = audit.measure([row])
    assert not flags and row["identifier_field_raw"] == "01234567897 / 12345678903"
    assert metrics["cf_valid"] == metrics["vat_valid"] == metrics["both_valid"] == 1
    assert not metrics["mixed_number_valid"]
    assert "01234567897" not in json.dumps(metrics)
    with pytest.raises(ValueError):
        audit.measure([dict(row, verified_fiscal_columns=[["cf", "12345678901"]])])


def test_mixed_repeated_fields_count_once(audit):
    item = reading("01234567897")
    row, flags = audit.project([item]*3, [(0, "mixed")])
    result = audit.measure([row])
    assert not flags and result["mixed_number_valid"] == result["valid_rows"] == 1
    assert not result["vat_valid"] and not result["cf_valid"]
    row, flags = audit.project([item, reading("12345678903")], [(0, "mixed")])
    assert flags == ["repeat_disagreement"] and not row["identifiers"]


def test_field_level_hold_and_no_padding(audit):
    pair = reading("123456789", "12345678903")
    row, flags = audit.project([pair], [(0, "cf"), (1, "vat")])
    assert flags == ["malformed", "wrong_numeric_length"] and row["identifiers"] == ["12345678903"]
    assert row["identifier_field_raw"].startswith("123456789 / ")
    pair["second"][0] = "01234567897"
    row, flags = audit.project([pair], [(0, "cf"), (1, "vat")])
    assert flags == ["reader_disagreement"] and audit.measure([row])["vat_valid"] == 1
    row, flags = audit.project([reading("12345678903")], [])
    assert flags == ["candidate_elsewhere", "no_recognised_column"] and not row["identifiers"]


def test_explicit_header_alignment(audit):
    meta = {"layout":[4, 1, 3]}
    header = ["Name", "Seat", "P.IVA", "Data iscrizione"]
    assert audit.columns(meta, [[[header]]], 1)[1] == ((2, "vat"),)
    with pytest.raises(ValueError):
        audit.columns(meta, [[[header, ["Name", "Seat", "C.F.", "Data iscrizione"]]]], 2)
    with pytest.raises(ValueError):
        audit.columns(meta, [[[["Name", "C.F.", "", "Data iscrizione"]]]], 1)


def test_fiscal_anchor_requires_the_exact_reviewed_layout(audit):
    cases = [
        ("livorno", [4, 0, 3, 1, 2], ["C.F.", "Nome", "Stato", "Scadenza"], ((0, "cf"),)),
        ("massa-carrara", [7, 1, 4], ["Nome", "P.I./C.F.", "", "", "Data", "", ""], ((1, "mixed"),)),
    ]
    for area, layout, header, expected in cases:
        meta = {"layout": layout}
        assert audit.columns(meta, [[[header]]], 1, area=area)[1] == expected
        with pytest.raises(ValueError):
            audit.columns(meta, [[[header]]], 1, area="nuoro")
        header[layout[1]] = "Sede"
        with pytest.raises(ValueError):
            audit.columns(meta, [[[header]]], 1, area=area)


def test_review_signals_distinguish_mixed_fields_and_words(audit):
    mixed = [(0, "mixed")]
    assert audit.project([reading("CF 01234567897", "ABCDEFGHIJKLMNOP")], mixed)[1] == ["single_with_text"]
    pair = reading("CF 01234567897 P.IVA 12345678903", "Other")
    assert audit.project([pair], mixed)[1] == ["multiple_tokens"]


def test_character_agreement_does_not_override_another_identifier(audit):
    item = reading("01234567897")
    item.update(second=["012345678"], glyphs={"0": "01234567897"})
    row, flags = audit.project([item], [(0, "mixed")])
    assert flags == ["character_agreement"] and row["identifiers"] == ["01234567897"]
    item["second"] = ["12345678903"]
    row, flags = audit.project([item], [(0, "mixed")])
    assert flags == ["reader_disagreement"] and row["identifiers"] == []


def test_profile_aggregates_only(audit):
    rows = []
    for raw in ("CF01234567897", "123456789", "01234567898", "", "01234567897 / 12345678903"):
        items = [reading(raw)]
        row, flags = audit.project(items, [(0, "mixed")])
        rows.append(dict(row, occurrences=items, review=flags))
    profile = audit.profile(rows, [(0, "mixed")])
    assert profile["outcomes"] == dict(valid_with_text=1, format=1, failed_formal_check=1,
                                       missing=1, valid_multiple=1)
    assert profile["cell_lengths"]["digits_9"] == 1
    assert "01234567897" not in json.dumps(profile)


def test_repeated_values_and_outside_rows_do_not_change_selection(audit):
    row = dict(name="Synthetic", record_locator="a", identifiers=["01234567897"])
    group = [row, dict(row,record_locator="b")]
    outside = [dict(row),dict(row,name="Other",identifiers=[]),dict(row,identifiers=[])]
    result = audit.compare_partitions(group, outside)
    assert result["selected_repeated_codes_same_name"] == result["selected_repeated_codes"] == 1
    assert result["selected_affected_rows"] == result["outside_review"] == 2
    assert result["outside_no_hit"] == 1
    assert "Synthetic" not in str(result) and "01234567897" not in str(result)
    assert outside[2]["selected_review"]["by_name"] == ["a","b"]
    assert not outside[2]["identifiers"] and not any("selected_review" in r for r in group)
    assert audit.compare_partitions(group[:1], outside)["outside_one_agreement"] == 1
    group[1]["name"] = "Other"
    assert not audit.compare_partitions(group, outside)["selected_repeated_codes_same_name"]
