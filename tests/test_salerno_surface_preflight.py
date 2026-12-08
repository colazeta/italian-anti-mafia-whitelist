from html import escape

import pytest

from white_list_archive.acquisition.salerno_surface_preflight import preflight_salerno

BASE = "https://www.utgsa.it/whitelist/"
APPLICANT = BASE + "elencorichiedenti.php"
LISTED = BASE + "elencoditteiscritte.php?action=getfirms&settore=3"
INDEX = BASE + "elencosettori.php"
APPLICANT_HEAD = (
    "P.IVA o Cod. Fisc.", "Ragione sociale", "Sede legale", "Sede secondaria",
    "Data prima istanza", "Stato attuale", "Attività",
)
LISTED_HEAD = (
    "Ragione sociale", "Sede legale", "Sede secondaria", "P.IVA o Cod. Fisc.",
    "Data iscrizione", "Data scadenza", "In Agg.",
)


def document(content: str) -> bytes:
    return ("<html><title>Prefettura di Salerno - White List</title>" + content + "</html>").encode()


def table(headings: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    def cells(values: tuple[str, ...], tag: str) -> str:
        return "<tr>" + "".join(f"<{tag}>{escape(k)}</{tag}>" for k in values) + "</tr>"

    return ("<table><thead>" + cells(headings, "th") + "</thead><tbody>"
            + "".join(cells(row, "td") for row in rows) + "</tbody></table>")


def pager(page: int = 1, total: int = 2, last: int = 2) -> str:
    return (f'<p class="card-text">L’elenco contiene {total} righe</p>'
            f'<li class="page-item active"><a>{page}</a></li>'
            f'<a href="?action=getfirms&amp;page={last}">Ultima</a>')


def app_row(marker: str, identifier: str = "00000000000") -> tuple[str, ...]:
    return identifier, "TEST PERSON", "TEST PLACE", "", "01-01-2024", marker, "TEST ACTIVITY"


def test_surface_index_does_not_follow_links() -> None:
    exact = '<a href="elencoditteiscritte.php?action=getfirms&amp;settore=3">Sector</a>'
    off_origin = '<a href="https://elsewhere.test/whitelist/elencoditteiscritte.php?action=getfirms&amp;settore=7">Other</a>'
    actual = preflight_salerno(document(exact + off_origin), INDEX)
    assert actual == {"surface": "index", "linked_sectors": [3]}
    with pytest.raises(ValueError, match="ambiguous"):
        preflight_salerno(document(exact + exact), INDEX)


def test_separate_epoch_update_listed_and_blank_without_exposing_rows() -> None:
    body = table(APPLICANT_HEAD, [
        app_row("Iscritta in White List fino al 01-01-1970"),
        app_row("In Aggiornamento"),
        app_row("Iscritta in White List fino al 14-02-2027"),
        app_row(""),
        app_row("UNKNOWN LEGAL WORDING", "TEST-PRIVATE"),
    ])
    outcome = preflight_salerno(document(pager(total=10) + body), APPLICANT)
    assert outcome == {
        "surface": "applicant", "coordinate": 1, "physical_rows": 5,
        "identifier_shapes": {"digits11": 4, "unexpected": 1},
        "marker_shapes": {
            "listed_wording_epoch_date": 1, "listed_wording_with_date": 1,
            "update_wording": 1, "blank": 1, "unclassified_wording": 1,
        },
        "advertised_pages": 2, "advertised_rows": 10,
    }
    assert not any(term in str(outcome) for term in [
        "TEST", "UNKNOWN", "00000000000", "01-01-1970", "14-02-2027",
    ])


def test_sector_table_receipt_is_not_applicant_and_does_not_classify_x() -> None:
    row = ("TEST PERSON", "TEST PLACE", "", "ABCDEFGHIJKLMNOP", "01-01-2024", "01-01-2025", "X")
    body = document('<p class="card-text">L’elenco contiene 1 righe</p>' + table(LISTED_HEAD, [row]))
    assert preflight_salerno(body, LISTED) == {
        "surface": "listed", "coordinate": 3, "physical_rows": 1,
        "identifier_shapes": {"alnum16": 1}, "marker_shapes": {"x_marker": 1},
        "advertised_rows": 1,
    }
    with pytest.raises(ValueError, match="headings"):
        preflight_salerno(body, APPLICANT)


@pytest.mark.parametrize("target", [
    "http://www.utgsa.it/whitelist/elencorichiedenti.php",
    "https://www.utgsa.it@elsewhere.test/whitelist/elencorichiedenti.php",
    "https://www.utgsa.it/whitelist/elencorichiedenti.php#login",
    APPLICANT + "?action=getfirms&page=2&page=3",
    APPLICANT + "?action=getfirms&page=0",
    APPLICANT + "?action=getfirms&page=1&search=name",
])
def test_rejects_bad_origins_or_collection_coordinates(target: str) -> None:
    with pytest.raises(ValueError):
        preflight_salerno(document(pager() + table(APPLICANT_HEAD, [app_row("")])), target)


@pytest.mark.parametrize("metadata", [
    "",
    pager(page=2),
    pager(total=1, last=2),
    pager() + pager(),
    pager().replace("Ultima", "Prossima"),
])
def test_incomplete_or_contradictory_pagination_is_not_evidence(metadata: str) -> None:
    with pytest.raises(ValueError):
        preflight_salerno(document(metadata + table(APPLICANT_HEAD, [app_row(""), app_row("")])), APPLICANT)


@pytest.mark.parametrize("damage", ["empty", "wrong-row-width", "span", "truncated", "second-table"])
def test_bad_structure_does_not_return_a_total(damage: str) -> None:
    good = table(APPLICANT_HEAD, [app_row("")])
    altered = {
        "empty": table(APPLICANT_HEAD, []),
        "wrong-row-width": table(APPLICANT_HEAD, [app_row("")[:-1]]),
        "span": good.replace("<td>", '<td colspan="2">', 1),
        "truncated": good.replace("</table>", ""),
        "second-table": good + good,
    }[damage]
    with pytest.raises(ValueError):
        preflight_salerno(document(pager() + altered), APPLICANT)


def test_listed_count_must_equal_physical_rows() -> None:
    row = ("TEST PERSON", "TEST PLACE", "", "ABCDEFGHIJKLMNOP", "01-01-2024", "01-01-2025", "X")
    body = document('<p class="card-text">L’elenco contiene 2 righe</p>' + table(LISTED_HEAD, [row]))
    with pytest.raises(ValueError, match="sector total"):
        preflight_salerno(body, LISTED)


def test_error_does_not_echo_malformed_query_fields() -> None:
    with pytest.raises(ValueError, match=r"^Malformed Salerno source locator$"):
        preflight_salerno(document(""), APPLICANT + "?TEST-PRIVATE")
