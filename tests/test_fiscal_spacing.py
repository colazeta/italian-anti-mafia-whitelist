"""Synthetic Pesaro-Urbino replays. No original documents, cloud access or entity links."""
from contextlib import nullcontext
from copy import deepcopy
import json
import logging
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from white_list_archive.publishing import presences
from white_list_archive.semantic import fiscal_audit as fiscal

sys.path.insert(0, str(Path("scripts").resolve()))
import fiscal_spacing as spacing


def selection():
    return json.loads(presences.exports(Path("data/publication"))["presenze.json"])["series"]


def synthetic(n=1):
    stem = f"AAAAAA01A01Z{n:03d}"
    return next(stem + letter for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if fiscal.valid_cf(stem + letter))


BOX = (150, 100, 245, 125)
HEADER = (150, 20, 245, 45)


def words(token, split=11):
    return [(153, 102, 235, 111, token[:split], 0, 0, 0),
            (153, 113, 181, 122, token[split:], 0, 1, 0)]


def test_only_two_intact_physical_lines_are_accepted():
    token = synthetic()
    for split in (11, 12):
        value = token[:split] + "\n" + token[split:]
        a, b = words(token, split)
        assert spacing._cell(value, BOX, HEADER, [b, a]) == token
        for wrong in (" ", "-", "\n\n", "\t", " / "):
            assert spacing._cell(value.replace("\n", wrong), BOX, HEADER, [a, b]) is None
        for altered in ([a], [b], [a, b, a], [a, (*b[:4], "XX", *b[5:])],
                        [a, (*b[:5], *a[5:])], [a, (153, 102, 181, 111, *b[4:])],
                        [a, (145, *b[1:])], [a, (153, 130, 181, 139, *b[4:])]):
            assert spacing._cell(value, BOX, HEADER, altered) is None
        assert spacing._cell(value, BOX, (149, 20, 245, 45), [a, b]) is None
    invalid = token[:-1] + ("B" if token[-1] == "A" else "A")
    assert spacing._cell(invalid[:11] + "\n" + invalid[11:], BOX, HEADER, words(invalid)) is None


def test_real_metadata_but_no_replay_after_source_drift():
    current = selection()
    item, = (r for r in current if r["source_key"] == spacing.SOURCE)
    cfg = spacing._settings(current)
    assert fiscal.key(cfg) == fiscal.key(item)
    assert len(spacing.PAGE_ROWS) == 21 and sum(spacing.PAGE_ROWS) == cfg["expected_source_rows"] == 484
    assert spacing.SIZE == 685269 and item["sha256"] == (
        "7cadfb4d4473f9100691793b0b695d0c71bf93eebf7b7351060b28196dbe149a")
    store = Mock()
    for changed in ([], [item, item], [dict(item, population_scope="listed")],
                    [dict(item, reference_date="2026-09-01")], [dict(item, sha256="0" * 64)]):
        callback, report = spacing.review(store, changed)
        assert callback is None and report["status"] == "held_selection"
    store.read_digest_verified.assert_not_called()
    store.read_digest_verified.return_value = b"unrelated"
    callback, report = spacing.review(store, current)
    assert callback is None and report["status"] == "held_original"


