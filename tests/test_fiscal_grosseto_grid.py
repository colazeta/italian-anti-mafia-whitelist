"""Synthetic Grosseto sheets, including all 797 section occurrences. No live sources."""
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import openpyxl
import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_grosseto_grid
    return fiscal_grosseto_grid


def _book(mod, role, change=None):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Foglio1"
    listed = role == "listed"
    limit = 406 if listed else 12
    prefix = "_EXPECTED_" + role.upper()
    original = mod.original
    n = 0
    roman = dict(zip(range(1, 11), "I II III IV V VI VII VIII IX X".split()))
    ws["A1"] = "Documento sintetico"
    ws.cell(*(getattr(original, prefix + "_SHAPE"))).number_format = "@"
    for r, k in getattr(original, prefix + "_MARKERS"):
        ws.cell(r, 1, "Sezione " + roman[k])
    for k, row in getattr(original, prefix + "_HEADER_ROWS").items():
        ws.cell(row - 1, 1, original._SECTION_LABELS[k])
        for j, value in enumerate(mod.HEADERS[role], 1):
            ws.cell(row, j, value.upper())
        size = getattr(original, prefix + "_SECTOR_COUNTS").get(k, 0)
        assert row + size <= getattr(original, prefix + "_END_ROWS")[k]
        for i in range(row + 1, row + size + 1):
            group = n % limit
            n += 1
            values = [f"Griglia sintetica {group}", "Comune di prova", None,
                      f"{group:011}" if group < 371 else "indeterminato",
                      None if listed and group < 8 else datetime(2026, 8, 1)]
            if listed:
                values.extend([None if group < 8 else "01/08/2027", "rinnovo" if group < 78 else "iscrizione"])
            for col, value in enumerate(values, 1):
                ws.cell(i, col, value)
    if change:
        change(ws)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


@pytest.mark.parametrize("role,physical,groups", [("listed", 762, 406), ("applicant", 35, 12)])
def test_complete_office_replay_and_section_balance(audit, monkeypatch, role, physical, groups):
    raw = _book(audit, role)
    scan = audit._scan(role, *audit._sheet(raw))
    assert audit._covered(scan) and scan.sectors.total() == physical and len(scan.groups) == groups
    cfg = audit._config()[role]
    with pytest.raises(ValueError):
        audit._selected(raw, cfg, scan)
    cfg["sha256"] = sha256(raw).hexdigest()
    # Keep the real production edition veto intact and use its parser as the independent oracle.
    batch = audit.original.PARSERS[cfg["parser"]](BytesIO(raw), cfg)
    positions = audit.office_positions._grosseto(BytesIO(raw), batch, role, audit.original)
    assert positions == [[f"s1:r{n}" for _, n in cells] for cells in scan.groups.values()]
    pin = audit.office_positions.EDITIONS[cfg["source_key"]]
    monkeypatch.setitem(audit.office_positions.EDITIONS, cfg["source_key"], pin._replace(sha=cfg["sha256"]))
    assert audit._selected(raw, cfg, scan)
    assert audit._compare(scan, scan, True)["typed_sector_rows"] == dict(selected_only=0, shared=physical,
                                                                       candidate_only=0)
    assert "Griglia sintetica" not in repr(scan)


@pytest.mark.parametrize("address,text,reason", [
    ("A5", "Nuova intestazione", "unknown"), ("A12", "Sede legale", "unknown"),
    ("A54", "Sezione IX", "sequence_breaks"), ("A56", "Anagrafica", "unknown"),
    ("A7", "Ragione sociale", "unknown"), ("E7", "31/02/2026", "held_date"),
    ("A7", None, "held_profile"), ("D7", "=A1", "cell_disagreements"),
    ("D7", False, "cell_disagreements"), ("K7", "altra colonna", "trailing"),
    ("F7", 0, "trailing"), ("E7", datetime(2026, 8, 1, 5), "cell_disagreements"),
])
def test_held_rows_do_not_become_a_change(audit, address, text, reason):
    def replace(sheet):
        sheet[address] = text
    raw = _book(audit, "applicant", replace)
    scan = audit._scan("applicant", *audit._sheet(raw))
    assert scan.counts[reason] and not audit._covered(scan)
    comparison = audit._compare(scan, scan, True)
    assert not comparison["complete_comparison"] and "groups_with_sections" not in comparison


