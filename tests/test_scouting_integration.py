from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHA256 = re.compile(r"^[0-9a-f]{64}$")
INVENTORY_ONLY = {
    ("livorno", "WL-REGIME-L190-2012"),
    ("mantova", "WL-REGIME-L190-2012"),
    ("massa-carrara", "WL-REGIME-L190-2012"),
    ("monza-e-della-brianza", "WL-REGIME-L190-2012"),
    ("novara", "WL-REGIME-L190-2012"),
    ("parma", "WL-REGIME-L190-2012"),
    ("pavia", "WL-REGIME-L190-2012"),
    ("ragusa", "WL-REGIME-L190-2012"),
    ("reggio-emilia", "WL-REGIME-L190-2012"),
    ("reggio-emilia", "WL-REGIME-ER-SISMA-2012"),
    ("rieti", "WL-REGIME-L190-2012"),
    ("salerno", "WL-REGIME-L190-2012"),
    ("siena", "WL-REGIME-L190-2012"),
    ("sondrio", "WL-REGIME-L190-2012"),
    ("terni", "WL-REGIME-L190-2012"),
    ("trieste", "WL-REGIME-L190-2012"),
    ("varese", "WL-REGIME-L190-2012"),
    ("verbano-cusio-ossola", "WL-REGIME-L190-2012"),
    ("verona", "WL-REGIME-L190-2012"),
    ("vibo-valentia", "WL-REGIME-L190-2012"),
}


def _csv(path: str) -> list[dict[str, str]]:
    with (ROOT / path).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_scouting_packages_keep_hashes_and_do_not_commit_originals():
    for path in (
        "data/monitoring/scouting/cycle-01/sources_cycle_01.csv",
        "data/monitoring/scouting/cycle-02/sources_cycle_02.csv",
        "data/monitoring/scouting/cycle-02/sources_cumulative.csv",
        "data/source_registry/verified_current_documents.csv",
        "data/source_registry/scouting_historical_editions.csv",
    ):
        rows = _csv(path)
        assert rows
        assert all(SHA256.fullmatch(row["sha256"]) for row in rows)
        assert all(int(row["size_bytes"]) > 0 for row in rows)
    originals = list((ROOT / "data/monitoring/scouting").rglob("*.pdf"))
    originals += list((ROOT / "data/monitoring/scouting").rglob("*.xlsx"))
    originals += list((ROOT / "data/monitoring/scouting").rglob("*.doc"))
    assert originals == []


def test_inventory_only_series_record_direct_documents_without_changing_landings_or_approval():
    inventory = _csv("data/source_registry/source_series_inventory.csv")
    documents = _csv("data/source_registry/verified_current_documents.csv")
    ledger = {
        (row["authority_key"], row["regime_code"]): row["evidence_status"]
        for row in _csv("data/monitoring/source_population_evidence.csv")
    }
    assert {scope for scope, status in ledger.items() if status == "INVENTORY_ONLY"} == INVENTORY_ONLY
    by_series = {}
    for row in documents:
        if row["source_series_key"]:
            by_series.setdefault(row["source_series_key"], []).append(row)
    updated = [
        row for row in inventory
        if (row["authority_key"], row["regime_code"]) in INVENTORY_ONLY
    ]
    assert len(updated) == 34
    for row in updated:
        assert row["series_url"].startswith("https://")
        assert row["verified_date"] == "2027-01-01"
        assert row["resource_resolution_status"] in {
            "direct_series_page_resolved",
            "linked_application_resolved",
        }
        assert by_series[row["source_series_key"]]
        assert "without approval" in row["notes"]
        assert ledger[(row["authority_key"], row["regime_code"])] == "INVENTORY_ONLY"


def test_reviewed_capture_bindings_remain_frozen_while_deltas_are_recorded():
    bindings = json.loads(
        (ROOT / "data/source_registry/reviewed_capture_bindings.json").read_text(encoding="utf-8")
    )["bindings"]
    deltas = _csv("data/monitoring/scouting/edition_deltas_vs_reviewed_bindings.csv")
    by_key = {row["source_key"]: row for row in bindings}
    assert {row["source_key"] for row in deltas} <= set(by_key)
    for row in deltas:
        binding = by_key[row["source_key"]]
        assert row["reviewed_sha256"] == binding["sha256"]
        assert row["reviewed_url"] == binding["url"]
        assert SHA256.fullmatch(row["observed_sha256"])
        assert row["delta_status"] in {
            "unchanged",
            "new_edition_detected",
            "same_url_new_bytes",
            "same_bytes_new_url",
        }
        assert "Do not approve or publish" in row["proposal"]
    unchanged = {row["source_key"] for row in deltas if row["delta_status"] == "unchanged"}
    assert {"oristano-listed", "oristano-applicants", "latina-listed", "savona-listed"} <= unchanged
    changed = {row["source_key"] for row in deltas if row["delta_status"] != "unchanged"}
    assert {"catania-listed", "catania-applicants"}.isdisjoint(changed)
    assert "reggio-calabria-listed" in changed
    assert "venezia-applicants" in changed
    assert "venezia-listed" in unchanged


def test_quality_anomalies_and_negative_results_remain_unresolved():
    anomalies = {row["anomaly_code"] for row in _csv("data/monitoring/scouting/quality_anomalies_2027-01-01.csv")}
    assert anomalies == {
        "applicant_file_contains_listed_rows",
        "path_year_filename_date_mismatch",
        "binary_doc_applicant_source",
        "document_date_after_acquisition",
        "applicant_view_reports_zero_companies",
        "http_external_portal_empty_table",
    }
    negatives = _csv("data/source_registry/scouting_negative_results.csv")
    missing = {(row["authority_key"], row["population_missing"]) for row in negatives}
    assert ("isernia", "applicant") in missing
    assert ("ferrara", "applicant (WL-REGIME-ER-SISMA-2012)") in missing
    pending = {row["authority_key"] for row in _csv("data/source_registry/pending_source_reviews.csv")}
    assert pending == {"isernia", "nuoro", "rimini", "vercelli"}
