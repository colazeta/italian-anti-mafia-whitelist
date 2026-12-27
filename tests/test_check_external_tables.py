"""Offline synthetic fixtures. No network, private URLs or original records."""
from html import escape
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

import pytest


@pytest.fixture
def check(monkeypatch):
    spec = spec_from_file_location("external_tables", Path(__file__).parents[1] / "scripts/check_external_tables.py")
    m = module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m.time, "sleep", lambda _: None)
    monkeypatch.setattr(m, "HTTPSConnection", lambda *a, **k: pytest.fail("unexpected network"))
    return m


def links(*urls):
    return "".join(f'<a href="{escape(url)}">link</a>' for url in urls).encode()


def table(rows):
    return ("<table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>"
                                for row in rows) + "</table>").encode()


@pytest.fixture
def sheets(check, monkeypatch):
    urls = [f"https://docs.google.com/spreadsheets/d/test{i}/edit?gid={i}" for i in range(2)]
    monkeypatch.setattr(check, "SHEETS", tuple(check._hash(u.encode()) for u in urls))
    pages = {check.LANDING.format("sondrio"): links(*urls)}
    for i, url in enumerate(urls):
        title = ["Elenco imprese richiedenti accesso white list prefettura Sondrio",
                 "Elenco ditte iscritte alla white list della Prefettura di Sondrio"][i]
        header = ["", title + " Ragione sociale", "Sede legale", "", "", "data presentazione istanza"]
        header[4-i] = "Codice fiscale/partita iva"
        if i:
            header[4:6] = ["Data richiesta iscrizione/rinnovo", "Data scadenza"]
        width = (30, 40)[i]
        row = ["", "PRIVATE"] + [""] * (width - 2)
        pages[url.replace("/edit?", "/gviz/tq?tqx=out:html&")] = table([header + [""] * (width - 6), row])
    monkeypatch.setattr(check, "_download", lambda url, pdf: pages[url])
    return pages


