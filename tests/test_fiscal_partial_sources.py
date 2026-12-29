"""Reproduce the two margins on invented cells. No archive, network or company files."""
from collections import Counter
import json
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_fiscal_mixed_access import selected, row
import fiscal_partial_sources as proof
from white_list_archive.acquisition import savona_intake as sv
from white_list_archive.parsers import venezia_selective as vs

mixed = proof.mixed
digest = proof.companies.digest


def test_public_pins_bind_five_restored_products_rendered_csv_and_staged_files(tmp_path, monkeypatch):
    folder = Path("data/publication")
    manifest = (folder/"public_snapshot.json").read_bytes()
    assert digest(manifest) == proof.MANIFEST
    exports = proof.presences.exports(folder)
    assert (len(exports["presenze.csv"]), digest(exports["presenze.csv"])) == proof.CSV
    inputs = json.loads(manifest)
    assert len(inputs["files"].keys() | mixed.FILES.keys() | {"presenze.csv"}) == 9
    for name in inputs["files"]:
        inputs["files"][name] = dict(bytes=4, sha256=digest(b"TEST"))
        (tmp_path/name).write_bytes(b"TEST")
    raw = json.dumps(inputs).encode()
    (tmp_path/"public_snapshot.json").write_bytes(raw)
    monkeypatch.setattr(proof, "MANIFEST", digest(raw))
    monkeypatch.setattr(proof.presences, "exports", lambda folder: exports)
    monkeypatch.setattr(mixed, "_products", lambda p, live: "checked")
    registry = tmp_path/"registry.json"
    assert proof._products(registry, [], tmp_path) == "checked"
    for name in inputs["files"]:
        (tmp_path/name).write_bytes(b"test")
        with pytest.raises(ValueError):
            proof._products(registry, [], tmp_path)
        (tmp_path/name).write_bytes(b"TEST")
    exports["presenze.csv"] += b"x"
    with pytest.raises(ValueError):
        proof._products(registry, [], tmp_path)


def test_archive_is_read_once_only_with_exact_digest_and_never_savona_requests(monkeypatch):
    calls = []
    body = b"fixture"
    pin = digest(body)
    monkeypatch.setitem(mixed.oristano_ods.intake.ods.SUCCESSOR_PINS, "listed", ("", pin, len(body)))
    copies = proof._Copies(SimpleNamespace(read_digest_verified=lambda key: calls.append(key) or body))
    assert copies.read_digest_verified(pin) == copies.read_digest_verified(pin) == body
    for other in ("0"*64, sv.DEC23.sources[1][2]):
        with pytest.raises(KeyError):
            copies.read_digest_verified(other)
    assert calls == [pin]
    for wrong in (body+b"x", body.upper()):
        copies = proof._Copies(SimpleNamespace(read_digest_verified=lambda key: wrong))
        with pytest.raises(ValueError):
            copies.read_digest_verified(pin)


def test_exact_ods_slot_with_blank_run_and_two_sections(monkeypatch):
    import test_oristano_intake as ods

    raw = ods.ods(ods.sheet(ods.row("", times=50), ods.HEADER, ods.PAIR, label="Sezione I"),
                  ods.sheet(ods.PAIR), ods.sheet(ods.HEADER, ods.PAIR, label="Sezione X"))
    ods.pin(monkeypatch, raw)
    sample = row(1, name=ods.NAME, identifier_field_raw=ods.IDENT)
    requested = {"sheet-1!52": sample, "sheet-3!2": sample}
    cells = proof._oristano(raw, "listed", requested)
    assert sorted(cells) == sorted(requested) and proof._split(cells.values()) == "activity"
    assert all(c[0] == "single_heading" for c in cells.values())
    with pytest.raises((KeyError, ValueError)):
        proof._oristano(raw, "listed", {"sheet-2!1": sample})
    with pytest.raises(ValueError):
        proof._oristano(raw, "listed", {"sheet-3!2": dict(sample, name=ods.NAME+" ")})