def test_note_and_hidden_row_are_not_filled(audit):
    def edit(ws):
        ws["G7"] = "senza classificazione"
        ws.row_dimensions[8].hidden = True
    raw = _book(audit, "listed", edit)
    scan = audit._scan("listed", *audit._sheet(raw))
    assert scan.counts["held_note"] == scan.counts["hidden_content"] == 1
    assert not audit._covered(scan) and scan.sectors.total() == 760


def test_exact_multiset_does_not_conflate_types_or_expand_per_role(audit):
    def edit(ws):
        ws["D6"] = 100
        ws["D6"].number_format = "00000000000"
    raw = _book(audit, "applicant")
    newer = _book(audit, "applicant", edit)
    first, second = [audit._scan("applicant", *audit._sheet(x)) for x in (raw, newer)]
    pair = audit._compare(first, second, True)
    assert pair["typed_sector_rows"] == dict(selected_only=1, shared=34, candidate_only=1)
    assert pair["groups_with_sections"] == dict(selected_only=1, shared=11, candidate_only=2)
    assert not audit._compare(first, second, False)["complete_comparison"]
    assert "Griglia sintetica" not in json.dumps(pair)


def test_multiplicity_and_sequence(audit):
    def edit(ws):
        for letter in "ABCDE":
            ws[letter+"6"] = ws[letter+"7"].value
    raw = _book(audit, "applicant", edit)
    scan = audit._scan("applicant", *audit._sheet(raw))
    assert scan.summary()["repeated_group_sections"] == 1 and not audit._covered(scan)
    assert scan.sectors.total() == 35 and len(scan.sectors) == 34


def test_exact_anchors_are_not_edition_dates(audit):
    raw = f'<a href="{audit.FILES["listed"][2]}">Elenco imprese iscritte</a>'
    assert audit._anchors(raw.encode())["listed"] == dict(explicit_role=True, anchors=1, labelled_date=False)
    assert not audit._anchors((raw * 2).encode())["listed"]["explicit_role"]
    assert not audit._anchors(raw.encode())["applicant"]["explicit_role"]
    assert not audit._anchors(raw.replace("imprese iscritte", "richiedenti").encode())["listed"]["explicit_role"]


def test_incomplete_index_or_missing_store_do_not_imply_zero(audit):
    with pytest.raises(ValueError):
        audit.verify_index(b"{}")
    class Store:
        def read_digest_verified(self, key):
            raise RuntimeError("private message")
    report = audit.run(Store())
    assert not audit._complete(report)
    assert "private" not in json.dumps(report)
    assert report["series"]["listed"] == {"unverified": "selected_original"}


def test_untrusted_event_never_opens_store(audit, monkeypatch):
    from white_list_archive.storage import evidence
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: pytest.fail("unwanted store"))
    monkeypatch.setenv("GITHUB_REPOSITORY", "colazeta/italian-anti-mafia-whitelist")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    assert audit.main() == 1


@pytest.mark.parametrize("bad", ["sha", "robot", "fewer", "none"])
def test_verify_checkout_and_complete_capture_before_archive(monkeypatch, audit, bad):
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    monkeypatch.setenv("PRIVATE_KEY", "never")
    calls = []

    def git(args, *, env, timeout):
        assert set(env) == {"GIT_NO_LAZY_FETCH", "PATH"} and env["GIT_NO_LAZY_FETCH"] == "1"
        calls.append(args)
        if args == ["git", "rev-parse", "HEAD"]:
            return (b"a" if bad != "sha" else b"b") * 40 + b"\n"
        assert args == ["git", "show", audit.REVISION + ":state.json"]
        return b"fixture"

    monkeypatch.setattr(audit.subprocess, "check_output", git)
    if bad != "robot":
        monkeypatch.setattr(audit, "verify_index", lambda data: 5 if bad == "none" and data == b"fixture" else 4)
    if bad == "none":
        assert audit._index() == 5
    else:
        with pytest.raises(ValueError):
            audit._index()
    assert len(calls) == (1 if bad == "sha" else 2)


def test_not_a_number(audit):
    row = ("Test", None, None, True, datetime(2026, 1, 1))
    assert audit._candidate_key(row, "applicant") == (None, "profile")