@pytest.fixture
def grid(monkeypatch):
    cfg = spacing._settings(selection())
    raw = b"synthetic pdf"
    cfg["sha256"] = spacing.companies.digest(raw)
    monkeypatch.setattr(spacing, "_settings", lambda current: cfg)
    monkeypatch.setattr(spacing, "SIZE", len(raw))
    monkeypatch.setattr(spacing, "PAGE_ROWS", (2,))
    first = ["Ragione Sociale", "Sede legale", "Codice fiscale / Partita IVA",
             "Data iscrizione", "Scadenza", "", "", "Sezioni", "Aggiornamento"]
    rows = [first, [""] * 9, [""] * 9]
    boxes = [[(10, 20, 84, 45), (84, 20, 150, 45), HEADER] + [None] * 6] * 3
    tokens = [(13, 22, 75, 35, first[0], 0, 0, 0), (152, 22, 244, 35, first[2], 0, 0, 0)]
    source = []
    for i in range(2):
        token = synthetic(i)
        row = [f"Fixture {i}", "Town", token[:11] + "\n" + token[11:], "11/01/2026",
               "10/01/2027", None, None, "I", ""]
        rows.append(row)
        top = 100 + 25 * i
        boxes.append([(10, top, 84, top + 25), (84, top, 150, top + 25), (150, top, 245, top + 25)] + [None] * 6)
        tokens.append((15, top + 3, 73, top + 12, row[0], 0, 0, 0))
        tokens.extend((x, y + 25*i, u, v + 25*i, *rest) for x, y, u, v, *rest in words(token))
        record = spacing.parser._record_from_cells(row, cfg, i + 1)
        source.append(dict(record, parser_name=spacing.parser.PARSER_NAME, parser_version="1"))
    monkeypatch.setattr(spacing, "RECORDS", spacing._digest(source))
    table = SimpleNamespace(extract=lambda: rows, rows=[SimpleNamespace(cells=b) for b in boxes])
    page = SimpleNamespace(rotation=0, width=600, height=800, extract_tables=lambda: [rows],
                           find_tables=lambda: [table], close=lambda: None)
    other = SimpleNamespace(rotation=0, rect=page, get_text=lambda *a, **kw: tokens)
    monkeypatch.setitem(sys.modules, "pdfplumber", SimpleNamespace(
        open=lambda data: nullcontext(SimpleNamespace(pages=[page]))))
    monkeypatch.setitem(sys.modules, "fitz", SimpleNamespace(open=lambda **kw: nullcontext([other])))
    store = Mock()
    store.read_digest_verified.return_value = raw
    return store, cfg, source, tokens, rows, page


def test_apply_only_to_the_bound_active_copy(grid, capsys):
    store, cfg, records, *_ = grid
    scope = fiscal.key(cfg)
    other = dict(records[0], source_key="different")
    groups = {scope: records, fiscal.key(other): [other]}
    original = deepcopy(groups)
    callback, report = spacing.review(store, [])
    assert report == dict(status="checked", rows=2, candidates=2, verified=2, publication_approved=False)
    updated = callback(groups)
    assert callback(groups) == updated and groups == original
    assert updated[fiscal.key(other)] is groups[fiscal.key(other)]
    assert fiscal.measure(records)["unresolved"] == 2
    measured = fiscal.measure(updated[scope])
    assert measured["valid_rows"] == measured["cf_valid"] == 2
    assert measured["confirmed_single"] == measured["vat"] == 0
    assert [dict(row, identifiers=[]) for row in updated[scope]] == records
    assert synthetic(0) not in json.dumps(report)
    for wrong in ([], records[::-1], records[:1], updated[scope], [dict(records[0], name="Altered"), records[1]]):
        with pytest.raises(ValueError, match="edition changed"):
            callback({scope: wrong})
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("failure", ["different_name", "disagreeing_code", "extra_word"])
def test_only_independently_confirmed_cells_survive(grid, failure):
    store, cfg, records, tokens, *_ = grid
    if failure == "extra_word":
        tokens.append((152, 102, 160, 111, "x", 0, 0, 0))
    else:
        n = 2 if failure == "different_name" else 3
        tokens[n] = (*tokens[n][:4], "other", *tokens[n][5:])
    apply, report = spacing.review(store, [])
    assert report["verified"] == 1
    scope = fiscal.key(cfg)
    a, b = apply({scope: records})[scope]
    assert a == records[0] and b["identifiers"] == [synthetic(1)]


def test_bad_heading_drift_geometry_and_private_exceptions_are_isolated(grid, monkeypatch, capsys, caplog):
    store, _, _, tokens, rows, page = grid
    label = tokens.pop(1)
    apply, report = spacing.review(store, [])
    assert apply is None and report["verified"] == 0 and report["first_check"] == "heading"
    tokens.insert(1, label)
    rows[3][0] = "Different"
    assert spacing.review(store, [])[1]["status"] == "held_binding"
    page.rotation = 90
    assert spacing.review(store, [])[1]["status"] == "held_readers"

    def fail(raw, cfg):
        print("Private")
        print("Private", file=sys.stderr)
        logging.error("Private")
        raise ValueError("Private")

    monkeypatch.setattr(spacing, "_read", fail)
    before = logging.root.manager.disable
    callback, report = spacing.review(store, [])
    assert callback is None and report == {"status": "held_readers", "publication_approved": False}
    assert logging.root.manager.disable == before
    assert "Private" not in caplog.text and capsys.readouterr() == ("", "")