@pytest.mark.parametrize("role,status", [("listed", "listed"), ("applicant", "pending")])
def test_venezia_physical_continuation_does_not_infer_dates_or_role(role, status, monkeypatch):
    from test_venezia_selective import LIST, REQ, _pdf

    cells = LIST if role == "listed" else REQ
    raw = _pdf(role, [cells], ("18/12/2026",)*2, repeat_header=False, pagination=False)
    monkeypatch.setitem(vs.PROFILE, role, (2, 2, 0))
    sample = row(1, name=cells[1], identifier_field_raw=cells[3], source_status=status)
    wanted = {"page-2!group-1": sample}
    assert proof._venezia(raw, role, wanted) == {"page-2!group-1": ("single_heading", cells[0],
                                                    cells[5:7] if role == "listed" else cells[5:])}
    with pytest.raises(ValueError):
        proof._venezia(raw, role, {"page-2!group-1": dict(sample, source_status="renewal_update_in_progress")})
    monkeypatch.setattr(vs, "_agrees", lambda *args: False)
    with pytest.raises(ValueError):
        proof._venezia(raw, role, wanted)


def test_savona_original_scope_separate_from_supplement(monkeypatch):
    import test_savona_intake as savona

    originals = savona._pair(monkeypatch)
    monkeypatch.setattr(sv, "DEC23", sv.edition())
    sample = row(1, name="PRIVATE A SRL", identifier_field_raw="12345678903")
    wanted = {"page-1!3": sample}
    found = proof._savona(originals["listed"], "listed", wanted)
    assert found["page-1!3"][:2] == ("single_heading", "Sector")
    with pytest.raises(ValueError):
        proof._savona(originals["applicant"], "applicant", wanted)
    with pytest.raises(ValueError):
        proof._savona(originals["listed"], "listed", {"page-1!4": sample})


@pytest.mark.parametrize("text,expected", [
    ("C.F.", "single_heading"), ("Partita\nIVA", "single_heading"), ("C.F./P.IVA", "combined_heading"),
    ("Codice fiscale / partita IVA", "combined_heading"), ("P.IVA o altro", "heading_review"),
    ("Numero", "heading_review"), ("Codice fiscale 2", "heading_review"),
])
def test_heading_families_never_qualify_the_number(text, expected):
    assert proof._heading(text) == expected


def test_only_complete_comparable_columns_can_separate_occurrences():
    a = ("combined_heading", "I", ("a", "b"))
    b = ("combined_heading", "II", ("a", "b"))
    c = ("combined_heading", "I", ("a", "c"))
    missing = ("combined_heading", None, None)
    for cells, expected in (([a, b], "activity"), ([a, b, c], "calendar"), ([a, a, b], "partial"),
                            ([a, a], "same_fields"), ([a, missing], "incomplete")):
        assert proof._split(cells) == proof._split(cells[::-1]) == expected


def test_suppression_protects_small_cells_complements_and_totals():
    for values in ((1, 0, 111), (1, 8, 103), (6, 8, 98), (10, 4, 98)):
        counts = Counter(dict(zip(proof.SINGLE, values)))
        result = proof._summary(counts, proof.SINGLE, 112)
        masked = [k for k, v in result.items() if v is None]
        assert len(masked) >= 2 and sum(counts[k] for k in masked) >= 10
        assert all(not n or min(n, 112-n) >= 10 for n in result.values())
    with pytest.raises(ValueError):
        proof._summary(Counter(private=112), proof.SINGLE, 112)
    with pytest.raises(ValueError):
        proof._summary(Counter(single_heading=111), proof.SINGLE, 112)


def _copy_pair(target, source):
    for k in ("name", "identifier_field_raw", "identifiers"):
        target[k] = source[k]


