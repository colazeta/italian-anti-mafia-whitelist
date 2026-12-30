"""Public metadata and invented cells only. No credentials, archive, downloads or output files."""
from collections import defaultdict
from copy import deepcopy
from dataclasses import replace
from itertools import combinations
import json
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_fiscal_mixed_access import number, row
from test_venezia_selective import LIST, LISTED, REQ, _pdf
import fiscal_activity_groups as proof

prior = proof.prior


def baseline():
    """Only the previously released values. Suppressions stay null even in the fixture."""
    return dict(approvals=0, cards=921, decision_only_cards=None, detailed=85088, equal_multiplicity=412,
                headings=dict(combined_heading=None, heading_review=None, single_heading=57),
                minimal=1597, one_to_one=509, publication_approved=False, publications=0,
                reasons=dict(activity=483, calendar=0, card_overlap=None, different_roles=None, incomplete=0,
                             other_hold=0, other_series=None, partial=None, same_fields=0),
                recoverable_cards=None, repeated=521, selected=2518, series=6, single_pair=112,
                status="compared", writes=0)


@pytest.fixture(scope="module")
def public():
    current = json.loads(prior.presences.exports(Path("data/publication"))["presenze.json"])["series"]
    return {s["source_key"]: s for s in current if s["source_key"] in prior.mixed.CARDS}


def test_pinned_public_cohort_and_complete_1037_report(public):
    assert proof._digest(public) == proof.TARGETS
    assert proof._digest(baseline()) == proof.PROFILE
    assert len(public) == 6 and sum(s["presences"] for s in public.values()) == 2518
    for target in public.values():
        area, _, _, role, day = prior.key(target)
        cfg = prior.mixed.selective.config(area, role, day)
        assert cfg["sha256"] == target["sha256"] and prior.key(cfg) == prior.key(target)


def _row(loc, cells, *, role="listed", area="venezia", status="listed", section=None):
    day = {"venezia": "2026-12-18", "oristano": "2026-12-09", "savona": "2026-12-23"}[area]
    cfg = prior.mixed.selective.config(area, role, day)
    return row(1, name=cells[1], identifier_field_raw=cells[3], identifiers=[cells[3]],
               authority_key=area, source_key=cfg["source_key"], population_scope=role,
               register_key=cfg["register_key"], reference_date=day, capture_sha256=cfg["sha256"],
               parser_name=cfg["parser"], parser_version=prior.mixed.selective.version(cfg),
               source_status=status, source_fields={"physical_locator": loc},
               requested_activities=["Sezione "+section] if section else [])


def _pilot(monkeypatch, public, *, compare=False):
    """161 invented triplets over 27 pages, including dates on both sides of the calendar gate."""
    pages, layout, results = defaultdict(list), [], []
    for i in range(161):
        triplet = []
        for j in range(3):
            p = (i*3+j)//18+1
            dates = ("01-dic-25", "01-dic-26") if i < 81 else LIST[5:7]
            cells = (f"Field {j}", f"Fixture {i} SRL", "Town", number(i), f"{i+100}/WL/2024", *dates, "")
            pages[p].append(cells)
            triplet.append((f"page-{p}!group-{len(pages[p])}", cells, i))
        layout.append(triplet)
    body = _pdf(dates=("18/12/2026",)*len(pages), repeat_header=False, per_page=pages, pagination=False)
    sha = prior.companies.digest(body)
    monkeypatch.setitem(proof.vs.PROFILE, "listed", (27, 483, 0))
    monkeypatch.setattr(proof.vi, "_DEC18", (("listed", "fixture", sha, len(body), None),))
    targets = deepcopy(public)
    targets["venezia-listed"]["sha256"] = sha
    monkeypatch.setattr(proof, "TARGETS", proof._digest(targets))
    wanted, fields = {}, {}
    for triplet in layout:
        batch = []
        for loc, cells, i in triplet:
            r = _row(loc, cells, status="other_or_unknown" if i < 81 else "listed")
            wanted[loc] = r
            fields[prior._position(r)] = ("single_heading", cells[0], cells[5:7])
            batch.append(r)
        results.append(batch)
    if compare:
        old = prior._venezia(body, "listed", wanted)
        assert {prior._position(wanted[loc]): f for loc, f in old.items()} == fields
    return baseline(), SimpleNamespace(cache={sha: body}), targets, results, fields


