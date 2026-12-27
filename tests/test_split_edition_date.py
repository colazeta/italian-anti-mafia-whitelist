from white_list_archive.acquisition.replacement_evidence import _scan


def test_separate_edition_heading_requires_a_bare_date():
    assert _scan([["Aggiornato al", "21 dicembre 2026"]])[1] == "2026-12-21"
    assert _scan([["Edizione del", "31/02/2026"]])[1] == "ambiguous"
    assert _scan([["Edizione del", "20/12/2026", "Aggiornato al 21/12/2026"]])[1] == "ambiguous"
    for pages in [
        [["Aggiornato al"], ["20/12/2026"]],
        [["Aggiornamento", "20/12/2026"]],
        [["Scadenza", "20/12/2026"]],
        [["Aggiornato al", "20/12/2026 | società"]],
        [["Aggiornato al", "20/12/2026.pdf"]],
        [["Data iscrizione", "20/12/2026"]],
        [["x"] * 5 + ["Edizione del"] + ["x"] * 4 + ["20/12/2026"]],
    ]:
        assert _scan(pages)[1] is None