@pytest.fixture
def reviewed(selected, monkeypatch):
    """Populate the public margins without reconstructing the two withheld values."""
    current, supplement, cards, projected = selected
    sources = ["venezia-listed", "venezia-applicants", "oristano-listed",
               "oristano-applicants", "savona-listed", "savona-applicants"]
    rows = [r for source in sources for r in projected[source][len(cards[source]):]]
    assert len(rows) == 1597
    rows[1106], rows[900] = rows[900], rows[1106]
    for i in range(1, 520, 2):
        _copy_pair(rows[i], rows[i-1])
    _copy_pair(rows[520], rows[519])
    for i in range(633, 825, 2):
        rows[i+1]["name"] = rows[i]["name"]
    for r in rows[825:1106]:
        r["identifier_field_raw"] = ""
    for r in rows[1106:1276]:
        r["name"] = ""
    for r in rows[1106:1110]:
        r["reader_review"] = True
    for r in rows[825:]:
        r["source_status"] = "other_or_unknown"

    # Distinct repeated pairs touching existing cards or another withheld observation.
    for r in rows[:2]:
        _copy_pair(r, projected["venezia-listed"][450])
        r["source_status"] = "other_or_unknown"
    _copy_pair(rows[1106], rows[2])
    for area in ("venezia", "savona"):
        records = projected[area+"-listed"] + projected[area+"-applicants"]
        receipt = dict(schema_version=1, trial=mixed.TRIALS[area], records=records, publication_approved=False)
        if area == "venezia":
            receipt["proof"] = mixed.depth.VENEZIA_PROOF_SHA
        monkeypatch.setitem(mixed.SNAPSHOTS, area, digest(proof.companies.encode(receipt)))

    monkeypatch.setattr(proof, "_products", mixed._products)
    calls = []

    def read(raw, role, wanted):
        calls.append((raw, role, len(wanted)))
        return {loc: ("combined_heading", loc, None) for loc in wanted}

    store = SimpleNamespace(read_digest_verified=lambda sha: sha)
    monkeypatch.setattr(proof, "_Copies", lambda obj: obj)
    monkeypatch.setattr(proof, "_venezia", read)
    return store, current, supplement, cards, projected, rows, calls


def test_reproduces_aggregate_with_no_overlap_writes_or_individual_output(reviewed, capsys):
    store, current, supplement, cards, projected, rows, calls = reviewed
    original = proof.companies.encode(supplement)
    result = proof.run(store, "fixture", current, supplement)
    assert result["status"] == "compared", result
    assert result["single_pair"] == result["headings"]["combined_heading"] == 112
    assert result["repeated"] == 521 and result["reasons"]["activity"] is None
    assert result["reasons"]["card_overlap"] is result["reasons"]["other_hold"] is None
    assert result["selected"] == 2518 and result["minimal"] == 1597 and result["cards"] == 921
    assert result["one_to_one"] == 509 and result["equal_multiplicity"] == 412 and result["series"] == 6
    assert result["detailed"] == 85088 and not result["publication_approved"]
    assert result["writes"] == result["approvals"] == result["publications"] == 0
    assert result["recoverable_cards"] is None and proof.companies.encode(supplement) == original
    assert calls == [(rows[0]["capture_sha256"], "listed", 629)]
    assert result == proof.run(store, "fixture", current, list(reversed(supplement)))
    assert not any(v in json.dumps(result) for v in ("Fixture", "page-", "record_locator", "identifier", "sheet-"))
    assert capsys.readouterr() == ("", "")


def test_separate_national_roles_and_series_from_six_series_card_overlap(reviewed):
    store, current, supplement, cards, projected, rows, _ = reviewed
    groups = mixed.national._groups("fixture", current, supplement)
    rest, positions = proof._residual(projected, cards, groups)
    for i, role in ((4, "listed"), (6, "applicant")):
        scope = next(k for k in groups if k[3] == role and k[2] not in mixed.CARDS)
        groups[scope][0] = dict(rows[i])
    singles, repeated, blocked = proof._cohorts(groups, projected, rest, positions)
    assert len(singles) == 112 and sum(map(len, repeated)) == 513
    assert blocked == {"other_series": 2, "different_roles": 2, "card_overlap": 2, "other_hold": 2}
    groups[scope][1] = dict(singles[0][0])
    with pytest.raises(ValueError):
        proof._cohorts(groups, projected, rest, positions)


@pytest.mark.parametrize("drift,stage", [("role", "selection"), ("cell", "evidence"), ("card", "residual"),
                                         ("prior", "residual"), ("missing", "fields"), ("private", "fields")])
