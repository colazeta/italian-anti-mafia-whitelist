"""Public selection metadata, synthetic sources and in-memory evidence only."""
from collections import Counter
from copy import deepcopy
from datetime import datetime
import gzip
from io import BytesIO
from itertools import combinations
import json
import logging
from pathlib import Path
import sys
from types import SimpleNamespace

import openpyxl
import pytest

from test_fiscal_access_residue import number, population, published
from white_list_archive.publishing import companies

sys.path.insert(0, str(Path("scripts").resolve()))
import fiscal_access_dossier as audit


PATH = "local/registry.json"
NAME = "Fixture Impianti Srl"
DAY = "2024-01-03"
FIXED = dict(publication_approved=False, decision_only_cards=None, recoverable_cards=None, writes=0)


def test_public_selection_exact_files_and_disjoint_scope(population, monkeypatch):
    current, _, supplied, _ = population
    groups = audit.national._groups(PATH, current, supplied)
    targets = audit.residue._scope(PATH, current, groups)
    plan = audit._plan(targets)
    pins = [p for docs in plan.values() for p in docs]
    assert len(targets) == 18 and len(plan) == 16 and len(pins) == 25
    assert {targets[k]["authority_key"] for k in targets.keys() - plan.keys()} == {"vicenza", "rieti"}
    assert not targets.keys() & (audit.mixed.CARDS.keys() | audit.national.TARGETS.keys())
    assert sum(p["byte_size"] for p in pins) == 9430368
    assert audit._digest(audit.receipts.PINS) == audit.PINS
    import depth_workbooks
    original = depth_workbooks.pins
    monkeypatch.setattr(depth_workbooks, "pins", lambda area: original(area)[::-1])
    with pytest.raises(ValueError):
        audit._plan(targets)


def test_private_callback_never_changes_the_original_counts_or_the_supplement(population):
    current, _, supplied, _ = population
    before = deepcopy(supplied)
    groups = audit.national._groups(PATH, current, supplied)
    targets = audit.residue._scope(PATH, current, groups)
    ordinary = audit.residue._classify(targets, groups)
    reviews = []
    assert audit.residue._classify(targets, groups, reviews=reviews) == ordinary
    assert Counter(q for *_, q in reviews) == {k: ordinary[k] for k in audit.QUEUES}
    assert supplied == before
    for source, name, code, queue in reviews:
        assert bool(audit.fiscal.receipt(targets[source])[0]) == (queue == "dossier_review")
        assert companies.valid_number(code) and companies.corporate_name(name)[1] == name
    # Synthetic totals must not be accepted under the actual protected proof.
    with pytest.raises(ValueError):
        audit._selection(PATH, current, supplied)


def test_verona_earlier_aggregate_is_a_temporary_view_only():
    code = number(77)
    row = dict(name=NAME, identifier_field_raw="IT"+code, identifiers=[code])
    groups = {("verona", "", "verona-observed-20261226"): [row], ("other", "", "other"): [dict(row)]}
    before = deepcopy(groups)
    one, two = audit._baseline(groups)
    assert one["identifiers"] == [] and two["identifiers"] == [code]
    assert one["identifier_field_raw"] == two["identifier_field_raw"] == "IT"+code
    assert groups == before


def _research(targets, groups, monkeypatch):
    pins, objects, calls = {}, {}, []
    for item in targets.values():
        if not audit.fiscal.receipt(item)[0]:
            continue
        area = item["authority_key"]
        meta = audit.receipts.six.OBSERVATIONS[area]
        listed = item["population_scope"] == "listed"
        data = dict(schema_version=2, prefettura="La Spezia" if area == "la-spezia" else area.title(),
                    osservazione=item["reference_date"], fonte=item["source_url"])
        if area != "la-spezia":
            data["sha256_fonte"] = meta["sha256"]
        if area == "trieste":
            data["sezione"] = "I"
        records, pairs = [], []
        for row in groups[audit.fiscal.key(item)]:
            fields = audit.receipts.six.linkage_fields(row["identifier_field_raw"])
            fields.update(denominazione=row["name"])
            fields["data_iscrizione" if listed else "data_domanda"] = DAY
            records.append(fields)
            pairs.append((row["name"], DAY))
        data["iscrizioni" if listed else "domande"] = records
        raw = companies.encode(data)
        digest = companies.digest(raw)
        pins[area] = len(raw), digest, audit._digest(audit.receipts.six.project(area, pairs))
        objects[f"history/v1/observations/{digest}.json.gz"] = gzip.compress(raw)
    monkeypatch.setattr(audit.receipts, "PINS", pins)
    monkeypatch.setattr(audit, "PINS", audit._digest(pins))

    def get_object(*, Bucket, Key):
        assert Bucket == "test"
        calls.append(Key)
        return {"Body": BytesIO(objects[Key])}

    store = SimpleNamespace(client=SimpleNamespace(get_object=get_object), config=SimpleNamespace(bucket="test"))
    return store, objects, calls


