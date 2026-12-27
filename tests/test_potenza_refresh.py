import json

import pytest

from white_list_archive.acquisition import potenza_refresh as census


def row(key, **overrides):
    fields = dict.fromkeys(census.parser._EXPECTED_ROW_KEYS, "")
    fields.update(id=str(key), ragione_sociale="PRIVATE", stato_richiesta="1", agg_incorso="0",
                  partita_iva_cf="01234567890")
    return {**fields, **overrides}


def inspect(rows, **changes):
    data = dict(Result="OK", Records=rows, TotalRecordCount=str(len(rows)))
    report = census.inspect(json.dumps({**data, **changes}).encode())
    assert all(type(v) in (bool, int) for v in report.values())
    assert not report["publication_approved"] and not report["reference_date_verified"]
    assert report["observations"] == sum(report[k] for k in ("pending", "listed", "renewal_update_in_progress"))
    assert report["physical_rows"] == report["unclassified_rows"] + report["observations"]
    assert not any(token in str(report) for token in ("PRIVATE", "01234567890"))
    return report


def test_structural_census_has_no_edition_or_projection():
    report = inspect([row(1), row(2, stato_richiesta="2"), row(3, stato_richiesta="2", agg_incorso="1"),
                      row(4, agg_incorso="1", data_iscriz="2025-01-01", data_scad_iscriz="2026-01-01")])
    assert report["complete"] and report["total_matches"]
    assert report["distinct_source_ids"] == report["observations"] == report["physical_rows"] == 4
    assert report["pending"] == report["listed"] == 1 and report["renewal_update_in_progress"] == 2


def test_anomalies_exclude_ambiguous_occurrences(capsys):
    report = inspect([row(1), row(1), row(2, data_istanza="PRIVATE", data_iscriz="2026-02-29"),
                      row(3, agg_incorso="1"), row(4, unexpected="PRIVATE"), row("PRIVATE"),
                      row(5, partita_iva_cf=""), row(6, ragione_sociale="")])
    assert not report["complete"] and report["observations"] == 1
    assert report["duplicate_source_ids"] == report["invalid_source_ids"] == report["schema_drift_rows"] == 1
    assert report["blank_names"] == report["blank_identifiers"] == 1
    assert report["malformed_date_cells"] == 2 and report["unclassified_rows"] == 7
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("changes", [dict(Result="ERROR"), dict(TotalRecordCount=5),
                                     dict(TotalRecordCount=None), dict(TotalRecordCount=True)])
def test_incomplete_response(changes):
    assert not inspect([row(1)], **changes)["complete"]


def test_page_limit_and_empty():
    assert not inspect([])["complete"]
    report = inspect([row(i + 1) for i in range(2000)])
    assert report["page_limit_reached"] and not report["complete"]


@pytest.mark.parametrize("raw", [b"PRIVATE", b"\xff", b'{"Result":"OK","Result":"PRIVATE"}', b'{"x": NaN}'])
def test_invalid_input_never_leaves_private_reader(raw):
    assert census.inspect(raw) == census._empty()
