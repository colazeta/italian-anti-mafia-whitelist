"""Private residual checks on synthetic fixtures and the aggregate selector only."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
import json
import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from white_list_archive.publishing import presences
from white_list_archive.semantic import fiscal_audit as fiscal


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_residual
    return fiscal_residual


def synthetic(n=1):
    stem = f"AAAAAA01A01Z{n:03d}"
    return next(stem + char for char in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if fiscal.valid_cf(stem + char))


def number():
    return next(f"1234567800{i}" for i in range(10) if fiscal.companies.valid_number(f"1234567800{i}"))


def record(source="frosinone-listed", raw=None):
    if raw is None:
        token = synthetic()
        raw = "C.F." + token[:12] + " " + token[12:]
    return dict(source_key=source, source_row_ordinal=1, record_locator="synthetic", name="TEST",
                identifier_field_raw=raw, identifiers=[], observed_listing_date="2026-03-05",
                application_date="2026-03-05", requested_activities=["Sezione 1"])


def test_reviewed_editions_and_refusal_before_storage(check):
    selected = json.loads(presences.exports(Path("data/publication"))["presenze.json"])["series"]
    items = [check._settings(selected, source)[0] for source in check.PINS]
    assert sum(i["presences"] for i in items) == 2521
    assert sum(i["presences"] for i in selected if i["source_key"] in check.FOCUS) == 7140
    for source, (pin, _) in check.FOCUS.items():
        item, = (r for r in selected if r["source_key"] == source)
        assert check._digest(item) == pin
    store = Mock()
    for changed in ([], items * 2, [dict(item, population_scope="different") for item in items],
                    [dict(item, sha256="0" * 64) for item in items]):
        apply, report = check.review(store, changed)
        assert apply is None and report["unverified_series"] == 5
        assert all(r["gate"] == "selection" for r in report["series"].values())
    store.read_digest_verified.assert_not_called()


@pytest.mark.parametrize("suffix", ["", "OTHER", "-", " / EXTRA", " (CONFIRM)", " €", "·"])
def test_only_the_whole_valid_value_in_the_same_edition(check, suffix):
    row = record()
    token = synthetic()
    expected = None if suffix else ("cf", token)
    assert check._candidate(row["source_key"], dict(row, identifier_field_raw=row["identifier_field_raw"] + suffix)) == expected
    for changed in (dict(identifiers=["OTHER"]), dict(fiscal_hold="formula"),
                    dict(verified_fiscal_columns=[["cf", "BAD"]]), dict(source_key="other")):
        assert check._candidate(row["source_key"], dict(row, **changed)) is None


def test_no_guessed_completion_or_use_of_other_fields(check):
    token = synthetic()
    invalid = token[:-1] + ("A" if token[-1] != "A" else "B")
    for raw in (token[:-1], invalid, number()[:-1], number() + "1", number()[:5] + " " + number()[5:],
                "P.IVA " + token, "C.F." + number(), token + "/" + number(), "IT" + number(), ""):
        row = dict(record(raw=raw), registered_office=token, name=token, outcome_raw=token)
        assert check._candidate(row["source_key"], row) is None
        assert check._candidate(check.BAT, dict(row, source_key=check.BAT)) is None
    assert check._candidate(check.BERGAMO, record(check.BERGAMO)) is None
    assert check._candidate(check.BAT, record(check.BAT, "P.IVA" + number())) == ("vat", number())
    assert check._candidate(check.BAT, record(check.BAT, "C.F. " + token[:12] + " " + token[12:])) == ("cf", token)
    assert check._candidate(check.BAT, record(check.BAT, token[:12] + " " + token[12:])) is None


@pytest.mark.parametrize("separator", ["\n", " ", "\t", "\n\n", "-", "/", "–", "·", ":"])
def test_horizontal_fragments_are_not_a_physical_wrap(check, separator):
    token = synthetic()
    assert check._entire("C.F. " + token[:13] + separator + token[13:], "cf") == (
        token if separator == "\n" else None)


def grid(source, physical, *, pages=1, second=None):
    field, name, stamp = {"frosinone-listed": (2, 0, 3), "frosinone-applicants": (3, 0, 5),
                           "crotone-applicants": (0, 1, 5), "barletta-andria-trani-listed": (2, 0, 3)}[source]
    first, other = [], []
    for i in range(pages):
        cells = [""] * 7
        cells[name], cells[stamp], cells[field] = "TEST", "05/03/2026", physical
        boxes = [(40 * j, 20, 40 * j + 40, 50) for j in range(len(cells))]
        values = dict(zip(boxes, cells, strict=True))
        if second is not None:
            values[boxes[field]] = second
        table = SimpleNamespace(extract=lambda c=cells: [c], rows=[SimpleNamespace(cells=boxes)])
        page = SimpleNamespace(width=600, height=800, rotation=0, extract_text=lambda n=i: "Sezione " + "I" * (n + 1),
                               find_tables=lambda t=table: [t], close=lambda: None)
        first.append(page)
        other.append(SimpleNamespace(rect=page, rotation=0, get_textbox=values.__getitem__))
    return SimpleNamespace(pages=first), other


@pytest.mark.parametrize("source", ["frosinone-listed", "frosinone-applicants", "crotone-applicants"])
@pytest.mark.parametrize("result", ["verified", "anchor", "cell", "boundary", "no_whole_cell", "multiplicity"])
def test_join_only_the_unique_anchored_full_cell(check, monkeypatch, source, result):
    token = synthetic()
    physical = token[:12] + "\n" + token[12:]
    row = record(source, physical.replace("\n", " "))
    n = 2 if result == "multiplicity" else 1
    pdf, doc = grid(source, physical, pages=n, second="OTHER" if result == "cell" else None)
    _, name, field, stamp = check.GRID[source]
    monkeypatch.setitem(check.GRID, source, (n, name, field, stamp))
    table = pdf.pages[0].find_tables()[0]
    if result == "anchor":
        table.extract()[0][stamp] = "04/03/2026"
    if result == "boundary":
        table.rows[0].cells[name] = (0, 0, 40, 50)
    if result == "no_whole_cell":
        table.extract()[0][field] = physical[:12]
    verified, counts, probes = check._grid(pdf, doc, [row], source)
    assert counts == {result: 1} and probes == 1
    assert bool(verified) is (result == "verified")
    if verified:
        assert verified["synthetic"] == (("cf", token), ((1, 1, 1, field + 1),))


def test_bat_sectors_and_full_explicit_label(check, monkeypatch):
    source = check.BAT
    vat = number()
    raw = "P.IVA" + vat[:5] + "\n" + vat[5:]
    row = record(source, raw.replace("\n", " "))
    row["requested_activities"].append("Sezione 2")
    monkeypatch.setattr(check.bat, "_LISTED_PAGES", 2)
    monkeypatch.setattr(check.bat, "_EXPECTED_SECTION_MARKERS", ((1, "I"), (2, "II")))
    pdf, doc = grid(source, raw, pages=2)
    verified, counts, probes = check._grid(pdf, doc, [row], source)
    assert verified == {"synthetic": (("vat", vat), ((1, 1, 1, 3), (2, 1, 1, 3)))}
    assert counts == {"verified": 1} and probes == 1
    monkeypatch.setitem(check.PINS, source, replace(check.PINS[source], records=check._digest([row])))
    before = deepcopy(row)
    result = check._enrich(source, [row], verified)
    assert result[0]["verified_fiscal_columns"] == [["vat", vat]]
    assert result[0]["identifier_field_raw"] == row["identifier_field_raw"] and row == before
    doc[1].get_textbox = lambda _: "OTHER"
    assert check._grid(pdf, doc, [row], source)[1] == {"anchor": 1}
    row["requested_activities"].reverse()
    assert check._grid(pdf, doc, [row], source)[1] == {"multiplicity": 1}


def test_bergamo_is_diagnostic_even_with_an_extra_character(check):
    token = synthetic()

    def chars(text):
        return [dict(text=letter, top=3, x0=i) for i, letter in enumerate(text)]

    assert check._band_outcome(token[:15], chars(token[:15]), token[:15]) == "both_short"
    assert check._band_outcome(token[:15], chars(token), token[:15]) == "reader_disagreement"
    assert check._band_outcome(token[:15], chars(token), token) == "extra_glyph_review"
    assert check._band_outcome(token[:15], chars("OTHER"), "OTHER") == "band_review"
    assert check._shape(token[:15]) == "alpha_incomplete"
    assert check._candidate(check.BERGAMO, record(check.BERGAMO, token[:15])) is None


@pytest.mark.parametrize("error", ["none", "digest", "size", "coordinates", "other_token", "extra", "text", "counts"])
def test_verified_overlay_and_failures_are_local_and_redacted(check, monkeypatch, capsys, caplog, error):
    row = record()
    source = row["source_key"]
    payload = b"reviewed pdf"
    identity = dict(authority_key="demo", register_key="demo-register", reference_date="2026-09-02",
                    source_key=source, population_scope="listed")
    sha = check.companies.digest(payload)
    item = dict(identity, presences=1, sha256=sha)
    records = [dict(row, **identity, capture_sha256=sha)]
    snap = deepcopy(records)
    pin = check.Pin(len(payload), check._digest(item), "config", check._digest(records))
    monkeypatch.setattr(check, "PINS", {source: pin})
    monkeypatch.setattr(check, "_settings", lambda *_: (item, item))
    monkeypatch.setattr(check, "_registry", lambda _: {source: records})
    private = "PRIVATE"

    def read(*_):
        if error == "text":
            print(private)
            logging.warning(private)
            raise SystemExit(private)
        return payload + b"!" if error == "size" else payload[::-1] if error == "digest" else payload

    def inspect(*_):
        candidate = "cf", synthetic(2 if error == "other_token" else 1)
        verified = {"synthetic": (candidate, () if error == "coordinates" else ((1, 1, 1, 3),))}
        if error == "extra":
            verified["extra"] = verified["synthetic"]
        return verified, Counter([private if error == "counts" else "verified"]), 1

    monkeypatch.setattr(check, "_read", inspect)
    previous = logging.root.manager.disable
    callback, report = check.review(SimpleNamespace(read_digest_verified=read), [], path=Path("fixture"))
    assert logging.root.manager.disable == previous
    assert capsys.readouterr() == ("", "") and private not in caplog.text + json.dumps(report)
    assert synthetic() not in json.dumps(report) and report["publication_approved"] is False
    if error != "none":
        assert callback is None and report["unverified_series"] == 1
        return
    scope = fiscal.key(item)
    original = {scope: records, "other": ["untouched"]}
    result = callback(original)
    assert original[scope] == snap and result["other"] is original["other"]
    assert result[scope][0]["identifier_field_raw"] == row["identifier_field_raw"]
    assert fiscal.measure(records)["unresolved"] == 1 and fiscal.measure(result[scope])["unresolved"] == 0
    assert fiscal.measure(result[scope])["valid_rows"] == 1 and fiscal.measure(result[scope])["confirmed_single"] == 0
    assert report["series"][source]["verified"] == 1
    with pytest.raises(ValueError):
        callback(result)
    with pytest.raises(ValueError):
        callback({scope: [dict(records[0], name="OTHER")]})


@pytest.mark.parametrize("raw, reason", [
    ("0" * 7, "short_digits"), ("0" * 10, "short_digits"), ("0" * 12, "long_digits"),
    ("C.F." + "0" * 10, "short_labelled_digits"), ("P.IVA " + "0" * 12, "long_labelled_digits"),
    ("A / B", "multiple_or_mixed"), ("NONE", "non_numeric"), ("OTHER 123", "other_format"),
])
def test_shapes_never_reconstruct_missing_digits(check, raw, reason):
    assert check._shape(raw) == reason
    assert check._candidate(check.BAT, record(check.BAT, raw)) is None


def test_documentary_concordance_has_its_own_denominator(check, monkeypatch):
    key, date, val = check.LIVORNO, "2026-12-21", "1" * 10
    item = dict(source_key=key, reference_date=date, authority_key="livorno", register_key="test",
                population_scope="listed", presences=1)
    row = dict(item, identifier_field_raw=val, occurrences=[dict(table=1, cells=[val, "", "", ""])],
               record_locator=f"{key}/{date}/1")
    monkeypatch.setattr(check, "FOCUS", {key: (check._digest(item), None)})
    assert check._focus({}, [item], [row])[key] == dict(rows=1, unresolved=1, causes={"short_digits": 1})
    for other in ([], [row, row], [dict(row, record_locator="other")], [dict(row, identifier_field_raw="other")]):
        assert check._focus({}, [item], other)[key] == {"unverified": True}
