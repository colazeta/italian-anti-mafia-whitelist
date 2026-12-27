import datetime as dt
from pathlib import Path


def test_reparse(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/"scripts"))
    from second_pass import interpret, classify
    for value in ("12-mar-24", "12/03/24", "12 marzo 2024", "2024-03-12"):
        assert interpret(value)[0] == "2024-03-12"
    assert interpret("29/02/23")[0] is None
    assert interpret("12/03/93")[0] is None
    meta = dict(layout=[3,1,2],observed_on="2026-12-21")
    pages = [[[["ALFA",None,"12/03/24"],["BETA","Sede","12/03/23"]]]]
    result = classify(meta,pages,{(0,0):(True,True),(0,1):(True,False)},[])
    assert [r[3] for r in result] == ["optional_seat","date_conflict"]


def test_recovery(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/"scripts"))
    from withheld_recovery import checked
    assert checked("ALFA SRL")[0] == "ALFA SRL"
    assert not checked("ALFA 12345678901")[0]


def test_variants_keep_multiplicity(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/"scripts"))
    from withheld_recovery import variants
    from white_list_archive.publishing import companies
    names = ["ALFA SRL","BETA SRL"]
    blank = dict(name="", form=companies.corporate_name(names[0])[0])
    assert variants([blank,blank],names) == names
    assert not variants([blank],names)
    assert not variants([blank,dict(blank, form="other")],names)
    assert variants([blank,dict(blank,name=names[0])], names) == [names[1]]


def test_inside_company_name():
    from white_list_archive.publishing import companies
    from white_list_archive.publishing.source_positions import edition_form
    for marker in ("PIAZZA","TEL","CF","DOMICILIO"):
        assert edition_form("ALFA "+marker+" SRL",companies)
    for name in ("ALFA SRL TEL 1234567","ALFA CF 12345678901 SRL","ALFA PIAZZA ROMA 4 SRL","ALFA TEL: SRL"):
        assert edition_form(name,companies) is None


def test_internal_abbreviations_remain_distinct_from_numbers():
    from white_list_archive.publishing import companies
    from white_list_archive.publishing.source_positions import edition_form
    assert not edition_form("ALFA, TEL 12345 SRL", companies)
    assert not edition_form("ALFA, TEL: 123 SRL", companies)


def test_trade_abbreviation():
    from white_list_archive.publishing import companies
    from white_list_archive.publishing.source_positions import edition_form
    assert edition_form('ALFA “TEL” SRL', companies) == "SRL"
    assert not edition_form("ALFA TEL SEDE LEGALE SRL", companies)


def test_trade_initials_with_single_member_qualifier():
    from white_list_archive.publishing import companies
    from white_list_archive.publishing.source_positions import edition_form
    assert edition_form("A.TEL S.R.L.S. - UNIPERSONALE", companies) == "SRLS"
    for text in ("A TEL 123456 SRLS UNIPERSONALE", "A TEL FAX SRLS UNIPERSONALE",
                 "A TEL UNIPERSONALE", "A TEL SRL UNIPERSONALE TEL"):
        assert edition_form(text, companies) is None
