"""Only aggregate comparisons may leave HTML review."""
import json

import pytest

from white_list_archive.acquisition.landing_drift import MAX_HTML, compare


TITLE = b"<h1>Elenco <span>imprese iscritte</span></h1>"
TABLE = (b"<table class='dati'>\n<thead><tr><th>Nome</th></tr></thead>"
         b"<tbody><tr><td>Riservato &amp; C.</td></tr></tbody></table>")
SECOND = b"<TABLE><tr><td>Altra riga</td></tr></TABLE >"
DOCUMENT = (b"<!doctype html><html><head><meta charset='UTF-8'><title>Page</title></head>"
            b"<body><script>let token=123</script><style>.test{}</style>"
            + TITLE + b"<p>Sezione I</p>\r\n" + TABLE + SECOND + b"</body></html>")


def test_script_and_comment_changes_are_distinct_from_table_and_text_changes():
    updated = DOCUMENT.replace(b"123", b"456").replace(b"</body>", b"<!-- <table> --></body>")
    result = compare(DOCUMENT, updated, "listed")
    assert result == {"before_tables": 2, "after_tables": 2, "before_rows": 3, "after_rows": 3,
                      "tables_equal": True, "h1_equal": True, "visible_text_equal": True}
    assert all(type(v) in (bool, int) for v in result.values())
    assert "Riservato" not in json.dumps(result)


@pytest.mark.parametrize("old,new,table,text", [
    (b"class='dati'", b'class="dati"', False, True),
    (b"\n<thead>", b" <thead>", False, True),
    (b"&amp;", b"&#38;", False, True),
    (b"</TABLE >", b"</TABLE>", False, True),
    (b"Altra riga", b"Altre righe", False, False),
    (b"Riservato", b"Modificato", False, False),
    (TABLE + SECOND, SECOND + TABLE, False, False),
    (b"Sezione I", b"Sezione V", True, False),
    (b"token=123", b"token=234", True, True),
])
def test_literal_slices_and_visible_text_are_independent(old, new, table, text):
    result = compare(DOCUMENT, DOCUMENT.replace(old, new), "listed")
    assert result["tables_equal"] is table
    assert result["visible_text_equal"] is text
    assert result["h1_equal"]


def test_new_header_same_role_and_fewer_tables():
    title = "<h1>Imprese che hanno richiesto l’iscrizione</h1>".encode()
    result = compare(title + TABLE + SECOND, b"<h1>Imprese richiedenti</h1>" + TABLE, "applicant")
    assert result == {"before_tables": 2, "after_tables": 1, "before_rows": 3, "after_rows": 2,
                      "tables_equal": False, "h1_equal": False, "visible_text_equal": False}


@pytest.mark.parametrize("invalid", [
    None, b"", b"x" * (MAX_HTML + 1), b"\xff" + DOCUMENT, b"\0" + DOCUMENT,
    DOCUMENT.replace(b"UTF-8", b"ISO-8859-1"), TITLE, TABLE, TITLE + TITLE + TABLE,
    b"<h1>Iscritte e richiedenti</h1>" + TABLE, b"<h1>Imprese richiedenti</h1>" + TABLE,
    b"<h1 hidden>Iscritte</h1>" + TABLE, b"<h1>Iscritte" + TABLE,
    TITLE + b"<table></table>", TITLE + b"<table><tr></tr></table>",
    TITLE + b"<table><tr><td>&nbsp;</td></tr></table>",
    TITLE + TABLE.replace(b"</td>", b""), TITLE + TABLE.replace(b"</table>", b""),
    TITLE + TABLE.replace(b"</td>", b"</td invalid>"), TITLE + TABLE + b"<table",
    TITLE + TABLE + b"<!-- unclosed", TITLE + b"<template>" + TABLE + b"</template>",
    TITLE + TABLE + b"<table>", TITLE + TABLE + b"<table/>", TITLE + TABLE + b"</table>",
    TITLE + TABLE.replace(b"</td>", SECOND + b"</td>"), TITLE + TABLE * 65,
    TITLE + b"<div>" * 129 + TABLE + b"</div>" * 129,
    TITLE + b"<table>" + b"<tr><td>x</td></tr>" * 5001 + b"</table>",
])
def test_invalid_or_ambiguous_snapshot_fails_on_either_side(invalid):
    for before, after in ((invalid, DOCUMENT), (DOCUMENT, invalid)):
        with pytest.raises(ValueError, match="^Invalid HTML for population comparison$"):
            compare(before, after, "listed")


@pytest.mark.parametrize("scope", ["applicant", "ambiguous_combined", "combined", None])
def test_no_cross_population_match(scope):
    with pytest.raises(ValueError):
        compare(DOCUMENT, DOCUMENT, scope)
