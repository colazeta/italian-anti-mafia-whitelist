"""Verona applicant audit. Two synthetic grids and no PDF or network access."""
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from white_list_archive.publishing import companies, presences
from white_list_archive.semantic.fiscal_audit import measure

sys.path.insert(0, str(Path("scripts").resolve()))
import check_verona_observation as check
import fiscal_final as final


def selected():
    series = json.loads(presences.exports(Path("data/publication"))["presenze.json"])["series"]
    item, = (s for s in series if s["authority_key"] == "verona")
    return item


def number(i):
    stem = f"0123456{i:03d}"
    return next(stem + digit for digit in "0123456789" if companies.valid_number(stem + digit))


def grids(index, change):
    """Match the 269 progressive numbers, 3 missing cells and last-page legend."""
    left, right, words = [], [], []
    top = 108.3 if index else 205.6
    if not index:
        words.append(dict(text="RICHIEDENTI", x0=10, x1=15, top=5, bottom=15))
    for j in range(check._ROWS[index] + (index == 0)):
        cells = [(x, top, y, top + 25) for x, y in zip(check._X, check._X[1:])]
        n = sum(check._ROWS[:index]) + j + bool(index)
        if not n:
            left.append((check._HEADER, cells))
            right.append((check._HEADER, cells))
        else:
            words.append(dict(text=str(n), x0=28, x1=36, top=top + 8, bottom=top + 15))
            # Keep eligible rows on every page, including the last.
            eligible = n <= 266 and (n == 5 or n % 5 != 0)
            rank = n - n // 5 + (n >= 5)
            code = ("IT" if rank <= 212 else "") + number(rank if eligible else n + 300)
            row = [str(n), f"Fixture {n}", "Town", code, "Activity",
                   "21/12/2026" if eligible else "23/12/2026"]
            other = row.copy()
            if n == 1 and change:
                row[3], other[3] = change
            right.append((other, cells))
            boxes = cells.copy()
            if n >= 267:
                missing = 3 if n < 269 else 4
                row[missing] = boxes[missing] = None
            left.append((row[bool(index):], boxes[bool(index):]))
        top += 25

    def table(items):
        return SimpleNamespace(rows=[SimpleNamespace(cells=b) for _, b in items],
                               extract=lambda: [r for r, _ in items], bbox=(0, 0, 0, top))

    tables = [table(left)]
    if index == len(check._ROWS) - 1:
        tables.append(SimpleNamespace(bbox=(23.58, 569.29, 56.82, 640.12), rows=[None] * 10))
        right.extend([([""] * 6, [])] * 30)
    source = SimpleNamespace(width=595.3, height=841.9, rotation=0, extract_words=lambda: words,
                             find_tables=lambda: tables, close=lambda: None)
    page = SimpleNamespace(rect=source, rotation=0, get_images=lambda: [],
                           find_tables=lambda: SimpleNamespace(tables=[table(right)]),
                           get_pixmap=lambda **kw: SimpleNamespace(pil_image=lambda: object()))
    return source, page


@pytest.fixture
def replay(monkeypatch):
    item = selected()
    assert item["sha256"] == check.DIGEST and item["source_url"] == check.URL
    raw = b"synthetic Verona document"
    monkeypatch.setattr(check, "DIGEST", sha256(raw).hexdigest())
    monkeypatch.setattr(check, "SIZE", len(raw))
    monkeypatch.setattr(check, "_ink", lambda image, box: True)
    store = Mock()
    store.read_digest_verified.return_value = raw

    def run(change=None):
        sources, pages = zip(*(grids(i, change) for i in range(len(check._ROWS))))
        monkeypatch.setitem(sys.modules, "fitz", SimpleNamespace(
            open=lambda **kw: nullcontext(pages), Matrix=lambda *a: None, csGRAY=None))
        monkeypatch.setitem(sys.modules, "pdfplumber", SimpleNamespace(
            open=lambda data: nullcontext(SimpleNamespace(pages=sources))))
        return final.replay(store, "verona", [dict(item, sha256=check.DIGEST)])

    return run, store


def test_literal_prefix_keeps_zeroes_and_the_existing_national_meaning(replay, capsys):
    run, store = replay
    rows = run()
    store.read_digest_verified.assert_called_once_with(check.DIGEST)
    assert len(rows) == 214
    baseline = [{k: v for k, v in row.items() if k != "identifiers"} for row in rows]
    before, after = measure(baseline), measure(rows)
    assert before["unresolved"] == 212 and before["valid_rows"] == 2
    assert after["unresolved"] == 0 and after["valid_rows"] == after["mixed_number_valid"] == 214
    assert after["structured"] == 212 and after["raw_only"] == 2
    for field in ("cf", "vat", "confirmed_single", "conflicts", "failed_rows"):
        assert before[field] == after[field] == 0
    for i, row in enumerate(rows, 1):
        if i <= 212:
            assert row["identifiers"] == [number(i)]
            assert row["identifier_field_raw"] == "IT" + number(i)
        else:
            assert row["identifier_field_raw"] == number(i) and "identifiers" not in row
    assert run() == rows
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("change", ["space_one", "space_both", "different", "other_country", "lower",
                                    "fragment", "checksum", "mixed", "dropped_zero"])
def test_disagreement_and_nonliteral_forms_cannot_be_promoted(replay, change):
    run, _ = replay
    n = number(1)
    bad = {"space_one": "IT " + n, "space_both": "IT " + n, "different": "IT" + number(2),
           "other_country": "XX" + n, "lower": "it" + n, "fragment": "prefix IT" + n,
           "checksum": "IT" + n[:-1] + str((int(n[-1]) + 1) % 10),
           "mixed": "IT" + n + " / " + n, "dropped_zero": "IT" + n[1:]}[change]
    with pytest.raises(ValueError):
        run(("IT" + n if change in {"space_one", "different"} else bad, bad))


@pytest.mark.parametrize("field,value", [
    ("reference_date", "2026-12-27"), ("population_scope", "listed"), ("presences", 213),
    ("source_key", "verona-next"), ("sha256", "0" * 64), ("register_key", "other"),
    ("source_url", "other"), ("date_basis", "edition"), ("digest_basis", "semantic"),
    ("coverage", "other")])
def test_no_successor_inherits_the_review(field, value):
    store = Mock()
    with pytest.raises(ValueError):
        final.replay(store, "verona", [dict(selected(), **{field: value})])
    store.read_digest_verified.assert_not_called()


def test_original_mismatch_stops_before_readers():
    store = Mock()
    store.read_digest_verified.return_value = b"different"
    with pytest.raises(ValueError):
        final.replay(store, "verona", [selected()])


def test_no_generic_change_for_another_authority(monkeypatch):
    original = "IT" + number(1)
    monkeypatch.setattr(final, "body", lambda *a: b"fixture")
    monkeypatch.setattr(final, "teramo", lambda *a: {"applicant": [("Example", original)]})
    item = dict(authority_key="teramo", population_scope="applicant",
                digest_basis="raw", sha256="synthetic", presences=1)
    row, = final.replay(None, "teramo", [item])
    assert row["identifier_field_raw"] == original and "identifiers" not in row
    assert measure([row])["unresolved"] == 1
