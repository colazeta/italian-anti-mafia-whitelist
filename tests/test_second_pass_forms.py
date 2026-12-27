from test_reviewed_publication_isolation import script


def test_second_pass():
    s = script("suffix_markers")
    for value, expected in [
        ("SRL ALFA", "prefix"), ("ALFA SRL IN LIQUIDAZIONE", "procedure"),
        ("ALFA SRL SPA X", "multiple"), ("ALFA SRL DI X", "link"),
        ("ALFA SRL ALFA", "other_tail"), ("ALFA CONSORZIO", "consortium"),
        ("COOP ALFA", "cooperative"), ("ALFA SAS DI X", "sas"),
        ("ALFA S.A.P.A. DI X", "sapa"),
    ]:
        assert s.subtype(value, s.classify(value, "unresolved")) == expected
