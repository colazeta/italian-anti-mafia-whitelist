import pytest
from white_list_archive.publishing import companies
from white_list_archive.publishing.official_names import parse


@pytest.mark.parametrize("value, form", [
    ("Orizzonte Blu SRL Unipersonale", "SRL"),
    ("Mario Rossi SRL unipersonale", "SRL"),
    ("Rossi Mario Costruzioni S.R.L.", "SRL"),
    ("Costruzioni di Mario Rossi SRL", "SRL"),
    ("Alfa S.n.c. di Mario Rossi e Luigi Bianchi", "SNC"),
    ("Beta S.A.S. di Luigi Bianchi & C.", "SAS"),
    ("Rossi e Bianchi Società semplice", "SS"),
])
def test_literal_official_name(value, form):
    fields = parse(value, companies.FORMS)
    assert fields["name"] == fields["source_name"] == value
    assert fields["form"] == form
    assert fields["single_member"] == value.lower().endswith("unipersonale")


def test_separate_fields():
    value = "Alfa SRL Società Benefit (in breve Alfa SB) in liquidazione"
    fields = parse(value, companies.FORMS)
    assert fields["source_name"] == value
    assert fields["name"] == "Alfa SRL Società Benefit"
    assert fields["abbreviation"] == "Alfa SB"
    assert fields["annotation"] == "in liquidazione"


@pytest.mark.parametrize("name", ["Alfa SRL PEC x@example.it", "Alfa SRL legale rappresentante Mario Rossi",
                                  "Alfa SRL in breve Beta SPA", "Alfa SRL Via Roma 1", "Alfa SRL SPA"])
def test_mixed_field(name):
    assert not parse(name, companies.FORMS)