@pytest.fixture
def frozen(population, monkeypatch):
    current, _, supplied, _ = population
    # Deliberately concentrate each synthetic queue on a different role.
    seen = Counter()
    for i, row in enumerate(supplied):
        source = row["source_key"]
        if source in audit.national.TARGETS or "fiscal_hold" in row:
            continue
        seen[source] += 1
        limit = {"vercelli-observed-20261226": 70, "novara-observed-20261221": 198}.get(source, 0)
        row["name"] = f"Fixture{i} Impianti Srl" if seen[source] <= limit else f"Fixture{i}"
    groups = audit.national._groups(PATH, current, supplied)
    targets = audit.residue._scope(PATH, current, groups)
    counts = audit.residue._classify(targets, groups)
    assert {k: counts[k] for k in audit.QUEUES} == audit.QUEUES
    monkeypatch.setattr(audit, "BASE_RESIDUE", audit._digest(audit.residue._summary(counts)))
    monkeypatch.setattr(audit, "BASE_FISCAL", audit._digest(audit.fiscal.measure(audit._baseline(groups))))
    store, objects, calls = _research(targets, groups, monkeypatch)
    monkeypatch.setattr(audit, "_products", lambda *_: {"series": []})
    return store, current, supplied, objects, calls


def test_protected_contract_counts_only_exact_dated_rows(frozen, monkeypatch, capsys):
    store, current, supplied, _, calls = frozen
    before = deepcopy(supplied)

    def physical(s, plan, review):
        assert s is store and len(plan) == 16
        by_source = Counter()
        for code, (source, name, queue) in review.pairs.items():
            n = by_source[source]
            by_source[source] += 1
            date = "03/01/2024"
            if queue == "dossier_review" and n < 20:
                date = "04/01/2024"
            if queue == "source_review" and n < 50:
                name = name.upper()
            row = name, code, date
            loc = (review.targets[source]["sha256"], n+1)
            review.observe(loc, row)
            review.add(source, loc, row, (0, 1, 2), True, True)

    monkeypatch.setattr(audit, "_physical", physical)
    result = audit.run(store, PATH, current, supplied)
    assert result == dict(FIXED, status="compared", national_series=188, detailed=85088, series=18,
                          selected=2401, rows=268, receipt_rows=266, dossier_review=70, source_review=198,
                          outcomes=audit._summary(Counter(privacy_review=198, semantic_review=20, literal_review=50)))
    assert result["outcomes"]["privacy_review"] == 198
    assert len(set(calls)) == len(calls) == 6 and supplied == before
    assert not any(v in json.dumps(result) for v in ("Fixture", "vercelli", number(10), DAY, "locator", "sha256"))
    assert capsys.readouterr() == ("", "")


def test_unbound_selection_and_research_file_are_rejected(frozen):
    store, current, supplied, objects, calls = frozen
    assert audit.run(store, PATH, current, supplied[:-1]) == dict(FIXED, status="held_selection")
    assert not calls
    original = next(row for row in supplied if row["authority_key"] == "vercelli")
    original["name"] = "Changed Impianti Srl"
    assert audit.run(store, PATH, current, supplied) == dict(FIXED, status="held_receipts")
    assert calls
    objects.clear()
    assert audit.run(store, PATH, current, supplied) == dict(FIXED, status="held_receipts")


def test_no_detail_on_failure_and_restore_logging(monkeypatch, capsys, caplog):
    def fail(*args):
        logging.critical(NAME)
        print(NAME, file=sys.stderr)
        print(NAME)
        raise SystemExit(NAME)
    previous = logging.root.manager.disable
    monkeypatch.setattr(audit, "_products", fail)
    assert audit.run(None, PATH, [], []) == dict(FIXED, status="held_products")
    assert logging.root.manager.disable == previous and capsys.readouterr() == ("", "")
    assert NAME not in caplog.text


def test_original_must_match_size_and_digest_and_only_read_verified_is_allowed():
    raw = b"fixture"
    pin = dict(sha256=companies.digest(raw), byte_size=len(raw))
    received = []
    store = SimpleNamespace(read_verified=lambda p: received.append(p) or raw)
    assert audit._original(store, pin) == raw and received == [pin]
    for changed in (dict(pin, byte_size=len(raw)+1), dict(pin, sha256="0"*64), dict(pin, byte_size=4_000_000)):
        with pytest.raises(ValueError):
            audit._original(store, changed)
    assert len(received) == 3


def _one(area="novara", role="applicant", name=NAME, code=None, queue="source_review", digest="a"*64):
    code = code or number(55)
    item = dict(source_key="src", population_scope=role, reference_date="2026-12-26",
                authority_key=area, presences=30, sha256=digest)
    return audit._Review({"src": item}, [("src", name, code, queue)]), item, code


