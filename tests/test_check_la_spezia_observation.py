"""Test an exact HTML observation privately, without synthetic release claims."""
from hashlib import sha256
from pathlib import Path

import pytest

from white_list_archive.acquisition.la_spezia_archive_preflight import _HEADER_CONTRACTS


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import check_la_spezia_observation
    return check_la_spezia_observation


def page(n=13):
    headings = "".join(f"<th>{x}</th>" for x in _HEADER_CONTRACTS["applicant"])
    rows = "".join(
        f"<tr><td>Private Example {i}</td><td>Town</td><td></td><td></td>"
        "<td>activity</td><td>01/12/2026</td><td></td></tr>" for i in range(n)
    )
    return ("<!doctype html><html><body><h1>Elenco ditte che hanno richiesto iscrizione"
            f" alla White List</h1><table><tr>{headings}</tr>{rows}</table>"
            "<p>Ultimo aggiornamento 21 dicembre 2026</p></body></html>").encode()


def bind(check, tmp_path, monkeypatch, raw):
    monkeypatch.setattr(check, "DIGEST", sha256(raw).hexdigest())
    monkeypatch.setattr(check, "SIZE", len(raw))
    path = tmp_path / "private-path.html"
    path.write_bytes(raw)
    return path


def test_replay_checks_wrapper_and_outputs_only_a_total(check, tmp_path, monkeypatch, capsys):
    path = bind(check, tmp_path, monkeypatch, page())
    assert check.main([path, "13"]) == 0
    assert capsys.readouterr().out == "la-spezia applicant candidate_keys 13\n"
    assert check.main([path, "12"]) == 1
    path.write_bytes(page().replace(b"doctype", b"DOCTYPE"))
    assert check.main([path]) == 1
    path.write_bytes(page() + b"\n")
    assert check.main([path]) == 1
    result = capsys.readouterr()
    assert not result.out and result.err == "La Spezia application review unavailable or mismatched\n" * 3


@pytest.mark.parametrize("old,new", [
    (b"Private Example 5", b"private example  1"),
    (b"01/12/2026", b"27/12/2026"),
    (b"01/12/2026", b"31/02/2026"),
    (b"21 dicembre", b"22 dicembre"),
    (b"<td>Town", b"<td hidden>Town"),
    (b"<td></td></tr>", b"<td>outcome</td></tr>"),
    (b"hanno richiesto iscrizione", b"iscritte"),
    (b"ragione sociale", b"nome"),
])
def test_any_unresolved_row_or_role_withholds_the_whole_group(check, tmp_path, monkeypatch, old, new):
    path = bind(check, tmp_path, monkeypatch, page().replace(old, new, 1))
    with pytest.raises(ValueError):
        check.verify(path)


def test_no_small_cell_or_partial_result(check, tmp_path, monkeypatch):
    monkeypatch.setattr(check, "COUNT", 9)
    with pytest.raises(ValueError):
        check.verify(bind(check, tmp_path, monkeypatch, page(9)))