def verify_offline_pdf():
    """Additional proof using the protected job's two optional PDF dependencies."""
    import fitz
    import pdfplumber

    current = selection()
    cfg = spacing._settings(current)
    header = ["Ragione Sociale", "Sede Legale", "Codice fiscale / Partita IVA", "Data iscrizione",
              "Data scadenza", "A", "B", "Sezioni", "Aggiornamento"]
    edges = [20, 159, 257, 392, 489, 563, 628, 680, 780, 930]
    ordinal = 0
    with fitz.open() as pdf:
        for count in spacing.PAGE_ROWS:
            page = pdf.new_page(width=970, height=950)
            for x in edges:
                page.draw_line((x, 25), (x, 25 + (3 + count)*30), width=0.6)
            for i in range(count + 4):
                y = 25 + i*30
                page.draw_line((edges[0], y), (edges[-1], y), width=0.6)
                if i == 0:
                    row = header
                elif 3 <= i < count + 3:
                    ordinal += 1
                    if ordinal <= 93:
                        code = synthetic(ordinal)
                        code = code[:11] + "\n" + code[11:]
                    elif ordinal <= 96:
                        code = "Unresolved"
                    else:
                        stem = f"0123456{ordinal:03d}"
                        code = next(stem + d for d in "0123456789" if spacing.companies.valid_number(stem + d))
                    row = [f"Fixture {ordinal}", "Town", code, "11/01/2026", "10/01/2027", "", "", "1", ""]
                else:
                    continue
                for x, text in zip(edges, row):
                    page.insert_text((x + 2, y + 11), text, fontsize=8)
        raw = pdf.tobytes()
    cfg["sha256"] = spacing.companies.digest(raw)
    records, verified, counts = spacing._read(raw, cfg)
    assert len(records) == 484 and len(verified) == counts.total() == 93
    store = Mock()
    store.read_digest_verified.return_value = raw
    with (patch.object(spacing, "_settings", return_value=cfg), patch.object(spacing, "SIZE", len(raw)),
          patch.object(spacing, "RECORDS", spacing._digest(records))):
        apply, report = spacing.review(store, current)
        assert report["verified"] == 93
        scope = fiscal.key(cfg)
        before, after = fiscal.measure(records), fiscal.measure(apply({scope: records})[scope])
        assert (before["unresolved"], after["unresolved"]) == (96, 3)
        assert (before["valid_rows"], after["valid_rows"]) == (388, 481)
        assert before["confirmed_single"] == after["confirmed_single"] == 388
        assert before["vat"] == after["vat"] == 0
        print("Synthetic PDF", pdfplumber.__version__, fitz.VersionBind, report)


if __name__ == "__main__":
    verify_offline_pdf()


def test_protected_replay_does_not_log_private_callbacks_or_share_their_scope(monkeypatch, capsys):
    import json
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    from white_list_archive.semantic.brescia_replay import _fiscal_reviews
    import fiscal_residual
    import fiscal_spacing

    class Private:
        def __repr__(self):
            raise AssertionError("Private callback")

        def __call__(self, _):
            raise AssertionError("Cannot run a private callback without bound rows")

    cf, grid = Private(), Private()
    spacing_report = dict(publication_approved=False, rows=484, candidates=93, verified=3, status="checked")
    series = {s: dict(verified=0, rows=500, unresolved_before=20) for s in fiscal_residual.PINS}
    series[next(iter(series))].update(verified=1, rows=521, unresolved_before=24)
    grid_report = dict(publication_approved=False, focus={}, series=series, verified=1, unverified_series=0)
    monkeypatch.setattr(fiscal_spacing, "review", lambda *_: (cf, spacing_report))
    monkeypatch.setattr(fiscal_residual, "review", lambda *a, **k: (grid, grid_report))
    checks, held = _fiscal_reviews(None, [], "synthetic", [])
    assert not held
    assert checks == [({fiscal_spacing.SOURCE}, cf, 3), (set(fiscal_residual.PINS), grid, 1)]
    assert not checks[0][0].intersection(checks[1][0])
    assert [json.loads(row[row.index("{"):]) for row in capsys.readouterr().out.splitlines()] == [
        spacing_report, grid_report]
    monkeypatch.setattr(fiscal_spacing, "review", lambda *_: (None, {"status": "held_readers"}))
    assert _fiscal_reviews(None, [], "synthetic", []) == (checks[1:], ["spacing"])