@pytest.mark.parametrize("change, expected", [
    ("ok", "privacy_review"), ("duplicate", "physical_review"), ("other_role", "physical_review"),
    ("second", "literal_review"), ("spaces", "literal_review"), ("case", "literal_review"),
    ("date", "semantic_review"), ("future", "semantic_review"), ("historical", "semantic_review"),
    ("time", "semantic_review"), ("different_day", "semantic_review"), ("note", "semantic_review"),
    ("another_code", "conflict_review"), ("truncated", "conflict_review"),
    ("different_form", "conflict_review"), ("public_name", "conflict_review"),
    ("public_code", "conflict_review"), ("public_alias", "conflict_review"),
    ("unclassified", "personal_review"),
])
def test_evidence_vetoes_are_local_and_never_fill_missing_fields(change, expected):
    name = "Fixture Srl" if change == "unclassified" else NAME
    review, _, code = _one(name=name, queue="dossier_review")
    day = {"future": "27/12/2026", "historical": "01/01/2011", "date": "31/02/2025",
           "time": datetime(2024, 1, 3, 10)}.get(change, "03/01/2024")
    text = {"case": name.upper(), "spaces": name.replace(" ", "")}.get(change, name)
    row = text, code, day
    loc = ("page", 1, 1)
    review.observe(loc, row)
    review.add("other" if change == "other_role" else "src", loc, row, (0, 1, 2),
               change != "second", change != "note")
    if change == "duplicate":
        review.add("src", ("page", 2, 1), row, (0, 1, 2), True, True)
    elif change == "another_code":
        review.observe(("other", 1), (name, number(3)))
    elif change == "truncated":
        review.observe(("other", 2), (code[1:],))
    groups = {"src": [dict(name=name, identifier_field_raw=code)]}
    if change == "different_form":
        groups["other"] = [dict(name="Fixture Impianti S.p.A.")]
    card = dict(identifier="", name="")
    if change == "public_name":
        card["previous_name"] = name
    if change == "public_code":
        card["source_codes"] = [dict(value=code)]
    if change == "public_alias":
        card["abbreviation"] = name
    review.compare(groups, {"series": [{"rows": [card]}]})
    dates = {("src", name, code): ["2024-01-02" if change == "different_day" else DAY]}
    assert review.reason(code, dates) == expected
    if expected == "privacy_review":
        assert review.classify(dates) == {"small_group_review": 1}


@pytest.mark.parametrize("text", [
    "Fixture Impianti Di Persona Srl", "A Impianti Srl", "Fixture Impianti Srl PEC",
    "Fixture Impianti Srl In liquidazione", "Fixture Impianti SAS", "Fixture Impianti Srl SPA",
    "Fixture Impianti SRL Tel 12345", "Fixture Impianti Srl\n", "Fixture Impianti Socio Unico Srl",
])
def test_privacy_hold_on_links_aliases_status_and_contacts(text):
    assert not audit._privacy(text)


@pytest.mark.parametrize("change", ["plain", "amount", "hidden", "formula", "notes", "wrongrole", "repeated"])
def test_real_worksheet_visibility_date_and_explicit_heading(monkeypatch, change):
    import depth_terni

    review, item, code = _one("terni", "listed")
    book = openpyxl.Workbook()
    tab = book.active
    tab["A10"] = "Foglio"
    tab.append(["Ragione Sociale", "Sede Legale", "", "Codice Fiscale",
                "Data istanza" if change == "wrongrole" else "Data Iscrizione", "Data Scadenza", "Stato"])
    row = [NAME, "Test", None, int(code) if change == "amount" else code,
           datetime(2026, 6, 3), datetime(2027, 6, 3), None]
    tab.append(row)
    if change == "hidden":
        tab.row_dimensions[12].hidden = True
    if change == "formula":
        tab["F12"] = "=E12+365"
    if change == "notes":
        tab["G12"] = "Rinnovo"
    if change == "repeated":
        tab.append(row)
    output = BytesIO()
    book.save(output)
    book.close()
    monkeypatch.setattr(depth_terni, "_LAST", 13 if change == "repeated" else 12)
    monkeypatch.setattr(depth_terni, "_PREVIOUS", 1)
    audit._workbook(output.getvalue(), item, review)
    expected = {"plain": "privacy_review", "notes": "semantic_review", "wrongrole": "semantic_review"}
    assert review.reason(code, {}) == expected.get(change, "physical_review")


def test_novara_real_xml_and_reader_agree_on_the_dated_application(monkeypatch):
    from test_depth_novara import requests, workbook
    import depth_novara

    review, item, code = _one()
    rows = requests()
    rows[1][0], rows[1][3] = NAME, code
    monkeypatch.setitem(depth_novara._HEIGHT, "applicant", 11)
    monkeypatch.setitem(depth_novara._SHAPE, "applicant", (0, 0, 11))
    audit._workbook(workbook(rows), item, review)
    assert review.reason(code, {}) == "privacy_review"
    assert review.fields[code][0].location == ((item["sha256"], 1, 2), (0, 3, 5))
    assert review.fields[code][0].day == "2026-01-01"


