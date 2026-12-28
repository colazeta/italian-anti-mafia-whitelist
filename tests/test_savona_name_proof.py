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