def test_pilot_reuses_bytes_of_all_483_rows_never_exposes_or_promotes_unknown_status(monkeypatch, public, capsys):
    args = _pilot(monkeypatch, public, compare=True)
    before = deepcopy(args)
    report = proof.run(*args)
    assert proof.complete(report), report
    assert report["literal_pairs"] == 161
    assert report["outcomes"]["one_reference_calendar_hold"] == 243
    assert report["outcomes"]["one_reference_role"] == 240
    assert report["activity"] == report["round_trip"] == sum(report["outcomes"].values()) == 483
    assert report["administrative_positions"] is report["companies"] is report["recoverable_cards"] is None
    assert report["publication_approved"] is False
    assert report["writes"] == report["approvals"] == report["publications"] == 0
    assert before == args
    assert not any(token in json.dumps(report) for token in
                   ("Fixture", "Field", "page-", "group-", "identifier", "Town", "WL/", number(1), "dic"))
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("role,status,reason", [
    ("listed", "listed", "role"), ("applicant", "pending", "role"),
    ("listed", "other_or_unknown", "other_hold"), ("applicant", "other_or_unknown", "other_hold"),
])
def test_venezia_keeps_roles_and_documentary_status_separate(monkeypatch, role, status, reason):
    cells = LIST if role == "listed" else REQ
    body = _pdf(role, [cells], ("18/12/2026",)*2, repeat_header=False, pagination=False)
    monkeypatch.setitem(proof.vs.PROFILE, role, (2, 2, 0))
    loc = "page-2!group-1"
    wanted = {loc: _row(loc, cells, role=role, status=status)}
    skipped, chosen = list(proof._venezia(body, role, wanted))
    assert skipped[-1] is None
    projected, a, link = chosen[2]
    assert a.bound and a.reference == cells[4] and a.hold == reason and a.status == status
    assert projected == prior._venezia(body, role, wanted)[loc]
    assert (link.activity, *a.values) == cells
    original = proof.vs._agrees
    monkeypatch.setattr(proof.vs, "_agrees", lambda r, *args: r.ordinal != 0 and original(r, *args))
    item = list(proof._venezia(body, role, wanted))[-1][2]
    assert not item[1].bound and not item[1].reference
    monkeypatch.setattr(proof.vs, "_agrees", lambda *args: False)
    with pytest.raises(ValueError):
        list(proof._venezia(body, role, wanted))


def test_calendar_exclusion_cannot_be_cancelled_by_a_matching_protocol_or_note(monkeypatch):
    cells = LIST[:5]+("01-dic-25", "01-dic-26", "In aggiornamento")
    body = _pdf("listed", [cells], ("18/12/2026",), pagination=False)
    monkeypatch.setitem(proof.vs.PROFILE, "listed", (1, 1, 0))
    loc = "page-1!group-1"
    r = _row(loc, cells, status="other_or_unknown")
    _, attrs, _ = list(proof._venezia(body, "listed", {loc: r}))[0][2]
    assert attrs.hold == "calendar_hold" and attrs.status == "other_or_unknown"
    assert attrs.values[-1] == "In aggiornamento" and "aggiornamento" not in repr(attrs)
    with pytest.raises(ValueError):
        list(proof._venezia(body, "listed", {loc: dict(r, source_status="listed")}))


@pytest.mark.parametrize("header,token,valid", [
    ("Protocollo", "123/WL/2024", True), ("N. fascicolo", "123/WL/2024", True),
    ("Numero protocollo", "123/WL/2024", True), ("N. prot.", "123/WL/2024", True),
    ("Protocollo o altro", "123/WL/2024", False), ("Protocollo 1", "123/WL/2024", False),
    ("Protocollo", "123/ WL/2024", False), ("Protocollo", "01/dic/2026", False),
    ("Protocollo", "123/WL/2024, 444/WL/2024", False), ("Numero", "123/WL/2024", False),
    ("Stato", "123/WL/2024", False), ("Attivita", "123/WL/2024", False),
])
def test_references_require_the_whole_literal_cell_and_unique_explicit_header(header, token, valid):
    assert proof._reference([header], [token]) == (token if valid else "")
    assert proof._reference([header, header], [token, token]) == ""


