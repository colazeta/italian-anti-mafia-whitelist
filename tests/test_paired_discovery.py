"""Private catalogue, exact check timing and attachment role regressions."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import csv
import json
from pathlib import Path

import pytest

from test_capture_catalogue_complete_provenance import MemoryClient, store
from white_list_archive.acquisition import paired_discovery as paired
from white_list_archive.acquisition.archive_first import archive_payload
from white_list_archive.persistence.source_series_registration import reviewed_source_series_context

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data/source_registry"
URL = "https://prefettura.example/white-list"


def fixture(tmp_path, monkeypatch, label="Richiedenti", repeat=False):
    evidence = store(MemoryClient())
    start = datetime(2026, 12, 3, 4, tzinfo=timezone.utc)
    link = f'<a href="/candidate.pdf">{label}</a>'
    html = ('<a href="/source.pdf">Iscritte</a>' + link * (2 if repeat else 1)).encode()
    resources, pins = {}, []
    for i, (role, url, data) in enumerate((
        ("landing", URL, html),
        ("listed", "https://prefettura.example/source.pdf", b"private name"),
        ("applicant", "https://prefettura.example/candidate.pdf", b"private applicant"),
    )):
        outcome = archive_payload(
            data=data, source_key="alpha-robot-discovery", resource_url=url,
            reference_date=None, content_type="application/pdf" if i else "text/html",
            store=evidence, work_dir=tmp_path, captured_at=start + timedelta(seconds=i),
            http_status=200,
        )
        resources[url] = {"role": "candidate" if i else "landing",
                          "capture_history": [dict(outcome.manifest)]}
        pin = (url, sha256(data).hexdigest(), len(data))
        if i:
            pins.append((role, *pin, None))
        else:
            landing = pin
    monkeypatch.setattr(paired, "WINDOWS", {"alpha": ((landing, pins), start.isoformat())})
    state = {"schema_version": 1, "robots": {"alpha": {"authority_key": "alpha", "resources": resources}}}
    return state, evidence


def test_private_chain_preserves_genuine_discovery_and_exposes_only_fixed_fields(tmp_path, monkeypatch):
    state, evidence = fixture(tmp_path, monkeypatch)
    before = dict(evidence.client.objects)
    # A later check of the same original must not replace the pinned window.
    history = state["robots"]["alpha"]["resources"][URL]["capture_history"]
    history.append({**history[0], "captured_at": "2026-12-05T05:30:00+00:00"})
    private, public = paired.audit(state, evidence)
    assert private["alpha"]["landing"]["capture_id"] == history[0]["capture_id"]
    assert public["verified_captures"] == public["expected_captures"] == 3
    assert public["results"][0]["both_population_labels_verified"] is True
    assert public["publications"] == 0 and not public["edition_approved"]
    assert not public["privacy_approved"] and not public["parser_binding_approved"]
    assert evidence.client.objects == before
    for secret in ("https:", "private", "capture_id", "catalogue_record", history[0]["capture_id"]):
        assert secret not in json.dumps(public)


@pytest.mark.parametrize("damage", ["timestamp", "no_timezone", "wrong_series", "duplicate",
                                     "wrong_role", "bad_status", "missing_catalogue", "bad_bytes"])
def test_failed_capture_never_promotes_or_hides_sibling(tmp_path, monkeypatch, damage):
    state, evidence = fixture(tmp_path, monkeypatch)
    resource = state["robots"]["alpha"]["resources"]["https://prefettura.example/source.pdf"]
    event = resource["capture_history"][0]
    if damage == "timestamp":
        event["captured_at"] = "2026-12-03T04:00:08Z"
    elif damage == "no_timezone":
        event["captured_at"] = "2026-12-03T04:00:01"
    elif damage == "wrong_series":
        event["source_key"] = "alpha-listed"
    elif damage == "duplicate":
        resource["capture_history"].append(dict(event))
    elif damage == "wrong_role":
        resource["role"] = "source"
    elif damage == "bad_status":
        event["http_status"] = 403
    elif damage == "missing_catalogue":
        key = next(k for k in evidence.client.objects if event["capture_id"] in k)
        del evidence.client.objects[key]
    else:
        key = next(k for k, body in evidence.client.objects.items() if body == b"private name")
        evidence.client.objects[key] = b"private fake"
    private, public = paired.audit(state, evidence)
    assert set(private["alpha"]) == {"applicant", "landing"}
    assert public["verified_captures"] == 2
    assert not public["results"][0]["both_links_and_captures_verified"]
    assert not public["results"][0]["both_population_labels_verified"]


@pytest.mark.parametrize("label,repeat,linked", [
    ("file.pdf", False, True), ("Iscritte", False, False), ("Richiedenti", True, False),
])
def test_url_equality_is_not_human_label_evidence(tmp_path, monkeypatch, label, repeat, linked):
    state, evidence = fixture(tmp_path, monkeypatch, label, repeat)
    _, public = paired.audit(state, evidence)
    assert public["verified_captures"] == 3
    assert public["results"][0]["both_links_and_captures_verified"] is linked
    assert not public["results"][0]["both_population_labels_verified"]


@pytest.mark.parametrize("key", ["reggio-calabria", "vicenza", "rovigo", "savona"])
def test_verified_series_contexts_match_the_reviewed_official_page(key):
    with (REGISTRY / "verified_primary_pages.csv").open() as f:
        pages = {row["authority_key"]: row["landing_url"] for row in csv.DictReader(f)}
    with (REGISTRY / "source_series_inventory.csv").open() as f:
        rows = [r for r in csv.DictReader(f) if r["authority_key"] == key]
    (landing, pins), _ = paired.WINDOWS[key]
    assert pages[key] == landing[0]
    assert {row["population_scope"] for row in rows} == {p[0] for p in pins} == {"listed", "applicant"}
    assert len({p[1] for p in pins}) == len({p[2] for p in pins}) == 2
    for row in rows:
        series = key + ("-listed" if row["population_scope"] == "listed" else "-applicants")
        assert row["series_url"] == landing[0] and row["source_series_key"] == series
        context = reviewed_source_series_context(
            series, authority_csv=REGISTRY / "territorial_authorities.csv",
            series_csv=REGISTRY / "source_series_inventory.csv",
        )
        assert (context.authority_key, context.regime_code) == (key, "WL-REGIME-L190-2012")


@pytest.mark.parametrize("selected", [True, False])
def test_readiness_prints_no_private_receipt_and_scheduled_runs_do_no_extra_io(
        tmp_path, monkeypatch, capsys, selected):
    from white_list_archive.acquisition import release_readiness, dec10_candidate_readback
    from white_list_archive.storage import evidence

    state, archive = fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: archive.config)
    monkeypatch.setattr(evidence, "client_for", lambda cfg: archive.client)
    monkeypatch.setattr(dec10_candidate_readback, "selected_from_environment",
                        lambda marker: selected and marker == paired.MARKER)
    monkeypatch.setenv("ROBOT_STATE_REVISION", "a" * 40)
    path, cfg = tmp_path / "state.json", tmp_path / "config.json"
    path.write_text(json.dumps(state))
    cfg.write_text(json.dumps({"sources": []}))
    if not selected:
        monkeypatch.setattr(paired, "audit", lambda *args: pytest.fail("unexpected archive read"))
    assert release_readiness.main(["--state", str(path), "--source-config", str(cfg)]) == 0
    reports = [json.loads(v) for k, v in archive.client.objects.items() if k.startswith("operations/")]
    assert len(reports) == 1
    assert ("paired_discovery" in reports[0]) is selected
    output = capsys.readouterr().out
    assert ("paired_discovery_capture_review" in output) is selected
    assert "capture_id" not in output and "catalogue_record_sha256" not in output
    if selected:
        assert len(reports[0]["paired_discovery"]["proofs"]["alpha"]) == 3
