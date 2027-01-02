"""Use public series, synthetic robot checks and fabricated log lines. No source records."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

import pytest

from white_list_archive.publishing import documentary_depth as depth

sys.path.insert(0, str(Path("scripts").resolve()))
import minimal_coverage as audit


@pytest.fixture
def snapshot():
    proof = audit.proof()
    data = audit.presences.exports(Path("data/publication"))["presenze.json"]
    national = json.loads(data)
    mixed = {k: v[2] for k, v in depth.SAVONA_COUNTS.items()}
    mixed.update({k: v[3] for k, v in {**depth.ORISTANO_COUNTS, **depth.VENEZIA_COUNTS}.items()})
    areas = {}
    cells = {}
    for s in national["series"]:
        key, area = s["source_key"], s["authority_key"]
        row = areas.setdefault(area, dict(authority=area, series=[], cards=0, minimal=0))
        total, day = s["presences"], s["reference_date"]
        cards = mixed.get(key, 0) if area in proof["access_balance"]["areas"] else total
        n = total - cards
        cells[key] = dict(date=day, cells={"withheld": n} if n else {})
        row["cards"] += cards
        row["minimal"] += n
        original = "unmatched" if s["digest_basis"] == "raw" else "other_basis"
        row["series"].append(dict(source=key, register=s["register_key"], role=s["population_scope"],
                                  presences=total, minimal=n, cards=cards, basis=s["digest_basis"],
                                  coverage=s.get("coverage", "national"), original=original,
                                  route=original, sha256=s["sha256"],
                                  observation=day if s["date_basis"] == "observation" else None,
                                  edition=day if s["date_basis"] == "source_reference" else None))
    quality = dict(authorities=list(areas.values()), run="123-1", revision="a"*40, checked_at="2026-12-28T00:00:00Z")
    minimal = dict(series=cells, minimal=5360, corporate=79728)
    return quality, {}, national, minimal, proof


def test_pinned_inventory_and_separate_evidence(snapshot):
    result = audit.report(*snapshot)
    totals, series = result["totals"], result["series"]
    assert len(series) == 35 and result["authorities"] == 22
    assert totals["access"] == dict(no_cards=3763, partial_authority=1597)
    assert totals["fiscal"] == dict(detail=5094, receipt=266)
    assert totals["review"] == dict(replay_receipt=266, check_literal_against_source=1362,
                                    review_fiscal_cells=2040, absent_fiscal_column=95,
                                    reconcile_partial_access=1597)
    assert totals["separate_check"] == dict(catalogue_pair=159, ordered_section_bundle=209,
                                            two_pass_content=199)
    assert totals["original"].get("capture", 0) == 0  # no robot capture in this fixture
    assert Counter(row["review"] for row in series)["check_literal_against_source"] == 11
    assert len({r["authority"] for r in series if r["access"] == "no_cards"}) == 19
    assert {r["role"]: r["fiscal"] for r in series if r["authority"] == "la-spezia"} == {
        "listed": "detail", "applicant": "receipt"}
    assert [r["series"] for r in series if r["review"] == "absent_fiscal_column"] == [audit.NO_COLUMN]
    assert not result["publication_authorized"]
    assert all(r["recoverable_cards"] is None and r["minimal"] >= 10 for r in series)
    assert all(not {"name", "identifier", "valid_rows", "held", "status"} & set(r) for r in series)
    assert all((r["observation"] is None) != (r["edition"] is None) for r in series)


@pytest.mark.parametrize("change", ["catalogue", "bundle", "role", "robot", "offset", "count", "pending"])
def test_no_credit_for_mixed_or_changed_inputs(snapshot, change):
    quality, _, national, minimal, proof = snapshot
    sources = {s["source_key"]: s for s in national["series"]}
    items = {s["source"]: s for a in quality["authorities"] for s in a["series"]}
    if change == "catalogue":
        del proof["audited_batches"]["sondrio"]
    elif change == "bundle":
        sources["ragusa-listed-observed-20261226"]["sha256"] = "0"*64
    elif change == "role":
        sources["la-spezia-observed-20261226"]["population_scope"] = "listed"
    elif change == "robot":
        items["sondrio-observed-20261226"]["original"] = "capture"
    elif change == "offset":
        for key, n in (("savona-listed", 302), ("savona-applicants", 30)):
            minimal["series"][key]["cells"]["withheld"] = n
    elif change == "count":
        proof["no_cards_totals"]["presences"] -= 1
    else:
        proof["fiscal_queue"]["remaining"] = 1
    with pytest.raises(ValueError):
        audit.report(*snapshot)


def test_no_automatic_transfer_to_new_edition(snapshot, monkeypatch, tmp_path):
    quality = snapshot[0]
    quality["files"] = {"presenze.json": "0"*64, "minime.json": audit.MINIMAL}
    (tmp_path / "qualita.json").write_bytes(audit.encode(quality))
    monkeypatch.setattr(audit.verify_quality_snapshot, "verify", lambda _: None)
    monkeypatch.setattr(audit.public_snapshot, "download", lambda *_: pytest.fail("unexpected request"))
    with pytest.raises(ValueError, match="Refresh"):
        audit.inputs(tmp_path, None)


@pytest.mark.parametrize("key", ["multiple", "structured", "confirmed_single", "conflicts", "names",
                                 "valid_rows", "recoverable", "raw_only", "no_field"])
def test_no_guessing_from_partial_fiscal_evidence(key):
    sample = dict(rows=360, names=360, valid_rows=265, recoverable=265, raw_only=265,
                  multiple=0, structured=0, confirmed_single=0, conflicts=0, no_field=95)
    assert audit.literal_group(sample, 95)
    assert not audit.literal_group(sample, 0)
    sample[key] += 1
    assert not audit.literal_group(sample, 95)


def test_receipt_is_immutable(tmp_path, monkeypatch):
    path = tmp_path / "proof.json"
    path.write_bytes(audit.PROOF.read_bytes() + b" ")
    monkeypatch.setattr(audit, "PROOF", path)
    with pytest.raises(ValueError, match="proof"):
        audit.proof()


def test_verify_log_discards_unrelated_lines_and_never_credits_an_incomplete_job(monkeypatch):
    summary = dict(audit.fiscal.measure([]), presences=12, rows=12, receipt_rows=0,
                   pending=0, receipt_numeric_pass=0, with_token=12, valid_rows=12)
    queue = audit.fiscal.audit_queue({"authorities": {"area": summary}, "selected": summary})
    lines = [audit.REVISION, "Series audited area 12", 'access_balance {"ok": 1}',
             "fiscal_queue " + json.dumps(queue), "fiscal_area Italia " + json.dumps(summary),
             "fiscal_area area " + json.dumps(summary)]
    monkeypatch.setattr(audit, "AGGREGATES", sha256(("\n".join(lines)+"\n").encode()).hexdigest())
    with_time = ["2026-12-28T22:00:01.00Z " + line for line in lines]
    grouped = audit.read_log(["ignore this fixture", *with_time])
    assert grouped == ({"area": summary}, {"area": 12}, {"ok": 1}, queue)
    for changed in [lines[:-1], lines + lines, lines + ["Workbook held area"]]:
        with pytest.raises(ValueError):
            audit.read_log(changed)


def _base(snapshot):
    quality = dict(snapshot[0], files=audit.comparison_proof()["products"])
    return audit.report(*snapshot), quality


def test_comparison_preserves_historical_receipt_only_reference(snapshot):
    old, quality = _base(snapshot)
    before = audit.encode(old)
    current = audit.compared(old, quality)
    assert audit.encode(old) == before
    assert old["schema_version"] == 1 and current["schema_version"] == 2
    assert current["totals"]["fiscal"] == {"receipt": 266, "detail": 5094}
    assert current["totals"]["compared_fiscal"] == {"detail": 5360}
    assert current["totals"]["comparison_series"] == {
        "Minimal review": 11, "Mixed access": 6, "Access residue": 18}
    assert current["totals"]["next_review"]["review_replayed_fields"] == 266
    assert current["totals"]["comparison"] == {"Minimal review": 1362, "Mixed access": 1597, "Access residue": 2401}
    assert current["totals"]["comparison"] == {
        stage: sum(r["minimal"] for r in current["series"] if r["comparison"] == stage)
        for stage in current["totals"]["comparison"]}
    assert current["recoverable_cards"] is None and not current["publication_authorized"]
    for row in current["series"]:
        assert not row["publication_authorized"] and row["recoverable_cards"] is None
        assert not ({"name", "valid_rows", "outcomes", "single_pair"} & row.keys())
    data = current["comparison_evidence"]
    assert data["first"]["Minimal review"]["outcomes"]["single_pair"] == 1178
    assert data["remaining"]["Mixed access"]["outcomes"]["single_pair"] == 112
    assert data["remaining"]["Access residue"]["outcomes"]["dossier_review"] == 70
    assert data["remaining"]["Access residue"]["outcomes"]["multiple"] is None


@pytest.mark.parametrize("case", ["first", "remaining"])
def test_verify_comparison_log_exactly_one_job(case):
    data = audit.comparison_proof()
    job = data[case]
    lines = [job["revision"]] + [f"2026-12-29T00:00:00Z {k} {json.dumps(v)}"
                                for k, v in {**job, **data["shared"]}.items() if isinstance(v, dict)]
    audit.verify_comparison_log(["ignore other output", *lines], case)
    for invalid in [lines[:-1], lines[1:], [*lines, lines[1]], lines + [lines[0]],
                    [*lines, 'Mixed access {}'], ["f"*40]+lines[1:],
                    [line.replace('85088', '85089') for line in lines]]:
        with pytest.raises(ValueError):
            audit.verify_comparison_log(invalid, case)


@pytest.mark.parametrize("drift", ["sha", "proof", "repeat", "swap", "amount", "receipt", "layer", "token",
                                    "stage", "release", "role", "country", "held", "field", "original"])
def test_comparison_withholds_unbalanced_or_changed_evidence(snapshot, monkeypatch, tmp_path, drift):
    old, quality = _base(snapshot)
    rows = old["series"]
    data = audit.comparison_proof()
    if drift == "sha":
        quality["files"]["companies.json"] = "0"*64
    elif drift == "proof":
        fake = tmp_path / "proof.json"
        fake.write_bytes(audit.encode(data)+b"\n")
        monkeypatch.setattr(audit, "COMPARISON", fake)
    elif drift == "repeat":
        rows.append(rows[0])
    elif drift == "swap":
        rows[0], rows[1] = rows[1], rows[0]
    elif drift == "amount":
        rows[0]["minimal"] += 1
        rows[1]["minimal"] -= 1
    elif drift == "receipt":
        next(r for r in rows if r["fiscal"] == "receipt")["fiscal"] = "detail"
    elif drift == "layer":
        rows[0]["fiscal"] = "unknown"
    elif drift == "token":
        rows[1]["recoverable_cards"] = 1
    elif drift == "stage":
        old["schema_version"] = 2
    elif drift == "release":
        old["publication_authorized"] = True
    elif drift == "role":
        rows[0]["role"] = "wrong"
    elif drift == "original":
        rows[0]["sha256"] = "0"*64
    else:
        if drift == "country":
            data["shared"]["fiscal_area Italia"]["rows"] -= 1
        elif drift == "held":
            data["remaining"]["Mixed access"]["status"] = "held"
        elif drift == "field":
            data["first"]["Minimal review"]["recoverable_cards"] = 1
        monkeypatch.setattr(audit, "comparison_proof", lambda: data)
    with pytest.raises(ValueError):
        audit.compared(old, quality)
