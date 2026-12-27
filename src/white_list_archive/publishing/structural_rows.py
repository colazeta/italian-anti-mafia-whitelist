"""Edition-specific exclusion of two table headers. Raw ordinals stay stable."""
SOURCE = "pordenone-provincial-listed"
DAY = "2026-09-01"
BUNDLE = "ce7759de3f7bc81c9f79298c8ad427a387446e8d61ff2d9f1c78cb8ad258e4a3"
HEADERS = {139: "V:p1:r2", 140: "X:p1:r3"}


def excluded(row):
    if (row["source_key"] != SOURCE or row.get("reference_date") != DAY
            or row.get("capture_sha256") != "bundle:" + BUNDLE
            or row.get("source_row_ordinal") not in HEADERS):
        return False
    fields = row["source_fields"]
    if (row["name"] != "Ragione Sociale" or row["identifiers"]
            or fields["physical_locators"] != [HEADERS[row["source_row_ordinal"]]]
            or fields["listing_date_raw_variants"] != ["Data di iscrizione"]
            or fields["expiry_date_raw_variants"] != ["Data scadenza iscrizione"]):
        raise ValueError("Pordenone header drift")
    return True


def correction(series):
    if (series["source_key"],series.get("reference_date"),series.get("sha256")) == (SOURCE,DAY,BUNDLE):
        return len(HEADERS)
    return 0


def adjust_selection(selection):
    for series in selection["series"]:
        amount = correction(series)
        if amount:
            if series["presences"] != 401:
                raise ValueError("Pordenone denominator drift")
            series["presences"] -= amount
            selection["total"] -= amount