@pytest.mark.parametrize("drift,blocked,credits", [
    ("none", [], 2), ("spacing_count", ["spacing"], 1), ("spacing_missing", ["spacing"], 1),
    ("residual_count", ["residual-balance"], 1), ("residual_before", ["residual-series"], 1),
    ("residual_missing", ["residual-series"], 1), ("focus", ["residual-focus"], 2),
    ("old", [], 1), ("missing_original", ["spacing"], 1), ("bad_approval", ["residual-balance"], 1),
])
def test_controlled_reviews_do_not_replace_raw_rows_or_accept_missing_proof(monkeypatch, drift, blocked, credits):
    import fiscal_residual
    from white_list_archive.semantic.brescia_replay import _fiscal_reviews

    first = dict(status="checked", publication_approved=False, rows=484, candidates=93, verified=2)
    if drift == "spacing_count":
        first["candidates"] -= 1
    if drift in {"spacing_missing", "old", "missing_original"}:
        first = dict(status="held_original" if drift == "missing_original" else "held_selection",
                     publication_approved=False)
    series = {s: dict(verified=1, rows=500, unresolved_before=20) for s in fiscal_residual.PINS}
    first_key = next(iter(series))
    series[first_key].update(rows=521, unresolved_before=4 * 6 - (drift == "residual_before"))
    if drift == "residual_missing":
        series[first_key] = dict(unverified=True, gate="original")
    focus = {s: dict(rows=1190, unresolved=137) for s in fiscal_residual.FOCUS}
    focus[next(iter(focus))]["unresolved"] = 136 - (drift == "focus")
    report = dict(publication_approved=drift == "bad_approval", focus=focus, series=series,
                  unverified_series=int(drift == "residual_missing"),
                  verified=5 - (drift in {"residual_count", "residual_missing"}))
    monkeypatch.setattr(spacing, "review", lambda *a: (Mock(), first))
    monkeypatch.setattr(fiscal_residual, "review", lambda *a, **k: (Mock(), report))
    checks, held = _fiscal_reviews(None, [], None, [], strict=drift not in {"old", "missing_original"})
    assert held == blocked and len(checks) == credits
    assert len(set.union(*(a for a, _, _ in checks))) == sum(len(a) for a, _, _ in checks)


@pytest.mark.parametrize("drift,blocked", [
    ("none", []), ("pdf", ["pdf-literals"]), ("size", ["display"]),
    ("changed", ["display", "pdf-literals"]), ("skip", []),
])
def test_unresolved_documents_are_diagnostics_only(monkeypatch, drift, blocked, capsys):
    import fiscal_display
    import fiscal_pdf_literals
    from white_list_archive.semantic.brescia_replay import _fiscal_diagnostics

    pdf = dict(unverified_cases=0, unverified_series=0, series={str(i): {} for i in range(6)},
               unresolved=821, observations=7140, occurrences=870, documents=15, pages=507,
               same_glyphs=820, review=int(drift != "pdf"), publication_approved=False,
               census_changed=drift == "changed")
    sheet = dict(expected=137, unverified=0, reviewed=137, series={str(i): {} for i in range(9-(drift == "size"))},
                 corrections=int(drift == "changed"), display_verified=0, publication_approved=False)
    monkeypatch.setattr(fiscal_display, "review", lambda *a, **k: sheet)
    monkeypatch.setattr(fiscal_pdf_literals, "run", lambda *a: pdf)
    msg = "" if drift == "skip" else "[fiscal-display] [pdf-literals]"
    assert _fiscal_diagnostics(msg, None, None, [], []) == blocked
    out = capsys.readouterr().out
    assert ("Fiscal display" in out) == ("Fiscal PDF literals" in out) == bool(msg)
