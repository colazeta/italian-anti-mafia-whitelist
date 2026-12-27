"""Only synthetic cells and opaque bytes."""
from hashlib import sha256
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import depth_rovigo as subject


def _key(i):
    seed = f"01{i:05}123"
    total = sum(sum(map(int, str(int(n) * (1 + j % 2)))) for j, n in enumerate(seed))
    return seed + str(-total % 10)


def _grid():
    rows = [("Indice", "Test") + ("",) * (8 if i < 2 else 7) for i in range(5)]
    rows.append(("Ragione sociale", "Sede legale", "Sede secondaria", "Codice fiscale",
                 "Categoria richiesta", "Data presentazione istanza", "Note"))
    rows.extend((f"Ditta sintetica {i:03}", "Sede fittizia", "", _key(i), "I", "21/12/2026", "")
                for i in range(42))
    return rows, ["Prefettura di Rovigo", "Elenco ditte richiedenti"]


def _set(grid, i, column, value):
    row = list(grid[0][i + 6])
    row[column] = value
    grid[0][i + 6] = tuple(row)


@pytest.fixture
def pair(monkeypatch):
    docs = (b"example-1", b"example-2")
    monkeypatch.setattr(subject.word, "_DEC21_PINS", {
        k: (sha256(v).hexdigest(), len(v)) for k, v in zip(("listed", "applicant"), docs)})
    monkeypatch.setattr(subject, "_legacy", lambda *_: [])
    monkeypatch.setattr(subject.word, "_native", lambda _: _grid())
    monkeypatch.setattr(subject, "_writer", lambda _: _grid())
    return docs


def test_pinned_pair(pair, capsys):
    assert subject.review(*pair) == dict(listed=285, applicant=42, listed_rows=297, applicant_rows=48)
    assert all(type(v) is int for v in subject.diagnostics(*pair).values())
    for docs in ((pair[1], pair[0]), (pair[0], b"example-3"), (b"x", pair[1])):
        with pytest.raises(ValueError, match="Rovigo private review failed"):
            subject.review(*docs)
    assert capsys.readouterr() == ("", "")


def test_disagreement_and_duplicate_from_held_row():
    grid = _grid()
    _set(grid, 1, 3, _key(2))
    result = subject._screen(_grid(), grid, [subject._token("Ditta sintetica 003"), _key(4)])
    assert result["applicant_agree_rows"] == 41
    assert (result["doc_duplicate_rows"], result["doc_overlap_rows"], result["applicant"]) == (1, 2, 38)


def test_dates_status_checksum_and_threshold():
    grid = _grid()
    for i, (column, bad) in enumerate(((3, "00000000000"), (5, "31/11/2026"), (5, "22/12/2026"),
                                       (4, "Rinnovo"), (6, "incerta"), (1, ""), (5, "21/12/26"))):
        _set(grid, i, column, bad)
    assert subject._screen(grid, grid, [])["applicant"] == 35
    for i in range(7, 33):
        _set(grid, i, 6, "Sospesa")
    assert subject._screen(grid, grid, [])["applicant"] == 0


def test_header_body_and_roles():
    for i in range(5):
        grid = _grid()
        if i == 0:
            grid[0].pop()
        elif i == 1:
            grid[1].pop()
        elif i == 2:
            _set(grid, -1, 5, "Data iscrizione")
        elif i == 3:
            grid[1].append(_key(1))
        else:
            grid[0][7] += ("",)
        assert subject._screen(_grid(), grid, [])["applicant"] == 0


def test_failed_reader_never_promotes(pair, monkeypatch, capsys):
    def failed(*_):
        print("private")
        raise ValueError("private")
    monkeypatch.setattr(subject, "_writer", failed)
    result = subject.diagnostics(*pair)
    assert (result["doc_reader_ready"], result["applicant"], result["listed"]) == (0, 0, 285)
    with pytest.raises(ValueError, match="^Rovigo private review failed$"):
        subject.review(*pair)
    monkeypatch.setattr(subject, "_legacy", failed)
    with pytest.raises(ValueError, match="^Rovigo private review failed$"):
        subject.diagnostics(*pair)
    assert capsys.readouterr() == ("", "")


def test_preserve_exact_legacy(monkeypatch):
    monkeypatch.setattr(subject.baseline, "verify", lambda *_: 284)
    with pytest.raises(ValueError):
        subject._legacy(b"left", b"right")
