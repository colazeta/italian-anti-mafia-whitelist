"""Synthetic source tables and closed-report tests. No network or private records."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import Mock

import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_milano_changes
    return fiscal_milano_changes


def pin(check, monkeypatch, key, body):
    monkeypatch.setitem(check.PINS, key, (len(body), sha256(body).hexdigest()))


def data_row(name="Synthetic Alpha", code="12345678903", state="listed", note="", office="Test office"):
    term = {
        "listed": "<td>01/09/2026</td><td>01/09/2027</td>",
        "pending": '<td colspan="2">RICHIESTA ISCRIZIONE (01/09/2026)</td>',
        "update": '<td colspan="2">IN AGGIORNAMENTO</td>',
    }[state]
    return f"<tr><td>{name}</td><td>{office}</td><td>{code}</td>{term}<td>{note}</td></tr>"


def html(check, groups):
    raw = ["<html><body>"]
    labels = "".join(f"<th>{label}</th>" for label in check.web._HEADER)
    for i, rows in enumerate(groups, 1):
        title = check.web._EXPECTED_SECTION_PREFIXES[i-1].replace(f"Sezione {i} ", f"Sezione {i}<br>")
        raw.append(f'<table><thead><tr><th colspan="9">{title}</th></tr><tr>{labels}</tr></thead>'
                   f'<tbody>{"".join(rows)}</tbody></table>')
    raw.append("</body></html>")
    return "".join(raw).encode("cp1252", errors="surrogateescape")


def small(check):
    groups = [[data_row()]]
    for i in range(1, 10):
        groups.append([data_row("Synthetic Beta", f"{i:011}", "pending" if i % 2 else "update")])
    groups[5].insert(0, data_row())
    return html(check, groups)


def synthetic_codes(check, valid, failed):
    pool = (str(n) for n in range(98762000000, 98762100000))
    positives, negatives = [], []
    for value in pool:
        (positives if check.valid_number(value) else negatives).append(value)
        if len(positives) >= valid and len(negatives) >= failed:
            return positives[:valid]+negatives[:failed]
    raise AssertionError


def full(check, key, *, defect=True):
    n, rows, valid, listed, renewals = {
        "current": (2665, 4291, 2653, 1029, 503),
        "selected": (2611, 4205, 2600, 944, 520),
        "registered": (1464, 2404, 1464, 944, 520),
        "sep22": (2615, 4215, 2604, 941, 523),
        "sep27": (2620, 4221, 2609, 949, 521),
    }[key]
    codes = synthetic_codes(check, valid, n-valid)
    groups = [[] for _ in range(10)]
    for i, code in enumerate(codes):
        state = "listed" if i < listed else "update" if i < listed+renewals else "pending"
        row = data_row(f"Synthetic Alpha {i}", code, state, note="example" if i == 42 else "")
        groups[i % 10].append(row)
        for j in (1, 2):
            if 2*i+j <= rows-n:
                groups[(i+j) % 10].append(row)
    if key == "current" and defect:
        # A separate, affected membership. Its readable peer is not in section 4.
        groups[3].insert(124, data_row("Synthetic A\udc81pha 2000", codes[2000], "pending"))
    return html(check, groups)


def test_two_parsers_exact_status_dates_and_locators(check, monkeypatch):
    data = small(check)
    pin(check, monkeypatch, "sep27", data)
    tables, groups, affected = check._read(data, "sep27")
    assert len(tables) == 10 and not affected
    assert len(groups) == 10
    observed = check._independent(groups)
    assert observed["12345678903"].positions == ("section-1:row-3", "section-6:row-3")
    assert observed["12345678903"].status_dates == ("listed", "", "2026-09-01", "2027-09-01")
    assert observed["00000000001"].status_dates == ("pending", "2026-09-01", "", "")
    assert observed["00000000002"].status_dates == ("renewal_update_in_progress", "", "", "")
    profile = check._replay("sep27", tables, groups, observed)
    assert profile == dict(observations=10, formal=1, listed=1, pending=5, renewal_update_in_progress=4)
    report = check.review({"sep27": data})
    assert check.complete(report) and check.safe_for_log(report)
    assert report["versions"]["sep27"]["state"] == "checked"
    assert report["versions"]["current"] == {"state": "missing"}
    assert report["versions"]["sep27"]["comparison"] is None
    assert "Synthetic" not in json.dumps(report)


def test_frozen_current_and_historical_profiles_no_cross_edition_backfill(check, monkeypatch):
    inputs = {k: full(check, k) for k in check.PINS}
    for key, raw in inputs.items():
        pin(check, monkeypatch, key, raw)
    report = check.review(inputs)
    assert check.complete(report), report
    assert all(v["state"] == "checked" for v in report["versions"].values())
    assert report["registered_check"] == dict(selected="same_literal_pairs", sep22="same_literal_pairs",
                                               registry="unavailable")
    m = report["versions"]["current"]["measures"]
    assert m["sector_rows"] == 4292 and m["observations"] == 2665 and m["formal"] == 2653
    assert m["listed"] == 1029 and m["renewal_update_in_progress"] == 503 and m["pending"] == 1133
    assert report["versions"]["sep27"]["measures"]["observations"] is None
    assert all(report[k] == 0 for k in ("corrections", "inferred_dates", "approvals", "promotions",
                                         "writes", "publications"))
    assert not any(v in json.dumps(report) for v in ("Synthetic", "Test office", "section-", "01/09/2026"))
    tables, groups, defects = check._read(inputs["current"], "current")
    assert tables[3][126] == [] and tables[3][127]
    assert check._support(defects, groups).keys() == {(4, 127)}
    before = deepcopy(groups)
    assert check._support(defects, groups)
    assert groups == before


@pytest.mark.parametrize("old,new,state", [
    (b"SEDE LEGALE", b"OTHER", "structure_hold"),
    (b"Sezione 1<br>", b"Sezione 9<br>", "structure_hold"),
    (b'colspan="9"', b'colspan="9000000"', "structure_hold"),
    (b'colspan="2"', b'colspan="3"', "structure_hold"),
    (b'colspan="2"', b'colspan="2" rowspan="2"', "structure_hold"),
    (b'colspan="2"', b'colspan="2" colspan="1"', "structure_hold"),
    (b"Synthetic Alpha", b"Synthetic \x81lpha", "structure_hold"),
    (b"Test office", b"\x81", "structure_hold"),
    (b"12345678903", b"1234567890", "structure_hold"),
    (b"01/09/2027", b"31/02/2027", "status_hold"),
    (b"01/09/2027", b"01/09/2025", "status_hold"),
    (b"IN AGGIORNAMENTO", b"OTHER", "status_hold"),
    (b"RICHIESTA ISCRIZIONE", b"STATUS", "status_hold"),
    (b"RICHIESTA ISCRIZIONE (01/09/2026)", b"RICHIESTA ISCRIZIONE (29/02/2026)", "status_hold"),
    (b"Synthetic Alpha", b"Synthetic Alpha changed", "status_hold"),
    (b"Test office", b"Test office changed", "status_hold"),
    (b"01/09/2027", b"02/09/2027", "status_hold"),
])
def test_bad_structure_or_drift_never_yields_partial_counts(check, monkeypatch, old, new, state):
    data = small(check).replace(old, new, 1)
    pin(check, monkeypatch, "sep27", data)
    result = check.review({"sep27": data})
    assert result["versions"]["sep27"] == dict(state=state)
    assert check.safe_for_log(result) and not check.complete(result)
    assert all(v not in json.dumps(result) for v in ("Synthetic", "12345678903", "OTHER", "Test office"))


def test_second_reader_must_agree_at_every_position(check, monkeypatch):
    body = small(check)
    pin(check, monkeypatch, "sep27", body)
    raw = list(check._dom(body))
    for index in (0, 2):
        data = raw.copy()
        p, w, c = data[index]
        data[index] = (p, w, ("other", *c[1:]))
        monkeypatch.setattr(check, "_dom", lambda raw: iter(data))
        assert check.review({"sep27": body})["versions"]["sep27"] == dict(state="structure_hold")
    for data in (raw[:-1], raw+[raw[-1]], raw[1:]+raw[:1]):
        monkeypatch.setattr(check, "_dom", lambda raw: iter(data))
        assert check.review({"sep27": body})["versions"]["sep27"] == dict(state="structure_hold")


@pytest.mark.parametrize("change", ["locator", "status", "code", "activities", "note", "reference"])
def test_group_replay_is_not_its_own_oracle(check, monkeypatch, change):
    data = small(check)
    pin(check, monkeypatch, "sep27", data)
    previous = check.web._group_tables

    def corrupt(*args):
        batch = previous(*args)
        row = batch.records[0]
        if change == "locator":
            row["source_fields"]["physical_locators"][0] = "section-2:row-3"
        elif change == "status":
            row["source_status"] = "pending"
        elif change == "code":
            row["identifiers"] = ["00000000001"]
        elif change == "activities":
            row["requested_activities"] = []
        elif change == "note":
            row["source_fields"]["note"] = "other"
        else:
            row["reference_date"] = "2026-09-21"
        return batch

    monkeypatch.setattr(check.web, "_group_tables", corrupt)
    assert check.review({"sep27": data})["versions"]["sep27"] == dict(state="replay_hold")


def test_unbound_manifest_or_registry_prevents_only_reference_comparison(check, monkeypatch, tmp_path):
    data = small(check)
    pin(check, monkeypatch, "sep27", data)
    path = tmp_path / "arbitrary-source-name"
    path.write_bytes(b"private")
    for marker in (None, b"private"):
        if marker:
            manifest = tmp_path / "manifest"
            manifest.write_bytes(marker)
            monkeypatch.setattr(check, "MANIFEST", manifest)
        report = check.review({"sep27": data}, registry=path)
        assert not check.complete(report) and check.safe_for_log(report)
        assert report["registry"] == "unverified"
        assert report["versions"]["sep27"]["state"] == "checked"
        assert report["versions"]["sep27"]["comparison"] is None
        assert "private" not in json.dumps(report)


def test_separate_optional_inputs_and_partial_failure(check, monkeypatch, capsys):
    for missing in ({}, {"current": b"private"}, {"selected": b"private", "registered": b"private"}):
        report = check.review(missing)
        assert check.safe_for_log(report) and check.complete(report) == (not missing)
        assert all(v["state"] == ("input_hold" if k in missing else "missing")
                   for k, v in report["versions"].items())
        assert not any(v != "unavailable" for v in report["registered_check"].values())
    with pytest.raises(ValueError):
        check.review({"private": b"private"})
    data = small(check)
    pin(check, monkeypatch, "sep27", data)

    def damaged(*args):
        print("private")
        raise ValueError("private")

    monkeypatch.setattr(check, "_reference", damaged)
    monkeypatch.setattr(check, "_dom", damaged)
    report = check.review({"sep27": data}, registry="private")
    assert report["versions"]["sep27"] == dict(state="structure_hold")
    assert check.safe_for_log(report) and not check.complete(report)
    assert "private" not in json.dumps(report) and capsys.readouterr() == ("", "")


@pytest.mark.parametrize("drift", [
    "none", "wrong_prefix", "wrong_suffix", "gap", "ambiguous", "office", "code", "date", "note",
    "same_section", "only_field", "unseen", "invalid_code",
])
def test_bad_byte_can_only_support_other_intact_fields_in_the_same_document(check, drift):
    code = "12345678904" if drift == "invalid_code" else "12345678903"
    original = ("ALPHA", "Office", code, "01/09/2026", "01/09/2027", "")
    bad = ["AL\udc81HA", *original[1:]]
    peers = [((3, 80), original)]
    if drift == "wrong_prefix":
        bad[0] = "OL\udc81HA"
    elif drift == "wrong_suffix":
        bad[0] = "AL\udc81HO"
    elif drift == "gap":
        bad[0] = "A\udc81HA"
    elif drift == "ambiguous":
        peers.append(((2, 45), ("ALZHA", *original[1:])))
    elif drift in {"office", "code", "date", "note"}:
        bad[{"office": 1, "code": 2, "date": 3, "note": 5}[drift]] = "other"
    elif drift == "same_section":
        peers.append(((4, 97), original))
    elif drift == "only_field":
        bad[0] = "\udc81"
    elif drift == "unseen":
        peers = []
    before = bad.copy()
    links = check._support({(4, 127): tuple(bad)}, {code: peers})
    assert links == ({(4, 127): ((3, 80),)} if drift == "none" else {})
    assert bad == before and not any(isinstance(v, str) for v in links.values())


def records(check, n=20):
    values = synthetic_codes(check, n-1, 1)
    return {code: check.Observation("Example "+str(i), code, "Place", ("pending", "2026-09-10", "", ""),
                                   (1,), (), ("section-1:row-"+str(i+3),))
            for i, code in enumerate(values)}


def test_only_exact_name_number_pairs_no_attribute_transfer(check):
    old = records(check)
    new = deepcopy(old)
    keys = list(old)
    modifications = (
        dict(name="example 0"), dict(number="12345678903"), dict(exact=False),
        dict(office="Another"), dict(notes=("different",)), dict(sections=(1, 2)),
        dict(status_dates=("renewal_update_in_progress", "", "", "")),
        dict(status_dates=("pending", "2026-09-11", "", "")), dict(office="Another", sections=(2,)),
        dict(positions=("section-1:row-99",)),
    )
    for k, changes in zip(keys, modifications):
        new[k] = replace(new[k], **changes)
    overlap = check._overlap(old, new, {keys[10]})
    assert overlap == dict(pairs=15, same_fields=9, office_or_notes=2, sections=1,
                           status_or_dates=2, multiple_changes=1)
    assert old[keys[0]].name == "Example 0" and old[keys[3]].office == "Place"
    for k in (keys[0], keys[1], keys[2], keys[10], keys[-1]):
        assert check._overlap(old, {k: new[k]}, {keys[10]})["pairs"] == 0


def test_registered_is_not_merged_and_never_used_for_later_versions(check, monkeypatch):
    reference = records(check)
    listed = {k: replace(v, status_dates=("listed", "", "2026-08-01", "2027-08-01"))
              for k, v in list(reference.items())[:10]}
    combined = reference | listed
    registered = {k: replace(v, status_dates=("renewal_update_in_progress", "", "", ""),
                             notes=("other",)) for k, v in listed.items()}
    assert check._peer(registered, combined) == "same_literal_pairs"
    first = next(iter(listed))
    assert check._peer(registered | {first: replace(listed[first], name="different")}, combined) == "review"
    assert check._peer(registered, reference) == "review"
    monkeypatch.setattr(check, "_reference", lambda _: combined)
    monkeypatch.setattr(check, "_compare", lambda _, key, __: (dict(state="checked"),
                                                               registered if key == "registered" else combined))
    report = check.review(dict.fromkeys(("selected", "sep22", "registered"), b"private"), registry="test")
    assert check.complete(report)
    assert report["selected_export"] == "equal"
    assert report["registered_check"] == dict(registry="same_literal_pairs", selected="same_literal_pairs",
                                               sep22="same_literal_pairs")
    assert not set(report["registered_check"]) & set(check.CANDIDATES)
    assert "other" not in json.dumps(report)
    monkeypatch.setattr(check, "_reference", lambda _: reference)
    report = check.review(dict.fromkeys(("selected", "registered"), b"private"), registry="test")
    assert report["selected_export"] == "review" and report["registered_check"]["registry"] == "review"
    assert check.safe_for_log(report) and not check.complete(report)


def mock_profile(check, *, near=False):
    report = check.review({})
    report["registry"] = "verified"
    measures = dict(sector_rows=4292, observations=2665, formal=2653, repeated_numeric=800, **check.CURRENT)
    overlap = dict(pairs=2510, same_fields=2470, status_or_dates=20, sections=10, office_or_notes=5,
                   multiple_changes=5) if near else dict(pairs=2300, same_fields=1900, status_or_dates=250,
                   sections=105, office_or_notes=40, multiple_changes=5)
    report["versions"]["current"] = dict(state="checked", measures=measures, comparison=overlap)
    check._protect(report["versions"])
    return report


def test_hides_rare_cells_complements_and_differences(check):
    for n in (2500, 2520, 2560, 2569, 2570):
        out = check._comparison(dict(pairs=n, same_fields=n, status_or_dates=0, sections=0,
                                     office_or_notes=0, multiple_changes=0), check.KNOWN.copy())
        assert out["coverage"] == "2500_to_2570"
        assert all(v is None for k, v in out.items() if k != "coverage")
    assert not check._safe([2], set())
    assert not check._safe([1141], check.KNOWN)
    assert not check._safe([980, 984], set())
    assert not check._safe(check._unions([300, 450], 751), set())
    assert not check._safe(check._unions([300, 450], 1000), {754})
    out = mock_profile(check)
    assert check.complete(out)
    info = out["versions"]["current"]["comparison"]
    assert info["pairs"] == 2300 and info["coverage"] == "exact"
    assert info["multiple_changes"] is None and list(info.values()).count(None) >= 2
    assert {v for v in info.values() if type(v) is int and 0 < v < 10} == set()
    assert check.complete(mock_profile(check, near=True))


@pytest.mark.parametrize("drift", [
    "extra", "type", "wrong_state", "wrong_version", "unexpected_body", "registered",
    "masked", "raw_count", "too_many", "numeric_string", "unknown_part", "status_total", "row_total",
    "near_zero", "near_known", "small_delta", "partial_date", "unbound_comparison", "forged_band",
    "one_hidden", "hidden_total", "boolean_count", "arbitrary_detail", "wrong_scope", "promotion", "repeats",
])
def test_closed_report_schema_rejects_malformed_or_unsafe_output(check, drift):
    report = mock_profile(check)
    row = report["versions"]["current"]
    overlap, measures = row["comparison"], row["measures"]
    if drift == "extra":
        report["private"] = True
    elif drift == "type":
        report["writes"] = False
    elif drift == "wrong_state":
        row["state"] = "private"
    elif drift == "wrong_version":
        report["versions"]["other"] = {}
    elif drift == "unexpected_body":
        report["versions"]["selected"]["data"] = "private"
    elif drift == "registered":
        report["registered_check"]["current"] = "same_literal_pairs"
    elif drift == "masked":
        overlap["pairs"] = None
    elif drift == "raw_count":
        overlap["multiple_changes"] = 5
    elif drift == "too_many":
        overlap["pairs"] = 9000
    elif drift == "numeric_string":
        measures["formal"] = "2653"
    elif drift == "unknown_part":
        overlap["name"] = "private"
    elif drift == "status_total":
        measures["pending"] += 50
    elif drift == "row_total":
        measures["observations"] += 1
    elif drift == "near_zero":
        measures["repeated_numeric"] = 1
    elif drift == "near_known":
        measures["repeated_numeric"] = 946
    elif drift == "small_delta":
        overlap.update(pairs=2301, same_fields=2200, sections=50, status_or_dates=51,
                       multiple_changes=0, office_or_notes=0)
    elif drift == "partial_date":
        measures["listed"] = None
    elif drift == "unbound_comparison":
        report["registry"] = "missing"
    elif drift == "forged_band":
        overlap["coverage"] = "2500_to_2570"
    elif drift == "one_hidden":
        overlap.update(same_fields=2250, status_or_dates=0, sections=0, office_or_notes=0, multiple_changes=None)
    elif drift == "hidden_total":
        overlap.update(same_fields=2295, status_or_dates=0, sections=0, office_or_notes=None, multiple_changes=None)
    elif drift == "boolean_count":
        measures["repeated_numeric"] = False
    elif drift == "arbitrary_detail":
        row["held_location"] = "private"
    elif drift == "wrong_scope":
        report["scope"] = ""
    elif drift == "repeats":
        measures["repeated_numeric"] = 2000
    else:
        report["promotions"] = 1
    assert not check.safe_for_log(report) and not check.complete(report)


@pytest.mark.parametrize("drift", [None, "count", "slice", "full", "wrong_release", "wrong_repo", "size"])
def test_verify_whole_registry_and_exact_milan_block_first(check, monkeypatch, tmp_path, drift):
    n = 2610 if drift == "count" else 2611
    chunk = b",".join(b'{"record_locator":"milano-combined:test"}' for _ in range(n))
    body = b'{"records":['+chunk+b',{"record_locator":"other"}]}'
    registry = tmp_path / "input"
    registry.write_bytes(body)
    digest = "0"*64 if drift == "full" else sha256(body).hexdigest()
    pin = (len(body)+int(drift == "size"), digest)
    manifest = tmp_path / "approved"
    data = {"repository": "other" if drift == "wrong_repo" else "colazeta/italian-anti-mafia-whitelist",
            "release_tag": "other" if drift == "wrong_release" else "public-data-51875676598-1",
            "files": {"registry.json": dict(bytes=pin[0], sha256=pin[1])}}
    manifest.write_text(json.dumps(data))
    monkeypatch.setattr(check, "MANIFEST", manifest)
    monkeypatch.setattr(check, "MANIFEST_SHA", sha256(manifest.read_bytes()).hexdigest())
    monkeypatch.setattr(check, "REGISTRY", pin)
    monkeypatch.setattr(check, "SUBSET", "0"*64 if drift == "slice" else sha256(chunk).hexdigest())
    converter = Mock(return_value={})
    monkeypatch.setattr(check, "_selected_rows", converter)
    if drift is None:
        assert check._reference(registry) == {}
        assert len(converter.call_args.args[0]) == n
    else:
        with pytest.raises(ValueError):
            check._reference(registry)
        converter.assert_not_called()


def test_identifier_only_or_cross_version_evidence_never_supports_bad_byte(check, monkeypatch):
    codes = synthetic_codes(check, 1, 0)
    code = codes[0]
    intact = ("Synthetic Alpha", "Seat", code, "01/09/2026", "01/09/2027", "")
    defects = {(4, 127): ("Synthetic A\udc81pha", *intact[1:])}
    groups = {code: [((1, 3), intact)]}
    observed = check._independent(groups)
    monkeypatch.setattr(check, "_read", lambda *args: ([], groups, defects))
    monkeypatch.setattr(check, "_replay", lambda *args: {})
    pin(check, monkeypatch, "current", b"private")
    summary, output = check._compare(b"private", "current", observed)
    assert output == observed
    assert summary["comparison"]["pairs"] == 0 and summary["measures"]["repeated_numeric"] == 1
    groups[code][0] = ((1, 3), ("Synthetic Beta", *intact[1:]))
    summary, _ = check._compare(b"private", "current", observed)
    assert summary["comparison"]["pairs"] == 0 and summary["measures"]["repeated_numeric"] == 0
    assert "Synthetic" not in json.dumps(summary)


def test_an_independent_case_survives_wrong_input_pin(check, monkeypatch):
    raw = small(check)
    pin(check, monkeypatch, "sep27", raw)
    report = check.review({"sep27": raw, "current": raw, "registered": raw})
    assert check.safe_for_log(report) and not check.complete(report)
    states = {k: v["state"] for k, v in report["versions"].items()}
    assert states == dict(selected="missing", registered="input_hold", sep22="missing", sep27="checked",
                          current="input_hold")
