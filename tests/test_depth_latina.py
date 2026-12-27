"""Private paired DOC replay with synthetic cells only."""
from hashlib import sha256
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_latina as m
    return m


def key(i):
    seed = f"01{i:05}123"
    total = sum(sum(map(int, str(int(n) * (1 + j % 2)))) for j, n in enumerate(seed))
    return seed + str(-total % 10)


def row(i):
    return [f"PRIVATE {i}", "Comune di prova", "", key(i), "03/06/2026", "03/06/2027", ""]


def listing():
    header = ["Ragione sociale", "Sede legale", "Sede secondaria", "Codice fiscale",
              "Data di iscrizione", "Data di scadenza", "Aggiornamento in corso"]
    return [field for _ in range(10) for field in [header.copy(), *[row(i) for i in range(10)]]]


def requests():
    header = ["Denominazione", "Codice fiscale", "Data presentazione istanza", "", "", "", ""]
    return [header, *[[f"REQUEST {i}", key(i), "01/01/2026", "", "", "", ""] for i in range(10, 20)]]


@pytest.fixture
def documents(reader, monkeypatch):
    docs = {"listed": b"listing", "applicant": b"requests"}
    pins = {k: (sha256(v).hexdigest(), len(v)) for k, v in docs.items()}
    monkeypatch.setitem(reader.paired.PAIRS, "latina", pins)
    monkeypatch.setattr(reader.paired, "_LATINA_REVIEW_PAIR", pins.copy())
    monkeypatch.setattr(reader, "_PREVIOUS", 10)
    monkeypatch.setattr(reader, "_SHAPES", {"listed": (110, 770, 110, 10), "applicant": (11, 77, 11, 10)})

    def decode(data):
        return (listing(), []) if data == docs["listed"] else (requests(), ["richiedenti"])

    monkeypatch.setattr(reader.word, "_native", decode)
    monkeypatch.setattr(reader.word, "_docbook", decode)
    return list(docs.values())


def test_complete_pair_repeats_are_not_extra_firms(reader, documents, capsys):
    assert reader.diagnostics(*documents) == dict(
        listed=10, applicant=10, listed_rows=110, applicant_rows=11, listed_agree_rows=110,
        sections=10, valid_code=100, complete_dates=100, named=100, listed_repetitions=90,
        listed_excluded_rows=10)
    assert reader.review(*documents) == dict(listed=10, applicant=10, listed_rows=110, applicant_rows=11)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("failure", ["wrong_order", "successor", "prior", "missing", "residual", "no_agreement",
                                     "below_minimum", "conflict"])
def test_fail_closed(reader, documents, monkeypatch, failure, capsys):
    if failure == "wrong_order":
        documents.reverse()
    if failure == "successor":
        documents[0] += b"!"
    if failure == "prior":
        monkeypatch.setattr(reader, "_PREVIOUS", 11)
    if failure == "missing":
        monkeypatch.setattr(reader.word, "_native", lambda raw: ([], []))
    if failure == "residual":
        monkeypatch.setattr(reader.word, "_docbook", lambda raw: (listing() + [row(3)], []))
    if failure == "no_agreement":
        other = listing()
        other[1][1] = "PRIVATE"
        monkeypatch.setattr(reader.word, "_docbook", lambda raw: (other, []))
    if failure in ("below_minimum", "conflict"):
        previous = reader.word._docbook

        def reject(data):
            rows, outside = previous(data)
            if data == documents[1]:
                if failure == "below_minimum":
                    outside.append(key(1))
                else:
                    rows[1][1] = key(1)
            return rows, outside

        monkeypatch.setattr(reader.word, "_docbook", reject)
    with pytest.raises(ValueError, match="^Latina private review failed$"):
        reader.review(*documents)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize(("column", "bad"), [
    (0, "Other"), (1, "Other"), (2, "Other"), (3, key(0).lstrip("0")), (4, "31/02/2026"),
    (5, "23/04/2027"), (6, "Aggiornamento"),
])
def test_bad_repeat_excludes_all_occurrences(reader, column, bad):
    one, two = listing(), listing()
    one[1][column] = two[1][column] = bad
    tables = [([tuple(v) for v in rows], []) for rows in (one, two)]
    result = reader._screen(tables, [(requests(), [])] * 2)
    assert result["listed"] == 9
    assert result["listed_repetitions"] == 81


@pytest.mark.parametrize("kind", ["overlap", "name", "incomplete", "embedded", "short", "unmapped",
                                  "invalid", "expiry", "future", "checksum", "one_reader"])
def test_non_candidate_rows_and_other_role_can_only_veto(reader, kind):
    apps = requests()
    one, two = listing(), listing()
    if kind == "overlap":
        apps[1][1] = key(0)
    if kind == "name":
        apps[1][0] = "Private.0"
    if kind == "incomplete":
        one.append(["", "", key(0)])
        two.append(["", "", ""])
    if kind == "embedded":
        apps[1][1] = "IT " + key(0) + "/1"
    if kind == "short":
        apps[1][1] = key(0).lstrip("0")
    if kind == "one_reader":
        two[1][2] = "unmatched"
    for i in range(1, len(one), 11):
        if kind == "unmapped":
            one[i][2] = two[i][2] = "Other"
        if kind == "invalid":
            one[i][4] = two[i][4] = "03/06-2026"
        if kind == "expiry":
            one[i][5] = two[i][5] = "25/12/2026"
        if kind == "future":
            one[i][4] = two[i][4] = "19/12/2026"
        if kind == "checksum":
            one[i][3] = two[i][3] = "01234567890"
    tables = [([tuple(v) for v in rows], []) for rows in (one, two)]
    result = reader._screen(tables, [(apps, [])] * 2)
    assert result["listed"] == 9