def test_html_both_engines_and_same_date_without_exposing_other_cells():
    from white_list_archive.acquisition.la_spezia_archive_preflight import _HEADER_CONTRACTS

    columns = "".join(f"<th>{k}</th>" for k in _HEADER_CONTRACTS["applicant"])
    html = f"<html><body><h1>imprese hanno richiesto iscrizione</h1><table><tr>{columns}</tr>"
    for i in range(13):
        html += (f"<tr><td>Fixture{i} Impianti Srl</td><td>Test</td><td></td>"
                 f"<td>{number(i)}</td><td>Test</td><td>03/01/2024</td><td></td></tr>")
    raw = (html+"</table></body></html>").encode()
    review, item, code = _one("la-spezia", name="Fixture5 Impianti Srl", code=number(5), digest=companies.digest(raw))
    audit._html(raw, item, review)
    assert review.reason(code, {}) == "privacy_review"
    assert review.fields[code][0].day == DAY
    changed = raw.replace(b"<table>", b"<table hidden>")
    with pytest.raises(ValueError):
        audit._html(changed, dict(item, sha256=companies.digest(changed)), review)


def test_pdf_assessment_uses_the_role_and_whole_rows():
    assert audit._header([["Ragione Sociale", "Sede Legale", "Data Iscrizione"]], "listed") is None
    assert audit._header([["Ragione Sociale", "Codice Fiscale", "Data istanza"]], "listed") is None
    assert audit._pdf_columns("verona", "applicant", [None]*5, 1, None) == (0, 2, 4)
    assert audit._pdf_columns("ragusa", "applicant", [None]*7, 1, None) == (0, 3, 5)
    assert audit._pdf_columns("ragusa", "listed", [None]*9, 1, None) == (0, 5, 6)
    assert audit._pdf_columns("verbano-cusio-ossola", "applicant", [None]*9, 1, None) is None
    for role, width in (("applicant", 9), ("listed", 11)):
        row = [""]*width
        cols = audit._pdf_columns("vibo-valentia", role, row, 0, None)
        assert not audit._pdf_semantic("vibo-valentia", role, row, cols)
        row[-3] = "Iscritta" if role == "listed" else "In istruttoria"
        assert audit._pdf_semantic("vibo-valentia", role, row, cols)
        row[-1] = "Note"
        assert not audit._pdf_semantic("vibo-valentia", role, row, cols)


def test_native_word_position_does_not_follow_sorted_keys(monkeypatch):
    import depth_rovigo as rov

    raw = b"fixture"
    review, item, code = _one("rovigo", "listed", digest=companies.digest(raw))
    word = rov.word
    monkeypatch.setitem(word._DEC21_PINS, "listed", (item["sha256"], len(raw)))
    cols = {"name": [0], "identifier": [3], "listing_date": [5], "expiry_date": [6], "status": [7]}
    def row(name, value):
        return [name, "", "", value, "", "03/01/2024", "03/01/2025", ""]
    left = [row("ZZZ", number(10)), row("Skipped", number(11)), row(NAME, code)]
    right = [left[0], left[2]]
    monkeypatch.setattr(word, "_native", lambda data: (left, []))
    monkeypatch.setattr(word, "_docbook", lambda data: (right, []))
    monkeypatch.setattr(word, "_reconcile", lambda rows, *_: ({}, [(i, r, cols) for i, r in enumerate(rows)], None))
    result = dict(order_verified=True, ambiguous_gap=False, candidate_keys=285, prefix_matches=1, aligned_rows=2)
    monkeypatch.setattr(word, "_listed_reviews", lambda *_: {"rovigo_ordered_review": result})
    audit._word(raw, item, review)
    assert review.reason(code, {}) == "privacy_review"
    assert review.fields[code][0].location == ((item["sha256"], 3), (0, 3, 5))
    result["ambiguous_gap"] = True
    with pytest.raises(ValueError):
        audit._word(raw, item, review)


def test_anti_subtraction_including_unions_and_prior_queues():
    for split in ((9, 13, 61, 70, 115), (6, 262), (1, 6, 20, 32, 209), (70, 198),
                  (11, 12, 245), (14, 58, 60, 136), (20, 35, 40, 55, 60, 58)):
        totals = Counter(dict(zip(audit.OUTCOMES, split)))
        report = audit._summary(totals)
        visible = [n for n in report.values() if n]
        hidden = [totals[k] for k, v in report.items() if v is None]
        assert not hidden or len(hidden) >= 2 and sum(hidden) >= 10
        for n in range(1, len(visible)+1):
            for subset in combinations(visible, n):
                for size in (sum(subset), 268-sum(subset)):
                    if size not in (0, 268):
                        assert not any(0 < abs(size-anchor) < 10 for anchor in (0, 70, 198, 266, 268))
    with pytest.raises(ValueError):
        audit._summary(Counter(privacy_review=267))