def test_acquire_and_replay_bind_all_bytes_and_order(check, sheets, tmp_path, monkeypatch, capsys):
    folder = tmp_path / "capture"
    args = ["sondrio", str(folder)]
    assert check.main(args + ["--acquire"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["files"] == 6 and report["status"] == "diagnostic_only"
    assert folder.stat().st_mode & 0o077 == 0
    assert "PRIVATE" not in (folder / "manifest.json").read_text()
    monkeypatch.setattr(check, "_download", lambda *a: pytest.fail("unexpected network"))
    replay = args + ["--replay", report["receipt"]]
    assert check.main(replay) == 0
    assert json.loads(capsys.readouterr().out) == report
    assert check.main(args + ["--acquire"]) == 1
    assert check.main(args + ["--replay", "0" * 64]) == 1
    (folder / "001.bin").write_bytes((folder / "002.bin").read_bytes())
    assert check.main(replay) == 1
    assert "PRIVATE" not in capsys.readouterr().out


@pytest.mark.parametrize("change", ["target", "role", "unstable", "shape", "failure"])
def test_failed_capture_prints_no_cells_and_has_no_receipt(check, sheets, tmp_path, monkeypatch, capsys, change):
    url = list(sheets)[1]
    if change == "target":
        sheets[check.LANDING.format("sondrio")] = links("https://example.invalid/")
    if change == "role":
        sheets[url] = sheets[url].replace(b"richiedenti", b"iscritte")
    if change == "shape":
        sheets[url] = sheets[url].replace(b"<td></td>", b"", 1)
    if change in ("failure", "unstable"):
        def get(target, pdf):
            if change == "failure":
                print("PRIVATE")
                raise ValueError("PRIVATE")
            result = sheets[target]
            sheets[url] = sheets[url].replace(b"PRIVATE", b"OTHER") if target == url else sheets[url]
            return result
        monkeypatch.setattr(check, "_download", get)
    folder = tmp_path / "capture"
    assert check.main(["sondrio", str(folder), "--acquire"]) == 1
    assert json.loads(capsys.readouterr().out) == {"authority": "sondrio", "status": "unverified"}
    assert not (folder / "manifest.json").exists()


@pytest.mark.parametrize("change", ["none", "missing", "drift", "other_reader"])
def test_varese_all_sections_twice_and_warning(check, monkeypatch, change):
    landing = check.LANDING.format("varese")
    index = check.VA + "wl_consulta.php"
    sections = [check.VA + f"wl_sezioniPdf.php?sez={i}" for i in range(1, 11)]
    calls = []

    def get(url, pdf=False):
        if url == landing:
            return links(index)
        if url == index:
            return b"Servizio momentaneamente sospeso" + links(*sections[:9 if change == "missing" else 10])
        assert pdf
        calls.append(url)
        return b"CHANGED" if change == "drift" and len(calls) == 20 else b"GRID"

    monkeypatch.setattr(check, "_section", lambda raw, i: [(raw, b"OTHER" if change == "other_reader" else raw)])
    if change in ("missing", "drift"):
        with pytest.raises(ValueError):
            check.survey("varese", get)
    else:
        report = check.survey("varese", get)
        assert calls == sections * 2 and report["suspension_notice"]
        assert report["reader_disagreement"] == (change == "other_reader")


@pytest.mark.parametrize("change", ["none", "page", "bookend", "sector"])
def test_salerno_pagination_totals_and_bookends(check, change):
    first = check.SA + "elencorichiedenti.php"
    index = check.SA + "elencosettori.php"
    urls = [first + f"?action=getfirms&page={i}" for i in (1, 2)]
    sectors = [check.SA + f"elencoditteiscritte.php?action=getfirms&settore={i}" for i in range(3, 13)]
    pages = {check.LANDING.format("salerno"): links(first, index), index: links(*sectors)}
    rows = [["PRIVATE"] * 7]
    sh = ["Ragione sociale", "Sede legale", "Sede secondaria", "P.IVA o Cod. Fisc.",
          "Data iscrizione", "Data scadenza", "In Agg."]
    ah = [sh[3], *sh[:3], "Data prima istanza", "Stato attuale", "Attività"]
    for url in sectors:
        pages[url] = b"elenco contiene 1 righe" + table([sh] + rows)
    pages[first] = b"elenco contiene 41 righe" + table([ah] + rows * 40) + links(*urls)
    pages[urls[-1]] = b"elenco contiene 41 righe" + table([ah] + rows) + links(*urls)
    if change == "page":
        pages[urls[-1]] = pages[urls[-1]].replace(b"41", b"42")
    if change == "sector":
        pages[sectors[-1]] = pages[sectors[-1]].replace(b"1 righe", b"2 righe")

    def get(url):
        raw = pages[url]
        if change == "bookend" and url == first:
            pages[url] = raw.replace(b"PRIVATE", b"OTHER")
        return raw

    if change == "none":
        assert check.survey("salerno", get) == {"applicant_pages": 2, "sectors": 10}
    else:
        with pytest.raises(ValueError):
            check.survey("salerno", get)


def test_isolated_review_discards_all_temporary_files_and_untrusted_output(tmp_path, monkeypatch, capsys):
    spec = spec_from_file_location("survey", Path(__file__).parents[1] / "scripts/survey_external_tables.py")
    m = module_from_spec(spec)
    spec.loader.exec_module(m)
    folders = []

    def call(key, path, *args):
        folders.append(path.parent)
        if args == ("--acquire",):
            path.mkdir()
            (path/"001.bin").write_bytes(b"PRIVATE")
        else:
            assert args == ("--replay", "PRIVATE")
            assert (path/"001.bin").read_bytes() == b"PRIVATE"
        if key == "varese":
            return None
        return dict(authority=key, status="diagnostic_only", receipt="PRIVATE", notes="PRIVATE",
                    files=1 if key=="sondrio" or args[0]=="--acquire" else 2)

    monkeypatch.setattr(m, "_call", call)
    assert m.main(["all"]) == 1
    out = capsys.readouterr().out
    assert "PRIVATE" not in out
    assert all(not path.exists() for path in folders)
    assert [json.loads(line) for line in out.splitlines()] == [
        dict(authority="sondrio", status="diagnostic_only", replay_verified=True, files=1),
        dict(authority="varese", status="unverified", files_checked=1),
        dict(authority="salerno", status="reader_error"),
    ]
