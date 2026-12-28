"""Private replay with synthetic inputs. No archive, personal records or live URLs."""
from collections import Counter
import json
from pathlib import Path

import pytest

from white_list_archive.publishing import companies, documentary_depth as depth, presences


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import audit_replacements
    return audit_replacements


def test_review_targets_selected_pair(audit):
    path, pin = audit.reviews()[depth.SAVONA_INDEX_SHA]
    assert path.stem == "savona-2026-12-23"
    assert pin["trial_sha256"] == depth.SAVONA_TRIAL
    assert presences.PARTIAL[path.stem] == (
        depth.SAVONA_TRIAL, {"savona-listed": 134, "savona-applicants": 0})
    assert pin["corporate_projection"]["names"] == 83


@pytest.fixture
def proof(audit, monkeypatch):
    groups = []
    for key in sorted(depth.SAVONA_COUNTS):
        source = depth.savona_source(key)
        groups.append(dict(key=key, authority="savona", date=depth.SAVONA_DAY,
                           register=source["register_key"], label=source["authority_name"],
                           url=source["source_url"], population=source["population_scope"],
                           total=source["presences"], rows=[]))
    rows = groups[1]["rows"]
    records = []
    for i in range(134):
        code = next(f"{1234567800+i}{digit}" for digit in range(10)
                    if companies.valid_number(f"{1234567800+i}{digit}"))
        rows.append(dict(name="" if i < 51 else "ENERGIA ITALIA SRL", form="SRL",
                         identifier=code, status="listed", listed="", expiry="",
                         application="", sections=[]))
        records.append(dict(name="ESEMPIO RISERVATO SRL", source_key="savona-listed",
                            reference_date=depth.SAVONA_DAY, identifier_field_raw=code,
                            identifiers=[code], source_status="listed"))
    records[0]["name"] = "ESEMPIO PEC SRL"
    records[1]["source_status"] = "pending"
    records.append(records[2].copy())
    rows.sort(key=companies.encode)
    projection = dict(schema_version=1, series=groups)
    pin = dict(corporate_projection=companies.summary(projection), trial_sha256=depth.SAVONA_TRIAL)
    digest = pin["corporate_projection"]["sha256"]
    monkeypatch.setattr(depth, "SAVONA_INDEX_SHA", digest)
    stem = "savona-2026-12-23"
    monkeypatch.setattr(presences, "PARTIAL", {stem: presences.PARTIAL[stem]})
    monkeypatch.setattr(audit, "reviews", lambda: {digest: (Path(stem + ".json"), pin)})
    monkeypatch.setattr(audit, "_verified_pair", lambda *_: (dict(records=records), projection))
    return projection, pin


def test_only_aggregate_evidence_and_canonical_digest(audit, proof, capsys):
    report = {}
    changes, stats = audit.partial_names(diagnostics=report)
    summary = report["savona_name_review"]
    assert stats == {"mixed_marker": 1, "mismatch": 1, "multiplicity": 1, "restored": 48}
    assert summary["reasons"] == stats and summary["remaining"] == 3
    assert summary["visible_proposed"] == 131 and summary["publications"] == 0
    payload = companies.encode(sorted(changes, key=companies.encode))
    assert summary["proposal_sha256"] == companies.digest(payload)
    assert summary["proposal_bytes"] == len(payload)
    captured = capsys.readouterr()
    output = json.dumps(report) + captured.out + captured.err
    assert "RISERVATO" not in output and changes[0][2]["identifier"] not in output


@pytest.mark.parametrize("defect", ["approval", "status", "balance", "unknown", "negative", "bool"])
def test_savona_fails_closed(audit, proof, defect):
    projection, pin = proof
    if defect == "approval":
        pin["corporate_projection"]["sha256"] = "a" * 64
        with pytest.raises(ValueError, match="Unbound"):
            audit.partial_names(diagnostics={})
        return
    stats = Counter(multiplicity=51)
    if defect == "status":
        projection["series"][1]["rows"][0]["status"] = "pending"
    elif defect == "balance":
        stats["multiplicity"] = 50
    elif defect == "unknown":
        stats["PRIVATE"] = 0
    elif defect == "negative":
        stats.update(multiplicity=1, mismatch=-1)
    else:
        stats["mismatch"] = False
    with pytest.raises(ValueError, match="Savona"):
        audit._savona_proof(projection, stats)


