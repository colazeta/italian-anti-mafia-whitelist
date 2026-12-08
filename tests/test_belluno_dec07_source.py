import pytest

from white_list_archive.acquisition.belluno_dec07_source import (
    URL, audit, edition_line, landing_profile, profile_pages,
)


@pytest.mark.parametrize("text, expected", [
    ("Elenco aggiornato al 07/12/2026", True),
    ("Elenco aggiornato al 7 dicembre 2026", True),
    ("Belluno, lì 07/12/2026", False),
    ("Scadenza 07/12/2026", False),
    ("Aggiornato al 07/12/2026.pdf", False),
    ("Elenco aggiornato al 07/12/2026 - verbale 01/12/2026", False),
    ("Elenco aggiornato al 01/12/2026", False),
])
def test_date_evidence(text, expected):
    assert edition_line(text) is expected


def test_only_exact_link_human_label_counts():
    html = (f'<a href="{URL}">white_list_07_12_2026</a>'
            f'<a href="{URL}X">Elenco iscritte e richiedenti aggiornato al 07/12/2026</a>')
    assert landing_profile(html.encode()) == {
        "exact_anchors": 1, "combined_role_labels": 0,
        "conflicting_single_role_labels": 0, "explicit_combined_edition_labels": 0,
    }


def test_combined_date_anchor_qualifies_as_evidence():
    html = f'<a href="{URL}">Elenco iscritte e richiedenti aggiornato al 07/12/2026</a>'
    assert landing_profile(html.encode())["explicit_combined_edition_labels"] == 1


def test_crops_above_table_and_only_returns_counts():
    class Page:
        width, height = 800, 600

        def find_tables(self):
            return [type("Table", (), {"bbox": (40, 100, 700, 500)})()]

        def crop(self, box):
            assert box == (0, 0, 800, 100)
            return self

        def extract_text(self):
            return "Elenco aggiornato al 07/12/2026\nnever emit text"

        def close(self):
            pass

    result = profile_pages([Page()])
    assert result["pre_table_explicit_edition_pages"] == 1
    assert "never emit" not in repr(result)


def test_failed_read_fails_closed_and_does_not_log_error_text():
    class Broken:
        def read_digest_verified(self, key):
            raise ValueError("do not emit this error")

    receipt = audit(Broken())
    for key in ("explicit_edition_evidence", "source_edition_approved", "population_complete",
                "privacy_approved", "publication_eligible", "source_writes", "rows_released"):
        assert not receipt[key]
    assert "do not emit" not in repr(receipt)
