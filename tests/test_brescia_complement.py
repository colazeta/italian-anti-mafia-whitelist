from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import fiscal_brescia_partition
    return fiscal_brescia_partition


def test_partition_preserves_occurrences_and_suppresses_complement(audit):
    rows = {("source", "2026-12-22", n): {} for n in range(1, 34)}
    causes = dict(zip(rows, ["missing_id"] * 20 + ["unrecognised_suffix"] * 12
                      + ["identity_conflict"], strict=True))
    assert audit.corporate_holds(rows, causes) == {
        "checked": 33, "groups": {"identifier": 20, "withheld": 13}}


@pytest.mark.parametrize("key,cause", [
    ("wrong", "missing_id"), ("source", "admitted"), ("source", "unknown"),
])
def test_reject_unbound_or_unknown_reason(audit, key, cause):
    with pytest.raises(ValueError, match="Unreconciled"):
        audit.corporate_holds({("source", "day", 1): {}}, {(key, "day", 1): cause})


def test_repeated_literal_keeps_distinct_positions(audit):
    rows = [dict(source_key="source", reference_date="day", name="Example", identifiers=[],
                 source_status="listed") for _ in range(2)]
    projection = {"series": [dict(key="source", date="day", total=2, rows=[])]}
    reasons = {}
    _, extra = audit.split(rows, projection, exclusions=reasons)
    assert reasons == {("source", "day", i): "missing_id" for i in (1, 2)}
    assert audit.corporate_holds(extra, reasons) == {"checked": 2, "groups": {}}
    assert audit.check_entries(extra, []) == {"match_review": 2}
    with pytest.raises(ValueError, match="Unreconciled"):
        audit.reconcile(rows, projection, projection, {}, [])


def test_designation_review_is_bound_to_held_occurrences(audit):
    names = ["Esempio SRL in liquidazione", "Prova S.N.C.", "Prova SRL PEC", "Altro"] * 10
    rows = {("source", "day", i): {"name": name} for i, name in enumerate(names)}
    reasons = dict.fromkeys(rows, "unrecognised_suffix")
    rows[("source", "day", 40)] = {"name": "Altro"}
    reasons[("source", "day", 40)] = "missing_id"
    assert audit.designation_review(rows, reasons, 40) == {
        "checked": 40, "groups": {"corporate_form_review": 10, "partnership_review": 10,
                                  "mixed_marker": 10, "unresolved_text": 10}}
    with pytest.raises(ValueError, match="Unreconciled"):
        audit.designation_review(rows, reasons, 41)
    reasons.pop(("source", "day", 40))
    with pytest.raises(ValueError, match="Unreconciled"):
        audit.designation_review(rows, reasons, 40)


def test_designation_review_protects_small_complement(audit):
    rows = {i: {"name": "Prova SNC" if i else "Prova PEC"} for i in range(12)}
    reasons = dict.fromkeys(rows, "name_or_form_conflict")
    assert audit.designation_review(rows, reasons, 12) == {
        "checked": 12, "groups": {"withheld": 12}}


def test_constraints_use_both_populations_and_retain_multiplicity(audit, monkeypatch):
    monkeypatch.setattr(audit.companies, "_identifier", lambda row: row["token"])
    monkeypatch.setattr(audit, "reason", lambda row, *_: row["decision"])
    records = []
    held = {}
    for token, decision in (("shared", "admitted"), ("flag", "other_field"), ("same", "admitted")):
        for _ in range(10):
            row = dict(source_key="listed", reference_date="day", name="Prova SNC",
                       token=token, decision=decision)
            records.append(row)
            held["listed", "day", len(records)] = row
    # A non-target occurrence with an unresolved literal still prevents agreement.
    records.insert(1, dict(source_key="applicants", reference_date="day", name="Altro",
                           token="shared", decision="admitted"))
    causes = dict.fromkeys(held, "unrecognised_suffix")
    expected = {"partnership": 30}
    assert audit.designation_constraints(records, held, causes, expected) == {
        "partnership": {"checked": 30, "groups": {
            "variant_hold": 10, "field_hold": 10, "technical_match_only": 10}}}
    with pytest.raises(ValueError, match="Unreconciled"):
        audit.designation_constraints(records[1:], held, causes, expected)