@pytest.fixture
def national(proof, monkeypatch):
    from white_list_archive.publishing.official_names import parse
    import savona_national_review as gate

    published, _ = proof
    entries = sorted([[g["key"], g["date"], dict(r, **parse("ESEMPIO RISERVATO SRL", companies.FORMS))]
                      for g in published["series"] for r in g["rows"] if not r["name"]], key=companies.encode)
    selection = dict(total=466, authorities=1, series=[depth.savona_source(g["key"]) for g in published["series"]])
    minimal = dict(corporate=134, minimal=332, series={
        "savona-listed": dict(date=depth.SAVONA_DAY, cells={"withheld": 303}),
        "savona-applicants": dict(date=depth.SAVONA_DAY, cells={"documented_request": 29})})
    for key, obj in (("SELECTION", selection), ("INDEX", published), ("PROPOSAL", entries), ("MINIMAL", minimal)):
        raw = companies.encode(obj)
        monkeypatch.setattr(gate, key, (len(raw), companies.digest(raw)))
    remote = {"presenze.json": companies.encode(selection), "minime.json": companies.encode(minimal)}
    monkeypatch.setattr(gate.snapshot, "download", lambda url, limit: remote[url.split("/")[-1]])
    return gate, published, selection, entries, remote


def test_national_review_only_returns_aggregates(national, capsys):
    gate, published, selection, entries, _ = national
    raw = companies.encode(published)
    report = gate.review(raw, published, selection, entries + [["unrelated", "2026-12-01", {}]])
    assert companies.encode(published) == raw
    assert report["names_before"] == 83 and report["restored"] == 51
    assert report["minimal"] == 332 and report["presences"] == 466
    assert report["national_candidate"]["names"] == report["savona_candidate"]["names"] == 134
    assert report["code_overlaps"] == report["publications"] == report["approvals"] == 0
    assert "RISERVATO" not in json.dumps(report)
    assert entries[0][2]["identifier"] not in json.dumps(report)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("defect", ["index", "proposal", "presenze.json", "minime.json", "selection"])
def test_national_inputs_are_exact(national, defect):
    gate, published, selection, entries, remote = national
    raw = companies.encode(published)
    if defect == "index":
        raw += b" "
    elif defect == "proposal":
        entries[0][2]["name"] = "DIVERGENTE SRL"
    elif defect == "selection":
        selection["total"] += 1
    else:
        remote[defect] += b" "
    with pytest.raises(ValueError, match="Savona"):
        gate.review(raw, published, selection, entries)


@pytest.mark.parametrize("defect", ["other_series", "other_code", "status", "added_field", "date",
                                    "role", "duplicate", "withheld_card", "mixed"])
def test_national_exclusions_even_if_rehashed(national, monkeypatch, defect):
    gate, published, selection, entries, _ = national
    first = entries[0][2]
    if defect in ("other_series", "other_code"):
        row = dict(first, name="")
        if defect == "other_code":
            row.update(identifier="", source_codes=[dict(value=first["identifier"])])
        published["series"].append(dict(key="other", rows=[row]))
    elif defect == "status":
        first["status"] = "pending"
    elif defect == "added_field":
        first["contact"] = "PRIVATE"
    elif defect == "date":
        entries[0][1] = "2026-12-18"
    elif defect == "role":
        entries[0][0] = "savona-applicants"
    elif defect == "duplicate":
        entries[-1] = entries[0]
    elif defect == "withheld_card":
        published["series"][1]["rows"].pop()
    else:
        first["name"] = first["source_name"] = "ESEMPIO PEC SRL"
        payload = companies.encode(sorted(entries, key=companies.encode))
        monkeypatch.setattr(gate, "PROPOSAL", (len(payload), companies.digest(payload)))
        with pytest.raises(ValueError, match="Invalid official name"):
            gate.review(companies.encode(published), published, selection, entries)
        return
    with pytest.raises(ValueError, match="Savona"):
        gate._replace(published, entries)
