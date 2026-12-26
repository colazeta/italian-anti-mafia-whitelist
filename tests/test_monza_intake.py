"""Synthetic grids only."""
from copy import deepcopy
import json

import pytest

from white_list_archive.acquisition import monza_intake as m

HEADER = ("Nome", "Sede", "Codice", "Settori", "Dataistanzadiiscrizione",
          "Dataistanzadipermanenza", "Datadiiscrizione")


def grid():
    pages = [[(HEADER, HEADER)] for _ in range(220)]
    for i in range(421):
        key = next(x for j in range(10) if m.valid_number(x := f"{1234567800 + i:010}{j}"))
        row = (f"TEST{i}", "LOCALITY", key, "SECTION", "12/09/2026", "",
               "" if i < 56 else "01/10/2026")
        pages[i % 220].append((row, row))
    return pages


def change(side, i, value):
    row = list(side)
    row[i] = value
    return tuple(row)


def test_combined_grid_agreement_and_global_collisions():
    pages = grid()
    out = m._summary(pages)
    assert out["candidate_keys"] == 56 and out["population_reproduced"]
    assert out["status"] == "diagnostic_only"
    assert not any(s in json.dumps(out) for s in ("TEST", "LOCALITY", "SECTION", "12345678"))
    # One competing code and one competing name from already-listed rows.
    a, b = pages[101][1]
    pages[101][1] = (a, change(b, 2, pages[0][1][0][2]))
    a, b = pages[102][1]
    pages[102][1] = (change(a, 0, pages[1][1][0][0] + "."), b)
    for i, d in enumerate(("31/02/2026", "14/11/2026", "31/12/2011", "12/12/25"), 2):
        bad = change(pages[i][1][0], 4, d)
        pages[i][1] = (bad, bad)
    assert m._summary(pages)["candidate_keys"] == 50
    for i in range(7, 54):
        bad = change(pages[i][1][0], 2, "00000000000")
        pages[i][1] = (bad, bad)
    assert "candidate_keys" not in m._summary(pages)


@pytest.mark.parametrize("reason", ["wrong_role", "shift", "renewal", "listing", "lost", "more", "header"])
def test_disagreement_with_independent_census_holds_entire_count(reason):
    pages = grid()
    a, b = pages[0][1]
    if reason == "wrong_role":
        h = change(HEADER, 5, "Nuovaiscrizione")
        pages[-1][0] = (h, h)
    elif reason == "shift":
        pages[0][1] = (a, change(b, 2, ""))
    elif reason in ("renewal", "listing"):
        r = change(a, 5 if reason == "renewal" else 6, "01/10/2026")
        pages[0][1] = (r, r)
    elif reason == "lost":
        pages.pop()
    elif reason == "more":
        pages[0].append((a, b))
    else:
        pages[-1][0] = (HEADER, change(HEADER, 0, "Other"))
    out = m._summary(pages)
    assert not out["population_reproduced"] and not out["threshold_met"]
    assert "candidate_keys" not in out


def test_exact_landing_receipt_and_timing(monkeypatch):
    with pytest.raises(ValueError):
        m.profile(b"%PDF-1.6")
    monkeypatch.setattr(m, "profile", lambda data: {"verified": True})
    pages = {m.PAGE: {m.URL}}
    receipt = {"sha256": m._MONZA_SECTIONS, "byte_size": m.SIZE}
    report = {"authority_key": "monza-e-della-brianza", "checked_at": "A", "document_observations": {
        m.URL: {"landing_page": m.PAGE, "first_seen_at": m.FIRST, "last_seen_at": "A"}}}
    assert m.review(report, pages, m.URL, receipt, b"") == {"verified": True}
    for key in ("first_seen_at", "last_seen_at", "landing_page"):
        wrong = deepcopy(report)
        wrong["document_observations"][m.URL][key] = "changed"
        with pytest.raises(ValueError):
            m.review(wrong, pages, m.URL, receipt, b"")
    for item in (dict(receipt, byte_size=m.SIZE+1), dict(receipt, sha256="0"*64)):
        with pytest.raises(ValueError):
            m.review(report, pages, m.URL, item, b"")
    with pytest.raises(ValueError):
        m.review(report, {m.PAGE: set()}, m.URL, receipt, b"")