def test_constraints_do_not_disclose_small_corporate_hold(audit, monkeypatch):
    monkeypatch.setattr(audit.companies, "_identifier", lambda row: "same")
    monkeypatch.setattr(audit, "reason", lambda row, *_: row["decision"])
    rows = [dict(source_key="listed", reference_date="day", name="Prova SRL",
                 decision="admitted" if i else "contact_or_shape") for i in range(25)]
    held = {("listed", "day", i): row for i, row in enumerate(rows, 1)}
    causes = dict.fromkeys(held, "name_or_form_conflict")
    assert audit.designation_constraints(rows, held, causes, {"corporate": 25}) == {
        "corporate": {"checked": 25, "groups": {"withheld": 25}}}


def test_local_partner_trial_keeps_source_and_rejects_overcount(audit, monkeypatch, capsys):
    from white_list_archive.publishing.official_names import parse

    day = "2026-12-22"
    number = "12345678903"
    monkeypatch.setattr(audit, "reason", lambda *_: "admitted")
    source = dict(source_key="example-listed", reference_date=day, name="Prova SNC",
                  source_status="listed", identifier_field_raw=number, identifiers=[number])
    group = dict(key=source["source_key"], authority="example", register="ordinary",
                 date=day, label="Example", population="listed", total=2, rows=[],
                 url="https://prefettura.interno.gov.it/example.pdf")
    original = dict(schema_version=1, series=[group])
    records = [source, source.copy()]
    additional = {(group["key"], day, i): row for i, row in enumerate(records, 1)}
    fields = parse(source["name"], audit.companies.FORMS)
    partners = {loc: (row, number, fields) for loc, row in additional.items()}
    entries = [[group["key"], day, {"position": f"example-listed/{day}/{i}"}] for i in (1, 2)]
    assert audit.partner_trial(records, original, partners, additional, entries) == {
        "checked": 2, "corporate": 2, "outside": 0, "publication_approved": False}
    assert not capsys.readouterr().out
    assert audit.partner_trial(records, original, partners, additional, entries, held=set()) == {
        "occurrences": {"checked": 2, "groups": {}}, "reconciled": 2, "publication_approved": False}
    with pytest.raises(ValueError, match="Unreconciled"):
        audit.partner_trial(records, original, partners, additional, entries, held={"unknown"})
    assert group["rows"] == [] and len(additional) == len(entries) == 2
    with pytest.raises(ValueError, match="Unreconciled"):
        audit.partner_trial(records[:1], original, partners, additional, entries)
    with pytest.raises(ValueError, match="Unreconciled"):
        audit.partner_trial(records, original, partners, {}, entries)


def test_national_forms_replace_both_roles_and_keep_repeated_occurrences(audit):
    def group(key, total):
        return dict(key=key, authority="brescia", date="2026-12-15", total=total,
                    rows=[dict(identifier="same", form="old")])

    series = [group("brescia-listed", 2191), group("brescia-applicants", 996),
              dict(key="other", rows=[dict(identifier="different", form="other"),
                                      dict(identifier="different", form="current"),
                                      dict(identifier="same", form="current")])]
    partners = {("brescia-listed", "2026-12-22", i):
                ({}, "same" if i < 12 else "different", {"form": "current"}) for i in range(22)}
    assert audit.national_forms(series, partners) == {
        "other_series": 1, "publication_approved": False,
        "occurrences": {"checked": 22, "groups": {"form_hold": 10, "no_form_veto": 12}}}
    partners.popitem()
    assert audit.national_forms(series, partners)["occurrences"]["groups"] == {"withheld": 21}
    for bad in (series[1:], series + series[:1]):
        with pytest.raises(ValueError, match="Unreconciled"):
            audit.national_forms(bad, partners)
    series[0]["date"] = "2026-12-22"
    with pytest.raises(ValueError, match="Unreconciled"):
        audit.national_forms(series, partners)


def test_national_forms_reject_changed_index_before_decoding(audit, monkeypatch):
    from white_list_archive.publishing import public_snapshot
    monkeypatch.setattr(public_snapshot, "download", lambda url, limit: b"invalid")
    with pytest.raises(ValueError, match="Unreconciled"):
        audit.pinned_form_review({})