def _sheets(monkeypatch, *, hide=False):
    import test_oristano_intake as ods

    header = ods.row("N.", "Denominazione", "Partita IVA", "Data iscrizione", "Data scadenza")
    second = ods.row("27", ods.NAME, ods.IDENT, "01/09/2026", "01/09/2027")
    if hide:
        second = second.replace("<table:table-row ", '<table:table-row table:visibility="collapse" ')
    raw = ods.ods(
        ods.sheet(ods.row("", times=50), header, ods.row("17", ods.NAME, ods.IDENT, "01/09/2026", "01/09/2027"),
                  label="Sezione I"),
        ods.sheet(ods.row("22", "ANOTHER", "12345678903")),
        ods.sheet(ods.merged("Sezione X"), header, second))
    ods.pin(monkeypatch, raw)
    values = ("", ods.NAME, "", ods.IDENT)
    wanted = {loc: _row(loc, values, area="oristano", section=section)
              for loc, section in (("sheet-1!52", "I"), ("sheet-3!3", "X"))}
    return raw, wanted


def test_second_xml_view_restores_expanded_rows_and_never_uses_headerless_sheet(monkeypatch):
    body, wanted = _sheets(monkeypatch)
    first, excluded, last = list(proof._oristano(body, "listed", wanted))
    assert excluded[2] is None
    original = prior._oristano(body, "listed", wanted)
    a, b = first[-1], last[-1]
    assert a[0] == original[first[0]] and b[0] == original[last[0]]
    assert a[1] == b[1] and a[1].bound
    assert a[2].ordinal == ((1, "17"),) and b[2].ordinal == ((1, "27"),)
    assert a[2].activity == "I" and b[2].activity == "X"
    assert proof._restore(*a[1:]) == first[1] and proof._restore(*b[1:]) == last[1]
    assert "PRIVATE" not in repr(a[1:])
    wanted["sheet-2!1"] = wanted[first[0]]
    with pytest.raises((KeyError, ValueError)):
        list(proof._oristano(body, "listed", wanted))


@pytest.mark.parametrize("defect", ["hidden", "heading", "activity", "cell", "projection"])
def test_failed_second_ods_witness_prevents_agreement(monkeypatch, defect):
    raw, requested = _sheets(monkeypatch, hide=defect == "hidden")
    check = proof._ods_view(raw)
    if defect == "projection":
        requested["sheet-3!3"]["requested_activities"] = ["Sezione III"]
        with pytest.raises(ValueError):
            list(proof._oristano(raw, "listed", requested))
        return
    if defect == "activity":
        check[3, 3] = ("IX", *check[3, 3][1:])
    elif defect == "heading":
        check[3, 2][2][2] = ("C.F.", "")
    elif defect == "cell":
        check[3, 3][2][4] = ("01/01/2026", "")
    monkeypatch.setattr(proof, "_ods_view", lambda blob: check)
    first, _, last = list(proof._oristano(raw, "listed", requested))
    assert first[2][1].bound and not last[2][1].bound


def test_savona_keeps_ordinal_and_transcription_separate_and_blocks_requests(monkeypatch):
    import test_savona_intake as savona

    loc = "page-1!3"
    wanted = {loc: _row(loc, ("", "PRIVATE A SRL", "", "12345678903"), area="savona")}
    originals = savona._pair(monkeypatch)
    monkeypatch.setattr(proof.sv, "DEC23", proof.sv.edition())
    first, second = list(proof._savona(originals["listed"], "listed", wanted))
    assert second[2] is None and first[2][0] == prior._savona(originals["listed"], "listed", wanted)[loc]
    _, attr, link = first[2]
    assert attr.bound and link.ordinal == ((0, "1"),) and link.slot == 3 and link.activity == "Sector"
    assert len(attr.values) == 8 and "PRIVATE" not in repr(attr)
    assert proof._restore(attr, link) == first[1]
    with pytest.raises(ValueError):
        list(proof._savona(originals["applicant"], "applicant", wanted))