def test_failure_never_exports_partial_results_or_private_text(reviewed, monkeypatch, capsys, drift, stage):
    store, current, supplement, cards, projected, rows, _ = reviewed
    previous = logging.root.manager.disable
    if drift == "role":
        rows[0]["population_scope"] = "applicant"
    elif drift == "cell":
        rows[0]["name"] = "PRIVATE"
    elif drift == "card":
        cards["savona-listed"][0]["name"] = "PRIVATE"
    elif drift == "prior":
        monkeypatch.setitem(proof.PREVIOUS, "field_review", 280)
    elif drift == "missing":
        monkeypatch.setattr(proof, "_venezia", lambda *args: {})
    else:
        def stop(*args):
            print("PRIVATE")
            logging.error("PRIVATE")
            raise SystemExit("PRIVATE")

        monkeypatch.setattr(proof, "_venezia", stop)
    result = proof.run(store, "fixture", current, supplement)
    assert result["status"] == "held_"+stage and result["local_lines"]
    assert not set(result) & {"cards", "single_pair", "repeated", "headings", "reasons"}
    assert "PRIVATE" not in json.dumps(result) and capsys.readouterr() == ("", "")
    assert logging.root.manager.disable == previous


def test_suppression_protects_nearby_disclosed_subtotals():
    result = proof._summary(Counter(single_heading=82, heading_review=30), proof.SINGLE, 112)
    assert result["single_heading"] is result["heading_review"] is None
    reasons = proof._summary(Counter(different_roles=26, calendar=495), proof.REPEATED, 521)
    assert reasons["different_roles"] is reasons["calendar"] is None


def test_wrapping_partial_dates_and_empty_cells_do_not_supply_a_distinction():
    sample = row(234)
    found = {}
    wanted = {"a": sample, "b": sample}
    for loc, activity, dates in (("a", "Prova di\ncampo", ("01 - 01",)), ("b", "Prova di campo", ("01-01",))):
        proof._bind(found, wanted, loc, *proof._pair(sample), "C.F.", activity, dates)
    assert proof._split(found.values()) == "same_fields"
    assert proof._split([("single_heading", None, ("1",)), ("single_heading", None, ("1", "2"))]) == "incomplete"
    with pytest.raises(ValueError):
        proof._bind(found, wanted, "a", *proof._pair(sample), "C.F.", "", ())


def test_unapproved_or_ambiguous_documents_are_rejected_before_archive_access(selected):
    current, _, _, projected = selected
    targets = {s["source_key"]: s for s in current}
    calls = []
    copies = SimpleNamespace(read_digest_verified=lambda key: calls.append(key))
    rows = projected["venezia-listed"]
    for cohort in ([dict(rows[0], source_status="pending")], [dict(rows[0], capture_sha256="0"*64)],
                   [rows[0], rows[0]], projected["savona-applicants"][:2]):
        with pytest.raises(ValueError):
            proof._fields(copies, targets, [cohort])
    assert not calls


def test_preserve_status_and_check_order_before_recording_a_residual_index(monkeypatch):
    private = [row(3), row(4, source_status="other_or_unknown")]
    groups = {"target": private}
    positions = {}
    counts = mixed._classify(private, groups, positions=positions)
    assert counts == {"single_pair": 1, "source_hold": 1} and positions == {0: "single_pair"}
    compare = mixed.national._pair_outcomes
    monkeypatch.setattr(mixed.national, "_pair_outcomes", lambda g, c: reversed(list(compare(g, c))))
    with pytest.raises(ValueError):
        mixed._classify(private, groups, positions={})


def test_followup_receives_only_existing_copies_and_is_called_once(monkeypatch, reviewed):
    import fiscal_activity_groups
    store, current, supplement, cards, projected, rows, calls = reviewed
    captured = []

    def reread(report, copies, targets, repeated, fields):
        captured.append((report, copies, targets, repeated, fields))
        return {"status": "held_baseline"}

    monkeypatch.setattr(fiscal_activity_groups, "run", reread)
    activity = {}
    first = proof.run(store, "fixture", current, supplement, activity=activity)
    assert first["status"] == "compared" and activity == {"status": "held_baseline"}
    (report, copies, targets, repeated, fields), = captured
    assert first == report and copies is store and len(targets) == 6 and len(fields) == 629
    assert calls == [(rows[0]["capture_sha256"], "listed", 629)]
    assert proof.run(store, "fixture", current, supplement, activity=activity)["status"] == "held_activities"
    assert len(captured) == 1