def test_external_suppression_or_variant_holds_every_occurrence_for_that_number(audit):
    series = [dict(key="brescia-" + role, authority="brescia", date="2026-12-15",
                   total=total, rows=[dict(identifier="clean", form="SNC", name="")])
              for role, total in (("listed", 2191), ("applicants", 996))]
    rows = [dict(identifier=number, form="SNC", name=name) for number, name in
            [("blank", ""), ("mixed", "Alpha SNC"), ("mixed", "Beta SNC"),
             ("clean", "ALPHA SNC")]]
    rows.append(dict(identifier="form", form="SAS", name="Alpha SNC"))
    series.append(dict(key="other", rows=rows))
    partners = {("brescia-listed", "2026-12-22", n):
                ({}, number, dict(form="SNC", name="Alpha SNC"))
                for n, number in enumerate(("clean", "blank", "mixed", "mixed", "form", "new"), 1)}
    held = set()
    proof = audit.national_forms(series, partners, held=held)
    assert held == {"blank", "mixed", "form"}
    assert sum(number in held for _, number, _ in partners.values()) == 4
    assert proof["occurrences"] == {"checked": 6, "groups": {}}
    assert proof["publication_approved"] is False


def test_filtered_copy_reconciles_identifiers_statuses_and_exact_export(audit, monkeypatch):
    from types import SimpleNamespace
    from white_list_archive.publishing import edition_projections

    day = "2026-12-22"
    series = dict(source_key="listed", reference_date=day, population_scope="listed",
                  register_key="ordinary", authority_key="sample", presences=3)
    national = dict(total=3, series=[series])
    build = SimpleNamespace(exports={"verified": national}, national=national)
    monkeypatch.setattr(edition_projections, "read_exports", lambda files: files["verified"])
    records = [dict(source_key="listed", source_status="listed") for _ in range(3)]
    rows = [dict(identifier="repeated", status="listed") for _ in range(2)]
    group = dict(key="listed", date=day, population="listed", register="ordinary",
                 authority="sample", rows=rows, total=3)
    projection = dict(series=[group])
    audit.verify_supplement(build, records, projection, 1)
    with pytest.raises(ValueError):
        audit.verify_supplement(build, records, projection, 0)
    rows[0]["identifier"] = ""
    with pytest.raises(ValueError):
        audit.verify_supplement(build, records, projection, 1)
    rows[0].update(identifier="repeated", status="pending")
    with pytest.raises(ValueError, match="Impossible corporate subtraction"):
        audit.verify_supplement(build, records, projection, 1)
    rows[0]["status"] = "listed"
    build.exports = {"verified": dict(national, total=4)}
    with pytest.raises(ValueError):
        audit.verify_supplement(build, records, projection, 1)


def test_indexed_occurrences_preserve_role_date_multiplicity_and_complement(audit, monkeypatch):
    from copy import deepcopy

    monkeypatch.setattr(audit.companies, "_identifier", lambda row: row["token"])
    day = "2026-12-22"

    def source(key, token):
        return dict(source_key=key, reference_date=day, source_status="listed", token=token)

    def card(token):
        return dict(identifier=token, form="SNC", status="listed", listed="", expiry="",
                    application="", sections=[])

    records = [source("a", "x"), source("b", "y"), source("a", "held"), source("a", "x")]
    remaining = {("a", day, 2): records[2]}
    projection = dict(series=[dict(key="a", date=day, rows=[card("x"), card("x")]),
                              dict(key="b", date=day, rows=[card("y")])])
    locations = {"x": [("a", 1), ("a", 0)], "y": [("b", 0)]}
    audit.verify_occurrences(records, remaining, projection, locations)
    assert len(remaining) == 1
    for offsets in [[("a", 0), ("a", 0)], [("a", -1), ("a", 0)], [("a", 0)]]:
        with pytest.raises(ValueError):
            audit.verify_occurrences(records, remaining, projection, dict(locations, x=offsets))
    with pytest.raises(ValueError):
        audit.verify_occurrences(records, {("a", day, 1): records[2]}, projection, locations)
    for field, value in [("reference_date", "2026-12-15"), ("source_status", "pending"),
                         ("observed_listing_date", "2026-12-01")]:
        changed = deepcopy(records)
        changed[0][field] = value
        with pytest.raises(ValueError):
            audit.verify_occurrences(changed, remaining, projection, locations)
    with pytest.raises(ValueError):
        audit.verify_occurrences(records, remaining, projection,
                                 {"x": [("a", 0), ("b", 0)], "y": [("a", 1)]})
    swapped = deepcopy(records)
    swapped[0]["token"], swapped[1]["token"] = "y", "x"
    with pytest.raises(ValueError):
        audit.verify_occurrences(swapped, remaining, projection, locations)