def test_synthetic_pdf_requires_independent_rectangles_and_exact_name(monkeypatch):
    # The protected environment installs PyMuPDF in addition to the dev set.
    fitz = pytest.importorskip("fitz")
    from test_single_pdf_intake import _synthetic

    raw = _synthetic(("Denominazione", "Codice fiscale", "Data iscrizione", "Settore"), 1)
    code = number(16)
    raw = raw.replace(b"(00000000000)", b"("+code.encode()+b")").replace(b"(PRIVATE)", b"(ECO SRL)")
    pin = dict(sha256=companies.digest(raw))
    for altered in (False, True):
        review, item, _ = _one("isernia", "listed", name="ECO SRL", code=code, digest=pin["sha256"])
        if altered:
            original = fitz.Page.get_textbox
            monkeypatch.setattr(fitz.Page, "get_textbox",
                                lambda *a, **kw: original(*a, **kw).replace("ECO SRL", "Eco Srl"))
        audit._pdf(raw, pin, item, review)
        assert review.reason(code, {}) == ("literal_review" if altered else "privacy_review")
        field, = review.fields[code]
        assert field.location == ((pin["sha256"], 1, 1, 2), (0, 1, 2))
        assert field.day == "2026-12-01"


@pytest.mark.parametrize("change", ["plain", "repeat", "conflict", "formula", "hidden", "outside", "note"])
def test_terni_members_recover_coordinates_without_resolving_holds(change, monkeypatch):
    import depth_terni as reader
    import fiscal_workbooks as books
    import terni_members as links

    monkeypatch.setattr(reader, "_PREVIOUS", 1)
    code = number(55)
    source = links.SOURCE
    item = dict(source_key=source, authority_key="terni", population_scope="listed",
                sha256=reader.DIGEST, reference_date="2026-12-21")
    review = audit._Review({source: item}, [(source, NAME, code, "source_review")])
    tab = openpyxl.Workbook().active
    tab["A10"] = "Foglio"
    tab.append(["Ragione Sociale", "Sede Legale", "", "Codice Fiscale",
                "Data Iscrizione", "Data Scadenza", "Stato"])
    row = [NAME, "Test", None, code, datetime(2026, 6, 3), datetime(2027, 6, 3), None]
    tab.append(row)
    if change != "plain":
        tab.append(row)
    if change == "conflict":
        tab["D13"] = number(56)
    if change == "formula":
        tab["D13"] = "=D12"
    if change == "hidden":
        tab.row_dimensions[13].hidden = True
    if change == "note":
        tab["G13"] = "Rinnovo"
    if change == "outside":
        tab["E13"] = None
    monkeypatch.setattr(reader, "_LAST", tab.max_row)
    out = BytesIO()
    tab.parent.save(out)
    grids, members = [], []
    audit._workbook(out.getvalue(), item, review, membership=grids)
    rows, formulas, physical, hidden = grids[0]
    groups = books.terni_groups(rows, formulas, physical, members=members)
    assert groups == books.terni(out.getvalue())
    assert members == ([[12]] if change in ("plain", "outside") else [[12, 13]])
    if change in ("formula", "conflict"):
        assert groups["listed"][0][1] is getattr(books, change.upper()+"_HOLD")
    else:
        record = dict(name=NAME, identifier_field_raw=code)
        status = links._evidence(review, record, members[0], rows, hidden)
        assert status == {"plain": "privacy_review", "repeat": "same_rows_held"}.get(change, "held")
        if change == "repeat":
            assert review.reason(code, {}) == "physical_review"


def test_terni_private_membership_roundtrip_and_selection_drift():
    from test_recover_five_cells import Store
    import terni_members as links
    import fiscal_workbooks as books

    pin, = books.pins("terni")
    item = dict(source_key=links.SOURCE, authority_key="terni", population_scope="listed",
                sha256=pin["sha256"], reference_date=pin["observed_on"], presences=383,
                date_basis="observation", register_key="terni-white-list", authority_name="Synthetic",
                source_url=pin["url"], coverage="documentary_only", digest_basis="raw")
    review = audit._Review({links.SOURCE: item}, [])
    rows = {i: ("Private "+str(i), "Seat", None, number(i), datetime(2026, 6, 1),
                datetime(2027, 6, 1), None) for i in range(12, 395)}
    for i in range(12, 24):
        rows[i+383] = (*rows[i][:3], number(i+383), *rows[i][4:])
    physical = {(i, j): row[j-1] for i, row in rows.items() for j in (1, 2)}
    grid = (rows, {(i, 4) for i in range(24, 28)}, physical, set())
    selected = books.project("terni", [item], books.terni_groups(*grid[:3]),
                             {"listed": dict(pin, day=pin["observed_on"])})
    key = audit.fiscal.key(item)
    payload = links.recover(grid, review, {key: selected}, [item])
    assert payload["private_review"] == []
    assert payload["links"][0] == dict(ordinal=1, workbook_rows=[12, 395], review="conflict")
    assert payload["links"][12]["review"] == "formula"
    assert "Private " not in json.dumps(payload)
    store = Store()
    for attempt in range(2):
        receipt = links.retain(store, payload)
        assert receipt["reused"] is bool(attempt)
        assert receipt["occurrences"] == 395 and receipt["observations"] == 383
        assert receipt["publications"] == 0 and "links" not in receipt
    assert len(store.creations) == 1
    with pytest.raises(ValueError):
        links.recover(grid, review, {key: selected[::-1]}, [item])