def _records():
    rows = {}
    for i, activity in enumerate(["I", "II", "III"]):
        loc = f"page-1!group-{i+1}"
        r = _row(loc, LIST)
        pos = prior._position(r)
        a = proof._Attributes(pos[:2], LISTED, LIST[1:], LIST[5:7],
                              "listed", "role", "123/WL/2024", True)
        rows[pos] = a, proof._Link(loc, (), 0, activity)
    return rows


@pytest.mark.parametrize("change,outcome", [
    ("same", "one_reference_role"), ("calendar_hold", "one_reference_calendar_hold"),
    ("other_hold", "one_reference_other_hold"), ("unbound", "same_attributes_role"),
    ("unbound_calendar_hold", "same_attributes_calendar_hold"), ("unbound_other_hold", "same_attributes_other_hold"),
    ("header", "heading_review"), ("empty", "activity_review"), ("alias", "activity_review"),
    ("digit", "activity_review"), ("punctuation", "activity_review"), ("outside", "outside_evidence"),
    ("reference", "multiple_references"), ("no_dates", "calendar_review"),
    ("one_missing", "calendar_review"), ("dates", "different_calendars"), ("case", "different_attributes"),
    ("note", "different_attributes"), ("half_reference", "different_attributes"),
    ("status", "different_attributes"), ("title", "different_attributes"),
])
def test_one_exact_attribute_block_only_when_every_other_cell_is_identical(change, outcome):
    records = _records()
    pos = next(iter(records))
    attr, link = records[pos]
    if change in {"header", "reference", "no_dates", "one_missing", "dates", "case", "note",
                  "half_reference", "status", "title"}:
        updates = {
            "header": dict(bound=False), "reference": dict(reference="987/WL/2025"),
            "no_dates": dict(dates=()), "one_missing": dict(dates=(LIST[5], None)),
            "dates": dict(dates=(LIST[5], "16-dic-26")), "case": dict(values=(LIST[1].lower(), *LIST[2:])),
            "note": dict(values=LIST[1:-1]+("PRIVATE TEXT",)), "half_reference": dict(reference=""),
            "status": dict(status="other_or_unknown", hold="other_hold"), "title": dict(header=("Attivita", "Name")),
        }
        records[pos] = replace(attr, **updates[change]), link
    if change in {"alias", "digit", "empty", "punctuation"}:
        labels = {"alias": "Sezione II", "digit": "2", "empty": " - ", "punctuation": "I. I."}
        records[pos] = attr, replace(link, activity=labels[change])
    if change.startswith("unbound") or change.endswith("_hold"):
        hold = change.removeprefix("unbound_") if change.endswith("_hold") else "role"
        for k, (a, l) in records.items():
            records[k] = replace(a, hold=hold, reference="" if change.startswith("unbound") else a.reference,
                                 status="listed" if hold == "role" else "other_or_unknown"), l
    veto = {pos} if change == "outside" else set()
    original = deepcopy(records)
    assert proof._classify(list(records), records, veto) == outcome
    assert proof._classify(list(reversed(records)), records, veto) == outcome
    assert original == records
    assert sum(map(len, proof._factor(records).values())) == 3


@pytest.mark.parametrize("defect", ["missing", "duplicate", "wrong_location", "wrong_scope", "cross_role"])
def test_read_back_never_accepts_duplicates_or_a_borrowed_locator_or_scope(defect):
    records = _records()
    batch = list(records)
    pos = batch[-1]
    attr, link = records[pos]
    if defect == "missing":
        del records[pos]
    elif defect == "duplicate":
        batch.append(batch[0])
    elif defect == "wrong_location":
        records[pos] = attr, replace(link, locus=batch[0][2])
    elif defect == "wrong_scope":
        records[pos] = replace(attr, scope=(attr.scope[0], "0"*64)), link
    else:
        scope = (*pos[0][:3], "applicant", pos[0][4])
        records.pop(pos)
        batch[-1] = (scope, *pos[1:])
        records[batch[-1]] = replace(attr, scope=batch[-1][:2]), link
    with pytest.raises((KeyError, ValueError)):
        proof._classify(batch, records, set())


