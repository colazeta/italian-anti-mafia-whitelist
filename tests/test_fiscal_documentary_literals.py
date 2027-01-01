"""Synthetic source fields. Never access the private archive."""
from copy import deepcopy

import pytest


@pytest.fixture
def lit(monkeypatch):
    monkeypatch.syspath_prepend("scripts")
    import fiscal_documentary_literals
    return fiscal_documentary_literals


NUMBER = "01234567897"
NAME = "ALFA COSTRUZIONI S.R.L."


def sample(raw=NUMBER, name=NAME):
    return dict(name=name, identifier_field_raw=raw, identifiers=[NUMBER])


def test_repeated_full_labels_are_not_a_single_cell(lit):
    raw = f"C.F. {NUMBER} / P. IVA: {NUMBER}"
    row = dict(sample(raw), identifiers=[NUMBER, NUMBER])
    before = deepcopy(row)
    result, hold = lit._review("format_review", row, [(1, 2)], lambda *_: "national_overlap")
    assert hold == "national_overlap" and result["shape"] == "repeated"
    assert [raw[a:b] for a, b in result["spans"]] == row["identifiers"]
    assert row == before and not lit.fiscal.measure([row])["confirmed_single"]
    assert "scheme" not in result and "status" not in result
    assert lit._literal(sample(raw)) is None


@pytest.mark.parametrize("expr", ["=", "+", "CODICE DIPENDENTE ", "TEL ", "123 ", "ABC ", "0", "IT", "CF 12345678901 "])
def test_reject_unsafe_and_mixed_fields(lit, expr):
    assert lit._literal(sample(expr+NUMBER)) is None


def test_reject_any_difference_or_veto(lit):
    assert not lit._literal(dict(sample(), identifiers=["01234567898"]))
    assert not lit._literal(dict(sample(), fiscal_hold="formula"))
    assert not lit._literal(dict(sample(), reader_review=True))
    assert not lit._literal(dict(sample(), identifiers=[]))
    assert lit._literal(sample("01234\n567897"))[0] == NUMBER
    assert lit._literal(sample("P.I. / C.F. "+NUMBER))[0] == NUMBER
    assert lit._review("spacing", sample(), [], None) == (None, "source_review")


def test_spacing_never_changes_case_or_confirms_status(lit):
    row = sample(name="  ALFÀ\n\tCostruzioni\xa0 S.r.l. ")
    changed, hold = lit._review("spacing", row, ["page-1!1"], lambda *_: "visible_overlap")
    assert changed == dict(name="ALFÀ Costruzioni S.r.l.") and hold == "visible_overlap"
    assert row["name"].startswith("  ") and lit._display(changed["name"]) == changed["name"]
    assert lit._display("ALFA\x00 SRL") is None


def test_form_agreement_cannot_free_a_withheld_name(lit):
    row = sample(name="ALFA BETA GAMMA S.R.L.")
    assert lit.previous._name(row) == "literal_form"
    assert not lit.companies.corporate_name(row["name"])[1]
    result, reason = lit._review("literal_form", row, [1], lambda *_: None)
    assert result.keys() == {"form"} and reason == "privacy_review"
    item = sample(name="ALFA S.R.L. UNIPERSONALE")
    assert lit._review("literal_form", item, [1], None) == (None, "qualifier_review")


@pytest.mark.parametrize("area,key", [("venezia", "page-2!group-1"), ("savona", "page-2!1")])
def test_pdf_uses_complete_series_and_vetoes_duplicates(lit, area, key):
    source = dict(authority_key=area, population_scope="listed")
    row = dict(sample(), source_fields=dict(physical_locator=key))
    assert lit._locations(None, source, {}, [row], None) == {1: [key]}
    assert not lit._locations(None, source, {}, [row, row], None)
    assert not lit._locations(None, source, {}, [dict(row, reader_review=True)], None)


def test_one_disagreeing_member_vetoes_workbook_group(lit, monkeypatch):
    import fiscal_workbooks
    def groups(*args, members):
        members.extend([[i, i+400] for i in range(1, 384)])
        return {"listed": [(NAME, NUMBER)]*383}
    monkeypatch.setattr(fiscal_workbooks, "terni_groups", groups)
    monkeypatch.setattr(lit.dossier, "_terni_hidden", lambda _: {402})
    rows = {i: (NAME, "", "", NUMBER) for i in range(1, 784)}
    rows[401] = (NAME, "", "", "different")
    inputs = [(b"x", (rows, {(403, 1)}, {}))]
    found = lit._sheet(dict(sha256=lit.companies.digest(b"x")), inputs, [sample()]*383)
    assert not {1, 2, 3} & found.keys()
    assert found[4] == [(1, 4, 1, 4), (1, 404, 1, 4)]


def test_word_pair_requires_same_number_across_readers(lit):
    reader = lit._Word()
    row = (NAME, NUMBER, "")
    reader.padding("x", ("digest", 4), row, (NAME, NUMBER[1:], ""), row, (0, 1, 2))
    assert not reader.pairs
    reader.padding("x", ("digest", 4), row, row, row, (0, 1, 2))
    assert reader.pairs[NAME, NUMBER] == [(4, 1, 2)]


def test_receipt_counts_and_small_groups(lit, monkeypatch):
    monkeypatch.setattr(lit, "EXPECTED", {"spacing": 164})
    with pytest.raises(ValueError):
        lit.report([])
    result = [dict(kind="spacing", normalized={"name": NAME}, hold="privacy_review") for _ in range(164)]
    result[0].update(normalized=None, hold="source_review")
    assert lit.report(result) == {"spacing": {"total": 164, "verified_at_least": 150}}
    for row in result[:10]:
        row.update(normalized=None, hold="source_review")
    assert lit.report(result) == {"spacing": {"verified": {"privacy_review": 154}, "held": {"source_review": 10}}}