@pytest.mark.parametrize("change", ["wrap", "case", "number", "day", "note", "duplicate"])
def test_word_wrap_proof_preserves_exact_cells_and_holds(change):
    review, _, code = _one(area="rovigo")
    row = NAME, code, "03/01/2024"
    raw = NAME.replace(" ", "\x0b"), code, row[2]
    other = list(row)
    if change == "case":
        other[0] = NAME.upper()
    if change == "number":
        other[1] += " "
    if change == "day":
        other[2] += " "
    review.observe(("digest", 1), row)
    audit._word_field(review, "src", "digest", ([raw],), ([other],), 0, 0,
                      row, (0, 1, 2), change != "note")
    assert review.reason(code, {}) == "literal_review"
    if change in ("case", "number", "day"):
        assert not review.layout
        return
    assert review.layout == {("digest", 1): NAME}
    review.fields[code][0] = review.fields[code][0]._replace(corroborated=True)
    if change == "duplicate":
        review.observe(("digest", 2), row)
    assert review.reason(code, {}) == {"wrap": "privacy_review", "note": "semantic_review",
                                       "duplicate": "conflict_review"}[change]


def test_pdf_comparison_keys_are_never_used_as_display_names(monkeypatch):
    import fiscal_original_names as original
    from white_list_archive.publishing import documentary_depth as depth

    targets = {s["source_key"]: s for a in ("vibo-valentia", "ragusa") for s in depth.groups(a)}
    groups = {audit.fiscal.key(s): [] for s in targets.values()}
    source = next(s for s in targets.values() if s["authority_key"] == "vibo-valentia")
    key = source["source_key"]
    compact = "".join(NAME.casefold().split())
    entries = [dict(source, name=compact+str(i), identifier_field_raw=number(100+i)) for i in range(6)]
    groups[audit.fiscal.key(source)] = entries
    monkeypatch.setattr(audit, "_plan", lambda items: dict.fromkeys(items, []))

    def physical(store, plan, review):
        for i, record in enumerate(entries):
            loc = ("pdf", i)
            code = record["identifier_field_raw"]
            text = NAME+str(i)+("!" if i == 1 else "")
            row = (text, code, "03/01/2024" if i != 5 else "")
            review.observe(loc, row)
            review.add(key, loc, row, (0, 1, 2), False, i != 2)
            if i != 3:
                review.layout[loc] = text
            if i == 4:
                review.observe(("other", i), row)

    monkeypatch.setattr(audit, "_physical", physical)
    revised, recovered, _ = original._restore(None, targets, groups)
    after = revised[audit.fiscal.key(source)]
    assert list(recovered) == [number(100)]
    assert after[0]["name"] == NAME+"0" and entries[0]["name"] == compact+"0"
    assert after[1:] == entries[1:]
    assert original._literal("ragusa", "listed", NAME, NAME.replace(" ", ""))
    assert not original._literal("ragusa", "listed", NAME, compact)
    assert not original._literal("ragusa", "applicant", NAME, NAME.replace(" ", ""))


def test_private_replay_survives_promotion_of_its_output(monkeypatch):
    import fiscal_original_names as original

    payload = dict(schema_version=1, observations=[{"name": NAME}]*210)
    monkeypatch.setattr(original, "_project", lambda *_: payload)
    monkeypatch.setattr(original, "_retain", lambda _, obj: (audit._digest(obj), True))
    monkeypatch.setattr(original.consultation, "COUNT", 210)
    result = original.retain(None, None, None, None)
    assert result["count"] == 210 and result["reused"] and not result["publications"]
    assert original.BASE_COUNT == 194 and original.BASE_SIZE == 43593


def test_verona_replay_keeps_exact_prefixed_cell_and_requires_prior_token():
    import fiscal_bound_sheets as bound
    _, item, code = _one(area="verona")
    item.update(register_key="verona-white-list", presences=1)
    scope = audit.fiscal.key(item)
    row = dict(item, name=NAME, identifier_field_raw="IT"+code, identifiers=[code])
    targets = {"src": item}
    groups = {scope: [row]}
    revised, originals = bound._comparison(targets, groups)
    assert row["identifier_field_raw"] == "IT"+code
    reviews = []
    audit.residue._classify(targets, revised, reviews=reviews)
    assert reviews == [("src", NAME, code, "source_review")]
    view = bound._Bound(targets, reviews, originals)
    assert not view.wanted("src", code)
    loc = ("page", 1, 1)
    cells = (NAME, "IT"+code, "03/01/2024")
    view.observe(loc, cells)
    view.add("src", loc, cells, (0, 1, 2), True, True)
    assert view.reason(code, {}) == "privacy_review"
    view.observe(("other", 2), (code,))
    assert view.reason(code, {}) == "conflict_review"
    row["identifiers"] = [number(2)]
    assert bound._comparison(targets, groups)[1] == {}