@pytest.mark.parametrize("token,blocked", [
    ("ANOTHER", False), ("", False), ("123/WL/2024", True), ("123/wl/2024", True),
    ("99/WL/2024", False), ("12345678903", True), ("123 456 789 03", True),
    ("EXAMPLE S.R.L.", True), ("EXAMPLE S.R.L. OTHER", False),
])
def test_unselected_rows_can_only_veto_within_the_same_document(token, blocked, public, monkeypatch):
    docs = deepcopy(public)
    body = b"synthetic"
    sha = prior.companies.digest(body)
    docs["venezia-listed"]["sha256"] = sha
    records = _records()
    wanted, fields = {}, {}
    samples = []
    for pos, (attr, link) in records.items():
        r = dict(_row(link.locus, LIST), capture_sha256=sha)
        wanted[link.locus] = r
        fields[prior._position(r)] = observed = ("single_heading", link.activity, LIST[5:7])
        samples.append((link.locus, (link.activity, *LIST[1:]), (observed, replace(attr, scope=(pos[0], sha)), link)))
    samples.append(("page-1!group-4", (token,), None))
    monkeypatch.setattr(proof, "_venezia", lambda *args: samples)
    monkeypatch.setattr(proof, "TOTAL", 3)
    found, veto = proof._read({sha: body}, docs, {"venezia-listed": wanted}, fields)
    assert found.keys() == fields.keys() and veto == (set(found) if blocked else set())


@pytest.mark.parametrize("defect,stage", [
    ("held", "baseline"), ("reconstructed", "baseline"), ("cards", "baseline"), ("new_scope", "baseline"),
    ("reader", "selection"), ("position", "selection"), ("sha", "selection"), ("version", "selection"),
    ("status", "selection"), ("role", "selection"), ("other_pair", "selection"), ("repeated_pair", "selection"),
    ("missing_field", "selection"), ("not_activity", "selection"), ("missing_row", "selection"),
    ("cache_miss", "cells"), ("changed", "cells"), ("interrupted", "cells"), ("unexpected", "cells"),
])
def test_atomic_failures_never_show_private_text_or_call_a_store_method(monkeypatch, public, capsys, defect, stage):
    report, copies, targets, batches, fields = _pilot(monkeypatch, public)
    first, second = batches[0][:2]
    pos = prior._position(first)
    calls = []
    copies.read_digest_verified = lambda *a: calls.append(a)
    if defect == "held":
        report["status"] = "held_previous"
    elif defect == "reconstructed":
        report["reasons"]["card_overlap"] = 0
    elif defect == "cards":
        report["recoverable_cards"] = 0
    elif defect == "new_scope":
        targets["savona-applicants"]["reference_date"] = "2026-01-01"
    elif defect == "reader":
        first["reader_review"] = True
    elif defect == "position":
        first["source_fields"] = second["source_fields"]
    elif defect == "sha":
        first["capture_sha256"] = "0"*64
    elif defect == "version":
        first["parser_version"] = "unknown"
    elif defect == "status":
        first["source_status"] = "pending"
    elif defect == "role":
        first["population_scope"] = "applicant"
    elif defect == "other_pair":
        first["name"] += " OTHER"
    elif defect == "repeated_pair":
        for r in batches[1]:
            r.update(name=first["name"], identifier_field_raw=first["identifier_field_raw"])
    elif defect == "missing_field":
        del fields[pos]
    elif defect == "not_activity":
        fields[pos] = fields[prior._position(second)]
    elif defect == "missing_row":
        batches.pop()
    elif defect == "cache_miss":
        copies.cache.clear()
    elif defect == "changed":
        copies.cache[pos[1]] += b"x"
    else:
        def stop(*args):
            print("PRIVATE")
            logging.error("PRIVATE")
            raise (SystemExit if defect == "interrupted" else ValueError)("PRIVATE")
        monkeypatch.setattr(proof, "_venezia", stop)
    previous = logging.root.manager.disable
    result = proof.run(report, copies, targets, batches, fields)
    assert result == dict(proof.FIXED, status="held_"+stage)
    assert not proof.complete(result) and not calls and capsys.readouterr() == ("", "")
    assert logging.root.manager.disable == previous


