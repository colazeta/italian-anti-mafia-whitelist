from pathlib import Path

import pytest

from white_list_archive.publishing import structural_rows as sr


@pytest.fixture
def sample(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import residual_review as review
    rows = [dict(source_key=sr.SOURCE, reference_date=sr.DAY,
                 capture_sha256="bundle:" + sr.BUNDLE, source_row_ordinal=i,
                 source_status="listed", identifiers=[], name="ESEMPIO")
            for i in range(1, 402)]
    for ordinal, locator in sr.HEADERS.items():
        rows[ordinal-1].update(name="Ragione Sociale", source_fields=dict(
            physical_locators=[locator], listing_date_raw_variants=["Data di iscrizione"],
            expiry_date_raw_variants=["Data scadenza iscrizione"]))
    group = dict(key=sr.SOURCE, date=sr.DAY, total=399,
                 rows=[dict(position=f"{sr.SOURCE}/{sr.DAY}/141", name="ESEMPIO")])
    return review, rows, group


def test_exclude_only_proven_headers_without_shifting_positions(sample):
    review, rows, group = sample
    remaining = dict(review.difference(rows, group))
    assert len(remaining) == 398
    assert set(remaining) == set(range(1, 402)) - {139, 140, 141}
    assert remaining[142] is rows[141]
    # The historical edition keeps both headers and all original positions.
    assert len(review.difference(rows, dict(group, total=401))) == 400


@pytest.mark.parametrize("defect", ["bundle", "header", "edition", "ordinal", "position", "count"])
def test_pordenone_rejects_unproven_gaps(sample, defect):
    review, rows, group = sample
    if defect == "bundle":
        rows[0]["capture_sha256"] = "bundle:" + "1"*64
    elif defect == "header":
        rows[138]["source_fields"]["physical_locators"] = ["other"]
    elif defect == "edition":
        rows[139]["reference_date"] = "2026-09-02"
    elif defect == "ordinal":
        rows[140]["source_row_ordinal"] = 140
    elif defect == "position":
        group["rows"][0]["position"] = f"{sr.SOURCE}/{sr.DAY}/140"
    else:
        rows.pop()
    with pytest.raises(ValueError):
        review.difference(rows, group)