@pytest.mark.parametrize("padded,good", [(" {}\r", True), ("{}0", False), ("{}.", False)])
def test_rovigo_edge_padding_cannot_repair_number_or_date(padded, good):
    import fiscal_bound_sheets as bound
    _, item, code = _one(area="rovigo")
    view = bound._Bound({"src": item}, [("src", NAME, code, "source_review")],
                        {("src", code): [(NAME, code)]})
    row = (NAME, code, "03/01/2024")
    other = (NAME, padded.format(code), padded.format(row[2]))
    view.padding("src", ("doc", 1), row, other, row, (0, 1, 2))
    assert bool(view.layout) is good


def test_terni_extended_binding_still_requires_distinct_labels():
    from fiscal_bound_sheets import _Bound
    row = ["Ragione sociale", "Sede", "", "P. IVA / C. F.", "Data iscrizione", "Scadenza", "Stato"]
    assert _Bound.terni_header([()] * 10 + [row])
    for column, replacement in ((4, "Data domanda"), (1, "CF"), (3, ""), (5, "Verifica")):
        changed = row.copy()
        changed[column] = replacement
        assert not _Bound.terni_header([()] * 10 + [changed])


def test_verona_same_position_requires_complete_fields():
    from fiscal_bound_sheets import _Bound
    row = [NAME, "Test", "IT"+number(4), "Test", "03/01/2024"]
    other = ["1", *row]
    assert _Bound.parallel_row(row, other)
    for i in range(1, 6):
        altered = other.copy()
        altered[i] += "."
        assert not _Bound.parallel_row(row, altered)


def test_sequence_anchor_keeps_repetitions_but_excludes_foreign_text_and_partial_digits():
    import fiscal_sequence_sheets as seq
    import fiscal_documentary_series as series
    a, b = number(5), number(6)
    cell = f"CF {a} / P. IVA {a}"
    assert series._tokens(cell) == [a, a]
    assert seq._number(cell, [a, a]) == a
    assert not seq._number(cell, [a])
    assert not seq._number(f"{a} {b}", [a, b])
    assert not seq._number(f"Revoca {a}", [a])
    assert not series._tokens(f"{a} / 1234")
    assert not series._tokens(f"{a} / 00000000000")
    assert series._tokens(f"{a} | {b}") == [a, b]


def test_full_procedural_label_only():
    from fiscal_sequence_sheets import _pending
    assert _pending("Istruttoria in corso")
    assert _pending("IN FASE DI\nISTRUTTORIA")
    assert not any(_pending(s) for s in ("Istruttoria in corso con riserva", "Sospesa", "Aggiornamento", 0))


def test_ragusa_one_observation_requires_agreement_in_every_section():
    import fiscal_ragusa_sections as sections
    left = (NAME, "Test", "", number(5), "01/02/2025", "01/02/2027", "")
    right = ("".join(NAME.split()), *left[1:])
    identity = sections._identity(left)
    one = (("a", 1, 1, 3), left, right, True)
    two = (("b", 1, 1, 3), left, right, True)
    assert sections._unanimous(identity, [one, two]) == NAME
    for wrong in [(one[0], left, right, True), (*two[:3], False),
                  (two[0], (right[0], *left[1:]), right, True),
                  (two[0], left, (*right[:3], number(6), *right[4:]), True)]:
        assert sections._unanimous(identity, [one, wrong]) is None


def test_paired_workbooks_match_all_cells_and_types_and_veto_hidden_duplicates():
    from fiscal_paired_requests import _matches, _pending, _heading
    row = (NAME, "Test", None, number(4), 1, datetime(2026, 12, 1), "Istruttoria")
    other = ("Altro", *row[1:])
    assert _matches([row, other], [other, row], set(), set()) == {1: 2, 2: 1}
    assert _matches([row], [row, row], set(), {2}) == {}
    assert _matches([row], [(*row[:4], True, *row[5:])], set(), set()) == {}
    assert _matches([row], [(*row[:-1], "Istruttoria sospesa")], set(), set()) == {}
    assert _pending("Istruttoria") and not _pending("Istruttoria sospesa")
    assert _heading("DATA DI RICEVIMENTO DELL’ISTANZA")
    assert not _heading("DATA DI ISCRIZIONE")


def test_terni_pair_heading_scope_and_listing():
    from fiscal_terni_pair import _sections, _listed, datetime
    fields = {1: "Impresa", 4: "CF", 5: "Data iscrizione", 6: "Scadenza"}
    physical = {(i, j): v for i in range(11, 31, 2) for j, v in fields.items()}
    grid = ({30: ()}, set(), physical)
    assert list(_sections(grid, {11, 14})) == list(range(16, 31, 2))
    physical[15, 5] = "Data domanda iscrizione"
    assert 16 not in _sections(grid, set())
    del physical[11, 5], physical[11, 6]
    assert not _sections(grid, set())
    row = ("Test", "Sede", None, "test", datetime(2026, 1, 1), "01/01/2027", None)
    assert _listed(row)
    for status in ("IN ISTRUTTORIA", "NON ISCRITTA", "RINNOVO IN CORSO"):
        assert not _listed((*row[:-1], status))
    assert not _listed((*row[:4], datetime(2026, 12, 12), *row[5:]))