def _groups(size):
    return [2]*(size//2-1)+[2+size%2]


@pytest.mark.parametrize("totals", [
    [483], [2, 481], [18, 465], [23, 460], [33, 450], [60, 120, 303], [83, 100, 300],
    [165, 165, 153], [53, 56, 22, 100, 252], [120, 80, 120, 163], [201, 202, 80],
    [240, 243], [219, 180, 84], [99, 99, 116, 22, 55, 92],
])
def test_no_small_cells_complements_or_subtractable_unions_from_existing_totals(totals):
    # The all-double scenario with one triple also withholds the overall pair count.
    result = proof._summary({k: _groups(n) for k, n in zip(proof.OUTCOMES, totals)})
    assert proof.complete(result) and result["literal_pairs"] is None
    masked = [k for k, v in result["outcomes"].items() if v is None]
    shown = [n for n in result["outcomes"].values() if n]
    assert len(masked) != 1 and (not masked or sum(shown) <= 463)
    for n in range(1, len(shown)+1):
        for chosen in combinations(shown, n):
            for value in (sum(chosen), 483-sum(chosen)):
                assert value in (0, 483) or min(value, 483-value) >= 20
                if value not in (0, 483):
                    assert all(not 0 < abs(value-a) < 10 for a in proof.ANCHORS)


def test_ten_pairs_are_required_even_for_groups_with_many_sections():
    first, second, third = proof.OUTCOMES[:3]
    counts = {first: [10]*5, second: [5]*50, third: [3]*61}
    result = proof._summary(counts)
    assert proof.complete(result)
    assert result["outcomes"][first] is result["literal_pairs"] is None
    assert sum(v is None for v in result["outcomes"].values()) >= 2
    assert proof.complete(proof._summary({first: [483]}))
    assert set(proof._summary({first: [483]})["outcomes"].values()) == {None}


@pytest.mark.parametrize("defect", [
    "held", "additional", "missing", "unknown", "counts", "approval", "card", "recoverable",
    "small", "pair", "subtractable", "hidden", "negative", "float", "bool", "zero", "wrong_type", "private",
])
def test_gate_rejects_malformed_or_unsafe_summaries(defect):
    first, second = proof.OUTCOMES[:2]
    result = proof._summary({first: [3]*80, second: [3]*81})
    assert proof.complete(result)
    table = result["outcomes"]
    if defect == "additional":
        result["new"] = "PRIVATE"
    elif defect == "missing":
        del result["selected"]
    elif defect == "unknown":
        del table[first]
    elif defect == "counts":
        table[first] = 241
    elif defect == "approval":
        result["approvals"] = True
    elif defect == "card":
        result["publication_approved"] = 0
    elif defect == "recoverable":
        result["recoverable_cards"] = 0
    elif defect == "small":
        table[first], table[second] = 7, 476
    elif defect == "pair":
        result["literal_pairs"] = 119
    elif defect == "subtractable":
        table[first], table[second] = 80, 403
    elif defect == "hidden":
        table[first] = None
    elif defect == "negative":
        table[first] = -1
    elif defect == "float":
        table[first] = 240.0
    elif defect == "bool":
        table[proof.OUTCOMES[-1]] = False
    elif defect == "zero":
        table[first] = table[second] = 0
    elif defect == "wrong_type":
        result = None
    elif defect == "private":
        table["PRIVATE"] = 0
    elif defect == "held":
        result["status"] = "held_cells"
    assert not proof.complete(result)


@pytest.mark.parametrize("items", [[2], [1, 482], [483.0], [True, 482], [-2, 485]])
def test_totals_must_be_exhaustive_and_whole_repeated_groups(items):
    with pytest.raises(ValueError):
        proof._summary({proof.OUTCOMES[0]: items})
    with pytest.raises(ValueError):
        proof._summary({"private": [483]})


@pytest.mark.parametrize("defect", ["omitted", "ordinal", "position", "column", "worksheet"])
def test_full_physical_row_round_trip_refuses_activity_loss_or_wrong_column(defect):
    attr, link = next(iter(_records().values()))
    original = (link.activity, *LIST[1:])
    assert proof._restore(attr, link) == original
    if defect == "omitted":
        attr = replace(attr, values=attr.values[:-1])
    elif defect == "ordinal":
        link = replace(link, ordinal=((0, "2"),))
    elif defect == "position":
        link = replace(link, slot=99)
    elif defect == "column":
        assert proof._restore(attr, replace(link, slot=2)) != original
        return
    else:
        link = replace(link, slot=-1)
    with pytest.raises(ValueError):
        proof._restore(attr, link)


@pytest.mark.parametrize("old,new", [(True, True), (True, False), (False, True), (False, False)])
def test_both_guards_run_once_and_reject_independently(tmp_path, monkeypatch, capsys, old, new):
    from white_list_archive.semantic import brescia_replay as runner
    ref = "refs/heads/main"
    sha = "1" * 40
    repo = "colazeta/italian-anti-mafia-whitelist"
    path = tmp_path / "push.json"
    for k, v in dict(REPOSITORY=repo, JOB="protected-pairs", EVENT_NAME="push", REF=ref,
                     SHA=sha, EVENT_PATH=str(path)).items():
        monkeypatch.setenv("GITHUB_" + k, v)
    calls = []

    def run(*args, activity):
        calls.append(True)
        counts = dict.fromkeys(proof.OUTCOMES, 0)
        counts["one_reference_calendar_hold"], counts["one_reference_role"] = 243, 240
        activity.update(proof.EXPECTED, outcomes=counts, literal_pairs=161)
        if not new:
            activity["other"] = "NEVER COPY"
        return dict(baseline(), repeated=521 if old else 500)

    def invoke(msg):
        path.write_text(json.dumps(dict(ref=ref, after=sha, repository=dict(full_name=repo),
                                        head_commit=dict(id=sha, message=msg))))
        return runner._selected_diagnostics(msg, None, "file", [], [], [])

    monkeypatch.setattr(prior, "run", run)
    for msg in ("[activity-groups]", "[activity-groups] [partial-sources] [activity-groups]",
                "[activity-groups] [partial-sources] suffix[activity-groups]"):
        with pytest.raises(SystemExit, match="Unverified"):
            invoke(msg)
    errors = invoke("[partial-sources] [activity-groups]")
    assert calls == [True]
    assert ("partial-sources" in errors) != old and ("activity-groups" in errors) != new
    out = capsys.readouterr().out
    assert out.count("Activity groups") == out.count("Partial sources") == 1
    assert "NEVER COPY" not in out


def test_private_membership_is_disjoint_complete_and_deterministic(monkeypatch, public):
    import fiscal_partial_sheets as sheets
    _, copies, targets, repeated, fields = _pilot(monkeypatch, public)
    batches, needed = proof._select(targets, repeated, fields)
    records, veto = proof._read(copies.cache, targets, needed, fields)
    singles = [[_row(f"page-99!group-{i}", LIST)] for i in range(112)]
    for r, in singles:
        fields[prior._position(r)] = ("single_heading", None, None)
    scope, sha, _ = prior._position(singles[0][0])
    rest = set(fields) | {(scope, sha, f"page-100!group-{i}") for i in range(1002)}
    links = sheets._links(targets, rest, singles, batches, records, veto, fields)
    assert links == sheets._links(targets, rest, singles[::-1], batches[::-1], records, veto, fields)
    assert sum(len(g["locations"]) for g in links) == 1597
    assert sum(g["outcome"] == "one_reference_calendar_hold" for g in links) == 81
    assert all(set(g) == {"source_key", "sha256", "kind", "outcome", "locations"} for g in links)
    with pytest.raises(ValueError):
        sheets._links(targets, rest, [singles[0], *singles[:-1]], batches, records, veto, fields)
