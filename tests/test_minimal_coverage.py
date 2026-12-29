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