def test_receipt_reflow_preserves_vetoes_and_dates():
    from fiscal_pdf_labels import _reflow, _Dated, fiscal, dossier
    item = dict(authority_key="trieste", register_key="r", source_key="k",
                population_scope="listed", reference_date="2026-12-26")
    scope = fiscal.key(item)
    rows = [dict(name="ALFA\nS.R.L.", identifier_field_raw="01"),
            dict(name="ALFA S.R.L.", identifier_field_raw="01")]
    dates = {("k", r["name"], "01"): ["2024-01-01"] for r in rows}
    target = {"k": item}
    compared, stamps = _reflow(target, {scope: rows}, dates)
    assert rows[0]["name"] == "ALFA\nS.R.L."
    assert compared[scope][0]["name"] == "ALFA S.R.L."
    view = _Dated(target, [("k", "ALFA S.R.L.", "01", "dossier_review")], stamps)
    view.fields["01"].append(dossier._Field(((1,), (0, 3, 4)), "ALFA S.R.L.", "01",
                                            "2024-01-01", True, True))
    assert view.reason("01", {}) == "semantic_review"


def test_terni_typed_membership_is_independent_of_fiscal_labels():
    from fiscal_terni_pair import _cell_number, _coordinates, DAY
    row = ("Test", "Sede", 1, "P.I. 12345678903", DAY, None, None)
    shifted = (*row[:2], 1.0, *row[3:])
    groups = [dict(ordinal=1, workbook_rows=[15])]
    masks = (set(), set())
    assert _coordinates({15: row}, {20: shifted}, masks, groups) == [
        (1, 15, 20, [True, True, False, True, True, True, True])]
    assert not _coordinates({15: row}, {20: row, 21: shifted}, (set(), {21}), groups)
    assert not _coordinates({15: row}, {20: row}, ({15}, set()), groups)
    assert _cell_number(row[3], ["12345678903"]) == "12345678903"
    for extra in (" scheda", " 9", " 12345678903", " cessata"):
        assert not _cell_number(row[3]+extra, ["12345678903"])


def test_monza_second_document_only_corroborates_the_complete_row():
    from fiscal_paired_pdfs import _literal
    row = ["Test\nImpresa", "Sede", "01", "Attività", "01/02/2025", "", ""]
    other = ["Test Impresa", *row[1:]]
    assert _literal(row, other) == tuple(other)
    for i in range(7):
        assert not _literal(row, [*other[:i], None, *other[i+1:]])
        assert not _literal(row, [*other[:i], other[i]+"X", *other[i+1:]])


def test_ragusa_independent_spacing_and_dates():
    from fiscal_paired_pdfs import _full_cells
    left = ("Test\nImpresa", "Sede", "", "01", "", "01/02/2025", "")
    words = ("TestImpresa", *left[1:])
    cols = (0, 1, 3, 5)
    third = ["Test Impresa", "Sede", "01", "01/02/2025"]
    assert _full_cells(left, words, third, cols)
    assert not _full_cells(left, words, ["TestImpresa", *third[1:]], cols)
    assert not _full_cells(left, words, [*third[:-1], "01/03/2025"], cols)


def test_rieti_integer_requires_same_native_vat_and_both_xml_positions():
    from fiscal_paired_requests import _verified_cell
    code = next("1234567890"+c for c in "0123456789" if companies.valid_number("1234567890"+c))
    assert len(code) == 11 and not code.startswith("0")
    native = int(code)
    field = dict(role="vat", raw=native, literal=code, cells=["C1"])
    rows = [(None, None, native)]
    other = [(), *rows]

    def accepts(f=field, second=other, xml=None):
        return _verified_cell(f, 2, 1, 2, rows, second, {"C2": code} if xml is None else xml)

    assert accepts()
    for changed in (dict(role="cf"), dict(literal=number(1)), dict(cells=["C2"])):
        assert not accepts(dict(field, **changed))
    for value in (float(native), code, native+1):
        assert not accepts(second=[(), (None, None, value)])
    for xml in ({}, {"C1": code}, {"C2": "0"+code}):
        assert not accepts(xml=xml)

    from fiscal_paired_requests import _Applications, RIETI, NOVARA
    item = dict(reference_date="2026-12-21", presences=277)
    view = _Applications({RIETI: item}, [(RIETI, NAME, code, "source_review")],
                         {(RIETI, code): [(NAME, native)]})
    loc = (RIETI, 1)
    row = (NAME, None, native, datetime(2026, 12, 1))
    view.observe(loc, row)
    view.add(RIETI, loc, row, (0, 2, 3), True, True)
    assert view.reason(code, {}) == "privacy_review"
    assert not view.wanted(NOVARA, native)
    assert not any(view.wanted(RIETI, v) for v in (native+1, float(native), code))
    view.observe((RIETI, 2), row)
    assert view.reason(code, {}) == "conflict_review"
