"""Private Siena table replay. Synthetic values only. No external conversion."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from xml.sax.saxutils import escape
from zipfile import ZipFile

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_siena as m
    return m


def key(i):
    seed = f"01{i:05}123"
    total = sum(sum(map(int, str(int(n) * (1 + j % 2)))) for j, n in enumerate(seed))
    return seed + str(-total % 10)


def rows():
    return [("Ragione sociale", "Sede legale", "Codice fiscale / partita IVA",
             "Attività", "Data di presentazione dell'istanza", "Note"),
            *[(f"PRIVATE {i:02}", "Comune di prova", key(i), "Prova", "10/12/2026", "") for i in range(17)]]


def native(values):
    return values, ["Elenco imprese richiedenti"], [[row[0]] for row in values]


def secondary(values):
    return values, ["Elenco imprese richiedenti"]


def substitute(values, i, j, text):
    row = list(values[i])
    row[j] = text
    values[i] = tuple(row)


def odt(source, *, before="", inside="", custom=""):
    xml = ["""<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
             xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
             xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0">
             <office:body><office:text><text:p>Elenco imprese richiedenti</text:p>""", before, "<table:table>"]
    for row in source:
        xml.append("<table:table-row>")
        for cell in row:
            xml.append(f"<table:table-cell{custom}><text:p>{escape(cell)}</text:p></table:table-cell>")
        xml.append(inside + "</table:table-row>")
    xml.append("</table:table></office:text></office:body></office:document-content>")
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("content.xml", "".join(xml).encode())
    return buffer.getvalue()


@pytest.fixture
def documents(reader, monkeypatch):
    docs = dict(listed=b"%PDF-synthetic", applicant=b"synthetic DOC")
    pins = {k: ("", sha256(v).hexdigest(), len(v), "", v[:3]) for k, v in docs.items()}
    monkeypatch.setattr(reader.audit, "PINS", pins)
    monkeypatch.setattr(reader, "_listing", lambda _: (dict(candidate_keys=14, physical_rows=493), []))
    monkeypatch.setattr(reader, "_doc_native", lambda _: native(rows()))
    monkeypatch.setattr(reader, "_writer", lambda _: reader._odt(odt(rows())))
    return list(docs.values())


def test_complete_with_prior_and_no_individual_output(reader, documents, capsys):
    info = reader.diagnostics(*documents)
    assert all(type(v) is int for v in info.values())
    assert info["doc_roles"] == 2 and info["applicant_agree_rows"] == 18
    assert info["doc_complete_rows"] == info["doc_body_rows"] == info["valid_code"] == 17
    assert reader.review(*documents) == dict(listed=14, listed_rows=493, applicant=17, applicant_rows=18)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("failure", ["digest", "order", "pdf", "rows", "one_cell", "reader", "unsupported"])
def test_failed_checks_are_private(reader, documents, failure, monkeypatch, capsys):
    if failure == "digest":
        documents[1] += b"!"
    elif failure == "order":
        documents.reverse()
    elif failure == "pdf":
        monkeypatch.setattr(reader, "_listing", lambda _: (dict(candidate_keys=13, physical_rows=493), []))
    elif failure == "rows":
        monkeypatch.setattr(reader, "_writer", lambda _: secondary(rows()[:-1]))
    elif failure == "one_cell":
        data = rows()
        substitute(data, 10, 4, "11/12/2026")
        monkeypatch.setattr(reader, "_writer", lambda _: secondary(data))
    elif failure == "reader":
        def error(_):
            raise RuntimeError("PRIVATE")
        monkeypatch.setattr(reader, "_writer", error)
        assert not reader.diagnostics(*documents)["doc_reader_ready"]
    else:
        monkeypatch.setattr(reader, "_doc_native", lambda _: native([]))
    with pytest.raises(ValueError, match="^Siena private review failed$"):
        reader.review(*documents)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize(("i", "j", "bad"), [
    (0, 0, "Numero"), (0, 4, "Data iscrizione"), (0, 4, "Data di rinnovo"),
    (0, 3, "Data richiesta"), (0, 5, "Permanenza"), (1, 0, "Omissis"),
    (1, 1, ""), (1, 2, key(2)), (1, 0, "Private.02"), (1, 2, "01234567890"),
    (1, 2, "00000000000"), (1, 2, key(0).lstrip("0")), (1, 4, "20/12/2026"),
    (1, 4, "01/01/2011"), (1, 4, "31/02/2026"), (1, 4, ""), (1, 5, "Esito"),
    (1, 3, "Aggiornamento in corso"), (1, 5, "Cancellazione"),
])
def test_one_unverified_row_holds_the_entire_small_group(reader, i, j, bad):
    values = rows()
    substitute(values, i, j, bad)
    assert reader._screen(native(values), secondary(values), [])["applicant"] == 0


@pytest.mark.parametrize("veto", [[key(1)], [key(1).lstrip("0")], ["otherprivate02text"]])
def test_no_cross_role_matches(reader, veto):
    info = reader._screen(native(rows()), secondary(rows()), veto)
    assert info["doc_overlap_rows"] == 1 and not info["applicant"]


def test_native_first_cell_reconciliation_requires_whole_paragraphs(reader):
    values = rows()
    substitute(values, 0, 0, "sociale")
    primary = native(values)
    primary[2][0] = ["Elenco", "Ragione", "sociale"]
    assert reader._screen(primary, secondary(rows()), [])["applicant"] == 17
    primary[2][0] = ["Elenco", "Altra Ragione", "sociale"]
    assert not reader._screen(primary, secondary(rows()), [])["applicant"]


def test_only_applicant_headings(reader):
    for heading in ("Elenco imprese iscritte", "Elenco delle imprese", "Richiedenti iscritte"):
        values = reader._screen(native(rows()), (rows(), [heading]), [])
        assert values["doc_roles"] == 1 and not values["applicant"]


def test_unkeyed_address_table_needs_full_orthogonal_evidence(reader):
    data = [r[:2] + r[3:] for r in rows()]
    assert reader._screen(native(data), secondary(data), [])["applicant"] == 17
    substitute(data, 2, 1, "")
    assert not reader._screen(native(data), secondary(data), [])["applicant"]


@pytest.mark.parametrize("variant", [
    {"custom": ' table:formula="x"'},
    {"custom": ' table:number-columns-repeated="2"'},
    {"inside": '<table:covered-table-cell><text:p>hidden</text:p></table:covered-table-cell>'},
    {"before": '<text:tracked-changes/>'},
    {"before": '<office:annotation/>'},
])
def test_refuse_dynamic_or_unresolved_odt_cells(reader, variant):
    with pytest.raises(ValueError):
        reader._odt(odt(rows(), **variant))


def test_writer_uses_disposable_private_profile_without_environment(reader, monkeypatch):
    captured = []
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic")
    monkeypatch.setattr(reader.shutil, "which", lambda binary: "/usr/bin/libreoffice")

    def convert(command, *, cwd, env, **kwargs):
        path = Path(cwd)
        captured.append(path)
        security = (path / "profile/user/registrymodifications.xcu").read_text()
        assert "DisableMacrosExecution" in security and "MacroSecurityLevel" in security
        assert "AWS_SECRET_ACCESS_KEY" not in env and env["HOME"] == env["TMPDIR"] == cwd
        assert "--headless" in command and "-env:UserInstallation=" + (path / "profile").as_uri() in command
        assert (path / "source.doc").read_bytes() == b"synthetic"
        (path / "source.odt").write_bytes(odt(rows()))
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(reader.subprocess, "run", convert)
    assert reader._writer(b"synthetic") == secondary(rows())
    assert len(captured) == 1 and not captured[0].exists()


def test_native_recounts_word_delimiters_and_keeps_raw_first_paragraphs(reader, monkeypatch):
    from struct import pack_into

    primary = bytearray(512)
    values = rows()
    substitute(values, 0, 0, "sociale")
    fields = rows()
    substitute(fields, 0, 0, "Elenco imprese richiedenti\rRagione\rsociale")
    story = "".join("\x07".join(r) + "\x07\x07" for r in fields) + "\r"
    pack_into("<I", primary, 48, len(story))
    pack_into("<II", primary, 38 + 8 * 33, 100, 50)
    monkeypatch.setattr(reader.word, "_streams", lambda raw: (primary, b"table", b"data"))
    monkeypatch.setattr(reader.word, "_read_streams", lambda *a: (values, ["Elenco imprese richiedenti"]))

    def pieces(code, table, offset, length, count):
        assert (offset, length, count) == (100, 50, len(story))
        yield 0, 1, story
    monkeypatch.setattr(reader.word, "_pieces", pieces)
    left = reader._doc_native(b"synthetic")
    assert left[2][0] == ["Elenco imprese richiedenti", "Ragione", "sociale"]
    assert reader._screen(left, secondary(rows()), [])["applicant"] == 17
    substitute(values, 1, 2, key(17))
    with pytest.raises(ValueError):
        reader._doc_native(b"synthetic")


def test_literal_fiscal_code_requires_permitted_column_and_no_veto(reader):
    values = rows()
    for i, code in enumerate(("XXXXXX00A01X001O", "XXXXXX00A71X001V"), 1):
        substitute(values, i, 2, code)
        substitute(values, i, 5, "Avvio del procedimento in data 11/12/2026")
    result = reader._screen(native(values), secondary(values), [])
    assert result["applicant"] == result["valid_code"] == 17
    assert (result["doc_code11"], result["doc_code16"], result["doc_note_start"]) == (15, 2, 2)
    assert not reader._screen(native(values), secondary(values), ["xxxxxx00a71x001v"])["applicant"]
    substitute(values, 0, 2, "Partita IVA")
    result = reader._screen(native(values), secondary(values), [])
    assert result["doc_id_cf"] == result["applicant"] == 0
    assert result["doc_id_vat"] == 1 and result["valid_code"] == 15


def test_literal_checksum_omocodia_and_calendar(reader):
    assert reader._fiscal("XXXXXX00A01X00LS")
    for bad in ("XXXXXX00A01X00LP", "XXXXXX00A01X001A", "XXXXXX00C00X001T", "XXXXXX00B30X001R",
                "XXXXXX00A40X001T", "XXXXXX00L72X001D", "XXXXXX00A01X001o", "XXXXXX 00A01X001O"):
        assert not reader._fiscal(bad)


@pytest.mark.parametrize(("note", "kind", "accept"), [
    ("Prima istanza di iscrizione", "first", True),
    ("Domanda per la prima iscrizione", "first", True),
    ("Istruttoria in corso", "pending", True),
    ("In fase di istruttoria", "pending", True),
    ("Istanza in istruttoria", "pending", True),
    ("Avvio del procedimento", "start", True),
    ("comunicazione di avvio del procedimento del 10/12/2026", "start", True),
    ("Avvio del procedimento del 09/12/2026", "unknown", False),
    ("Avvio del procedimento del 20/12/2026", "unknown", False),
    ("Revoca", "blocked", False),
    ("Avvio del procedimento di rinnovo", "blocked", False),
    ("Istanza di prima iscrizione respinta", "unknown", False),
    ("Non in istruttoria", "unknown", False),
    ("In corso", "unknown", False),
    ("Iscritta", "unknown", False),
])
def test_whole_procedural_phrase(reader, note, kind, accept):
    values = rows()
    for i in range(1, len(values)):
        substitute(values, i, 5, note)
    counts = reader._screen(native(values), secondary(values), [])
    assert counts["doc_status_headers"] == counts["doc_note_distinct"] == 1
    assert counts["doc_note_" + kind] == 17 and counts["no_note"] == 0
    assert counts["applicant"] == (17 if accept else 0)


def test_separate_blank_partial_mixed_invalid_and_ambiguous_notes(reader):
    grid = rows()
    for i, cell in enumerate(("", key(1)[1:], key(2) + " / " + key(3), "00000000000"), 1):
        substitute(grid, i, 2, cell)
    report = reader._screen(native(grid), secondary(grid), [])
    assert report["applicant"] == 0 and report["doc_code11"] == 13
    assert all(report["doc_code_" + k] == 1 for k in ("blank", "partial", "mixed", "invalid"))
    grid = rows()
    substitute(grid, 0, 3, "Stato")
    result = reader._screen(native(grid), secondary(grid), [])
    assert result["doc_status_headers"] == 2 and result["applicant"] == 0


def test_even_one_blank_body_row_holds_the_pinned_group(reader):
    values = rows()
    values[1] = ("",) * len(values[1])
    assert not reader._screen(native(values), secondary(values), [])["applicant"]
