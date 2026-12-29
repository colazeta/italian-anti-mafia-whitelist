"""Synthetic, fully local PDFs. Never open an archive or contact a source."""

from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import re
from types import SimpleNamespace

import pytest

from test_reviewed_publication_isolation import script
from white_list_archive.parsers.multi_prefecture_tables import _record
from white_list_archive.semantic import locator_replay as replay


@pytest.fixture
def worker():
    return script("fiscal_page_profiles")


def _pdf(columns, rows, *, ruled=True):
    """One vector page, Helvetica, explicit physical columns and no optional renderer."""
    commands = []
    for i, row in enumerate(rows):
        bottom = 500 - i * 22
        for left, right, value in zip(columns[:-1], columns[1:], row, strict=True):
            if ruled:
                commands.append(f"{left} {bottom} {right - left} 22 re S")
            if value:
                commands.append(f"BT /F1 6 Tf {left + 2} {bottom + 7} Td ({value}) Tj ET")
    stream = "\n".join(commands) + "\n"
    objects = (
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 600] /Resources "
        "<< /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}endstream",
    )
    raw = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, 1):
        offsets.append(len(raw))
        raw.extend(f"{i} 0 obj\n{body}\nendobj\n".encode())
    xref = len(raw)
    raw.extend(b"xref\n0 6\n0000000000 65535 f \n")
    raw.extend("".join(f"{n:010d} 00000 n \n" for n in offsets).encode())
    raw.extend(f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(raw)


def _document(worker, patch, key, names):
    area, role = key.split("-")
    listed = role == "listed"
    if area in {"asti", "laquila"}:
        width = 8 if listed else 7
        day = "" if area == "asti" else "01/01/2026"
        if area == "asti":
            patch.setattr(worker.asti_positioned, "_APPLICANT_PAGES", 1)
        tail = [day, "28/06/207", "Aggiornamento in corso"] if listed else [day, "In istruttoria"]
        return _pdf(
            list(range(10, width * 100 + 11, 100)),
            [["Ragione sociale"] + [""] * (width - 1), [""] * width]
            + [[name, "Test", "", "000", "I", *tail] for name in names],
        )
    module = worker.avellino_positioned if area == "avellino" else worker.benevento_positioned
    attr = "_LISTED" if listed else "_APPLICANTS"
    layout = replace(getattr(module, attr), page_count=1)
    patch.setattr(module, attr, layout)
    header = ["Ragione", "Data"] + [""] * (len(layout.columns) - 2)
    data = dict(office="Test", identifier="" if area == "benevento" else "000",
                activities="I", application_date="01/01/2026", listing_date="01/01/2026",
                date="01/01/2026", expiry="31/12/207", update="Nota")
    fields = [k for k, _, _ in layout.columns]
    return _pdf(
        [x for _, x, _ in layout.columns] + [layout.columns[-1][2]],
        [header] + [[dict(data, name=name).get(k, "") for k in fields] for name in names],
        ruled=area == "benevento",
    )


def _case(worker, patch, folder, key="asti-applicants", names=("Delta", "Beta")):
    area, role = key.split("-")
    path = folder / "test.pdf"
    path.write_bytes(_document(worker, patch, key, names))
    module, field, _ = replay.PAGE_PROFILES[key]
    patch.setitem(replay.PAGE_PROFILES, key, (module, field, 1))
    pin = worker.PROFILES[key]._replace(
        pages=1, count=len(names), sha=sha256(path.read_bytes()).hexdigest(),
    )
    cfg = dict(
        source_key=key, reference_date=pin.day, parser=key.replace("-", "_"),
        sha256=pin.sha, expected_source_rows=pin.count, authority_key=area,
        population_scope="listed" if role == "listed" else "applicant",
        register_key=area + "-ordinary", authority_name="Test", register_name="Test",
        source_page_url="https://example.invalid", resource_url="https://example.invalid/test.pdf",
    )
    if area == "laquila":
        # The real parser requires an entire 24- or 46-page edition. Supply an
        # independent expected observation for this one-page grid.
        listed = role == "listed"
        fields = (
            dict(expiry_date_raw_variants=["28/06/207"])
            if listed else dict(requested_activities_source="I")
        )
        parsed = [
            _record(cfg, n, name=name, office="Test", identifier_raw="000", activities=["I"],
                    status="renewal_update_in_progress" if listed else "pending",
                    outcome_raw="Aggiornamento in corso" if listed else "In istruttoria",
                    application_date="" if listed else "2026-01-01",
                    listing_date="2026-01-01" if listed else "", source_fields=fields)
            for n, name in enumerate(names, 1)
        ]
    else:
        parsed = getattr(worker, module).PARSERS[cfg["parser"]](path, cfg).records
    rows = [dict(r, parser_name=cfg["parser"], parser_version="1") for r in parsed]
    pin = pin._replace(records_sha=worker.records_digest(rows))
    patch.setitem(worker.PROFILES, key, pin)
    if area == "laquila":
        existing = replay.reconcile(
            [dict(r, source_fields={"page": 1}) for r in parsed], rows,
        )
    else:
        existing = replay.replay(path, cfg, rows)
    return path, cfg, rows, existing


def test_exact_seven_profiles_and_no_grouped_asti(worker):
    configs = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    found = {c["source_key"]: c for c in configs if c["source_key"] in worker.PROFILES}
    assert found.keys() == worker.PROFILES.keys() == replay.PAGE_PROFILES.keys()
    assert "asti-listed" not in found
    assert len(found) == 7 and sum(p.count for p in worker.PROFILES.values()) == 2277
    for key, pin in worker.PROFILES.items():
        cfg = found[key]
        assert pin.day == cfg["reference_date"]
        assert pin.count == cfg["expected_source_rows"]
        assert pin.sha == cfg["sha256"]
        assert re.fullmatch("[0-9a-f]{64}", pin.records_sha)
        assert pin.pages == replay.PAGE_PROFILES[key][2]
        assert replay.replay_module(cfg) == replay.PAGE_PROFILES[key][0]


@pytest.mark.parametrize("key", sorted(replay.PAGE_PROFILES))
def test_real_pdf_joins_by_content_and_never_mutates_baseline(worker, monkeypatch, tmp_path, key):
    path, cfg, rows, existing = _case(worker, monkeypatch, tmp_path, key)
    before = deepcopy(existing)
    result = worker.refine(path, cfg, rows[::-1], existing)
    assert result.keys() == before.keys() and before == existing
    assert len(result) == 2
    table = key.startswith(("asti-", "laquila-"))
    for i, row in enumerate(rows):
        code = row["record_locator"]
        proof = result[code]
        assert proof["precision"] == ("row" if table else "geometry")
        assert re.fullmatch("[a-z0-9-]{1,64}", proof["rule"])
        for attr in set(before[code]) - {"positions", "precision", "rule"}:
            assert proof[attr] == before[code][attr]
        position, = proof["positions"]
        if table:
            assert position == f"p1:t1:r{3+i}"
        else:
            prefix = "p1:t1" if key.startswith("benevento-") else "p1"
            match = re.fullmatch(prefix + r":x(\d+)-(\d+):y(\d+)-(\d+)", position)
            assert match
            x0, x1, top, bottom = map(int, match.groups())
            assert x0 < x1 and 107000 + 22000 * i <= top < bottom <= 120000 + 22000 * i
    assert "Delta" not in json.dumps(result)


@pytest.mark.parametrize("key", ["avellino-listed", "asti-applicants"])
def test_duplicate_literal_rows_stay_on_page(worker, monkeypatch, tmp_path, key):
    path, cfg, rows, existing = _case(worker, monkeypatch, tmp_path, key, ("X", "Y", "X"))
    result = worker.refine(path, cfg, rows, existing)
    assert result[rows[1]["record_locator"]]["precision"] != "page"
    for r in (rows[0], rows[2]):
        assert result[r["record_locator"]] == existing[r["record_locator"]]


def test_uncertain_date_geometry_keeps_the_exact_page(worker, monkeypatch, tmp_path):
    path, cfg, rows, existing = _case(worker, monkeypatch, tmp_path, "avellino-listed")
    extract = worker.avellino_positioned._text_in_band

    def uncertain(words, left, right, top, bottom):
        if left == 610 and top < 110:
            return "extra text"
        return extract(words, left, right, top, bottom)

    monkeypatch.setattr(worker.avellino_positioned, "_text_in_band", uncertain)
    result = worker.refine(path, cfg, rows, existing)
    first, second = [r["record_locator"] for r in rows]
    assert result[first] == existing[first]
    assert result[second]["precision"] == "geometry"


def test_date_evidence_must_fit_the_column_and_band_without_guessing(worker):
    page = SimpleNamespace(width=842, height=600)
    span = dict(value="01/01/2026", x0=700.25, x1=728.125, top=117.25, bottom=123.375)
    reader = worker.avellino_positioned
    bounds = (112, 132)
    column = (680, 735)
    assert worker._geometry(
        page, 3, "", span, bounds, column, "01/ 01/ 2026", reader,
    ) == "p3:x700250-728125:y117250-123375"
    for area, limits in ((bounds, (705, 735)), ((120, 132), column)):
        assert worker._geometry(
            page, 3, "", span, area, limits, span["value"], reader,
        ) is None
    with pytest.raises(replay.ReplayMismatch):
        worker._geometry(page, 3, "", dict(span, top=-1), bounds, column, "", reader)


def test_benevento_excludes_metadata_and_rejects_repeated_membership(worker, monkeypatch):
    reader = worker.benevento_positioned
    anchor = dict(x0=726, x1=750, top=115, bottom=121)
    outside = dict(anchor, top=9, bottom=15)
    table = SimpleNamespace(bbox=(10, 100, 800, 140))
    page = SimpleNamespace(find_tables=lambda: [table])
    monkeypatch.setattr(reader, "_header_bottom", lambda _: 105)
    regions = list(worker._regions(page, [outside, anchor], reader))
    assert len(regions) == 1 and regions[0][2] == [anchor]
    page.find_tables = lambda: [table, table]
    with pytest.raises(replay.ReplayMismatch, match="multiple tables"):
        list(worker._regions(page, [anchor], reader))


def test_rejects_rebinding_selection_source_and_page(worker, monkeypatch, tmp_path):
    path, cfg, rows, existing = _case(worker, monkeypatch, tmp_path)
    for k in ("source_key", "population_scope", "register_key", "authority_key",
              "reference_date", "parser", "sha256", "expected_source_rows"):
        with pytest.raises(replay.ReplayMismatch):
            worker.refine(path, {**cfg, k: "drift"}, rows, existing)
    for k in ("registered_office", "source_status", "record_locator", "parser_version"):
        with pytest.raises(replay.ReplayMismatch):
            worker.refine(path, cfg, [dict(rows[0], **{k: "drift"}), rows[1]], existing)
    first = rows[0]["record_locator"]
    for change in (
        {"positions": ["p2"]}, {"positions": ["p01"]}, {"precision": "row"},
        {"parser": "other"}, {"rule": "other"}, {"capture_sha256": "c" * 64},
        {"version": "2"}, {"positions": ["p1", "p1"]},
    ):
        altered = {**existing, first: {**existing[first], **change}}
        with pytest.raises(replay.ReplayMismatch):
            worker.refine(path, cfg, rows, altered)
    with pytest.raises(replay.ReplayMismatch):
        worker.refine(path, cfg, rows, {**existing, "extra": existing[first]})
    path.write_bytes(b"changed")
    with pytest.raises(replay.ReplayMismatch, match="capture"):
        worker.refine(path, cfg, rows, existing)


def test_no_cross_page_reassignment_incomplete_census_or_repeated_position(worker):
    a = worker._Content("A", "B", "", "", (), "pending")
    b = a._replace(name="C")
    lookup = {"one": (1, a), "two": (2, b)}
    previous = {"one": {"positions": ["p1"]}, "two": {"positions": ["p2"]}}
    for evidence in (
        [(1, a, "p1:t1:r3")],
        [(2, a, "p2:t1:r3"), (1, b, "p1:t1:r3")],
        [(1, a, "p2:t1:r3"), (2, b, "p2:t1:r3")],
        [(1, a, "p1:t1:r3"), (2, a, "p2:t1:r3")],
    ):
        with pytest.raises(replay.ReplayMismatch):
            worker._join(lookup, evidence, previous, True)
    duplicate = [(1, a, "p1:t1:r3"), (1, b, "p1:t1:r3")]
    with pytest.raises(replay.ReplayMismatch):
        worker._join({**lookup, "two": (1, b)}, duplicate, previous, True)
    repeated = [(1, a, "p1:t1:r3"), (2, a, "p2:t1:r3")]
    assert worker._join({**lookup, "two": (2, a)}, repeated, previous, True) == previous


def test_parser_failure_does_not_disclose_values(worker, monkeypatch, tmp_path, capsys):
    case = _case(worker, monkeypatch, tmp_path)

    def rejected(*args):
        print("PRIVATE SOURCE")
        raise ValueError("PRIVATE SOURCE")

    monkeypatch.setattr(worker, "_read", rejected)
    with pytest.raises(replay.ReplayMismatch) as error:
        worker.refine(*case)
    captured = capsys.readouterr()
    assert "PRIVATE SOURCE" not in str(error.value) + captured.out + captured.err