def test_name_changes_bind_source_multiplicity_and_preserve_existing_names(audit, monkeypatch):
    from white_list_archive.publishing import official_names

    monkeypatch.setattr(official_names, "parse", lambda name, forms: dict(form="SRL", name=name))

    def card(token, name=""):
        return dict(identifier=token, form="SRL", status="listed", listed="", expiry="",
                    application="", sections=[], name=name)

    def group(*rows):
        return dict(key="listed", date="2026-12-22", rows=list(rows))

    a, b, fixed = card("a"), card("b"), card("c", "Fixed")
    before = group(a, b, a, fixed)
    sources = {("listed", before["date"], audit.signature(a)): [dict(name="Alpha")] * 2,
               ("listed", before["date"], audit.signature(b)): [dict(name="Beta")]}
    alpha, beta = card("a", "Alpha"), card("b", "Beta")
    after = group(fixed, beta, alpha, alpha)
    assert audit.verify_name_changes(before, after, sources) == 3
    assert audit.verify_name_changes(before, before, sources) == 0
    for changed in (group(fixed, card("b", "Alpha"), card("a", "Beta"), alpha),
                    group(fixed, beta, alpha, a), group(fixed, beta, alpha),
                    group(card("c", "Changed"), beta, alpha, alpha),
                    dict(after, date="2026-12-15"), dict(after, key="applicants")):
        with pytest.raises(ValueError):
            audit.verify_name_changes(before, changed, sources)
    sources[("listed", before["date"], audit.signature(a))][1] = dict(name="Variant")
    with pytest.raises(ValueError):
        audit.verify_name_changes(before, after, sources)


def test_residual_channel_rebuild_uses_filtered_index_and_exact_positions(audit):
    from copy import deepcopy
    from residual_review import batch

    day, key = "2026-12-22", "example-listed"
    number = "12345678903"
    source = dict(source_key=key, reference_date=day, name="Prova SNC",
                  source_status="listed", identifier_field_raw=number, identifiers=[number])
    other = dict(source, name="Seconda SNC", identifier_field_raw="", identifiers=[])
    records = [source, other, other.copy()]
    card = dict(identifier=number, name=source["name"], status="listed", listed="", expiry="",
                application="", sections=[])
    group = dict(key=key, date=day, total=3, rows=[card])
    trial = dict(series=[group])
    remaining = {(key, day, i): records[i - 1] for i in (2, 3)}
    original, _ = batch(records, [dict(group, rows=[])], {key})
    retained = [entry for entry in original if not entry[2]["position"].endswith("/1")]
    assert len(retained) == 2
    audit.verify_residual_channel(records, trial, remaining, retained[::-1])
    changed = deepcopy(retained)
    changed[0][2]["name"] = "Variant SNC"
    for wrong in (changed, retained[:1], retained[:1] * 2, original):
        with pytest.raises(ValueError):
            audit.verify_residual_channel(records, trial, remaining, wrong)
    with pytest.raises(ValueError):
        audit.verify_residual_channel(records, dict(series=[dict(group, rows=[])]), remaining, retained)


def test_channel_names_preserve_multiplicity_and_private_holds(audit, monkeypatch, capsys):
    from copy import deepcopy

    key, day = "example-listed", "2026-12-22"
    number = "12345678903"
    group = dict(key=key, date=day, rows=[])
    before = dict(series=[group])
    row = dict(name="Prova SNC", source_status="listed")
    fields = dict(name="Prova", source_name=row["name"])
    card = dict(fields, status="listed", identifier=number)
    after = dict(series=[dict(group, rows=[card, card.copy()])])
    partners = {(key, day, i): (row, number, fields) for i in (1, 2)}
    entries = [[key, day, dict(name=row["name"], status="listed", identifier=number,
                               position=f"{key}/{day}/{i}")] for i in (1, 2)]
    verify = audit.verify_channel_names
    verify(before, after, entries[::-1], [], partners)
    for change in (dict(source_name="Altra SNC"), dict(name=""), dict(status="pending"),
                   dict(identifier="other")):
        wrong = deepcopy(after)
        wrong["series"][0]["rows"][0].update(change)
        with pytest.raises(ValueError):
            verify(before, wrong, entries, [], partners)
    with pytest.raises(ValueError):
        verify(before, after, entries, entries[:1], partners)
    with pytest.raises(ValueError):
        verify(before, after, entries[:1], [], partners)
    with pytest.raises(ValueError):
        verify(before, dict(series=[dict(after["series"][0], date="2026-12-15")]),
               entries, [], partners)
    monkeypatch.setattr(audit.source_positions, "literal", lambda *_: None)
    verify(before, after, [], [], partners)
    assert not capsys.readouterr().out
