import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public-site"


def _data():
    return json.loads((PUBLIC / "data" / "site.json").read_text(encoding="utf-8"))


def _baseline():
    return json.loads((ROOT / "docs/publication/public-portal-baseline-2026-09-08.json").read_text())


def test_public_portal_has_explicit_public_contract_v3():
    data = _data()
    assert data["meta"]["classification"] == "PUBLIC EXPERIMENTAL VIEW"
    assert data["meta"]["public_contract_version"] == 3
    assert data["publication"]["principle"] == "public-first, audit-transparent"
    assert "disclaimer" in data["meta"]


def test_cosenza_source_statuses_still_reconcile_as_frozen_baseline():
    data = _baseline()
    assert sum(data["cosenza"]["status_counts"].values()) == data["cosenza"]["source_rows"] == 1334


def test_address_quality_totals_reconcile_but_geography_is_optional():
    data = _baseline()
    q = data["quality"]
    assert q["anncsu_candidates"] + q["not_found"] == q["address_population"]
    assert q["auto_accepted"] == 0
    policy = data["publication"]["geography_policy"].casefold()
    assert "non attende" in policy
    assert "opzionale" in policy
    assert "geolocalizzazione" in data["method"]["publication_rule"].casefold()


def test_public_site_static_config_does_not_embed_internal_review_ids():
    text = (PUBLIC / "data" / "site.json").read_text(encoding="utf-8").casefold()
    forbidden = (
        "legal_entity_id",
        "address_id",
        "review_notes",
        "reviewed_at",
        "source_occurrences",
    )
    for token in forbidden:
        assert token not in text


def test_public_contract_allows_national_registry_dimensions_and_source_attributes():
    data = _data()
    fields = set(data["publication"]["registry_fields"])
    required = {
        "name",
        "authority_name",
        "register_name",
        "reference_date",
        "registered_office",
        "secondary_office",
        "identifiers",
        "requested_activities",
        "source_status",
        "primary_date_label",
        "primary_date",
        "application_date",
        "observed_listing_date",
        "decision_date",
        "registration_date",
        "observed_expiry_date",
        "source_page_url",
        "resource_url",
    }
    assert required <= fields


def test_public_frontend_has_prefecture_directory_and_multi_registry_filters():
    html = (PUBLIC / "index.html").read_text(encoding="utf-8")
    js = (PUBLIC / "app.js").read_text(encoding="utf-8")
    assert 'data-view="prefectures"' in html
    assert 'id="view-prefectures"' in html
    assert "reg-authority" in js
    assert "reg-register" in js
    assert "pref-status" in js
    assert "last_project_check" in js
    assert "last_source_update" in js


def test_first_multi_prefecture_pilot_is_declared_in_public_config():
    data = _baseline()
    assert data["national"]["published_entity_registers"] == [
        "Cosenza",
        "Parma",
        "Pistoia",
        "Bologna",
    ]


def test_public_static_payload_excludes_internal_metrics():
    assert set(_data()) == {"meta", "publication", "history", "audit"}
    js = (PUBLIC / "app.js").read_text()
    for token in ("D.quality", "D.national", "canonical population", "candidate precision", "schema_fingerprint", "renderCoverage", "renderOverview"):
        assert token not in js



def test_robot_ods_discovery_is_official_only_and_not_publication():
    import shutil
    import subprocess
    import pytest

    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required for the portal helper regression")
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const text = fs.readFileSync(process.argv[1], "utf8");
const end = text.indexOf("// Rank documentary gaps");
assert.ok(end > 0);
const {robotCandidateDocuments, robotDocumentHistory, robotPublicationGap} =
    new Function(text.slice(0, end) + ";return {robotCandidateDocuments,robotDocumentHistory,robotPublicationGap};")();
const base = "https://prefettura.interno.gov.it/sites/default/files/69/2026-12/";
const listed = base + "iscritti_white_list_al-24.11.2026.ods";
const applicant = base + "richiedenti_iscrizione_alle_white-list_al-30.11.2026.ODS";
const external = "https://example.com/white-list-iscritti-30-11-2026.ods";
const irrelevant = base + "modulo-white-list.ods";
const unacquired = base + "white-list-iscritti-01-12-2026.ods";
const report = {resources: Object.fromEntries(
    [listed, applicant, external, irrelevant, unacquired].map((url, i) => [
        url, {role: "candidate", sha256: "hash" + i,
              archived_sha256: i === 4 ? "" : "hash" + i}
    ])
), new_urls: [listed, applicant, external]};
assert.deepEqual(new Set(robotDocumentHistory(report).map(d => d.url)),
                 new Set([listed, applicant, unacquired]));
assert.deepEqual(new Set(robotCandidateDocuments(report).map(d => d.url)),
                 new Set([listed, applicant, unacquired]));
assert.equal(robotPublicationGap(report, []).status, "no_release");
const baseline = [
    {source_key: "test-listed", population_scope: "listed", reference_date: "2026-11-01", sha256: "old-listed"},
    {source_key: "test-applicants", population_scope: "applicant", reference_date: "2026-11-01", sha256: "old-applicant"}
];
const gap = robotPublicationGap(report, baseline);
assert.equal(gap.count, 2);
assert.deepEqual(new Set(gap.later.map(d => d.binding)), new Set(["test-listed", "test-applicants"]));
assert.equal(gap.unclassified.length, 1);
assert.equal(gap.unclassified[0].url, unacquired);
assert.equal(robotPublicationGap(report, [
    {...baseline[0], sha256: "hash0"}, baseline[1]
]).count, 1);
"""
    subprocess.run([node, "-e", script, str(PUBLIC / "robots.js")],
                   check=True, capture_output=True, text=True)


def test_home_screen_launch_is_scoped_to_the_public_project():
    from struct import unpack

    html = (PUBLIC / "index.html").read_text(encoding="utf-8")
    assert 'rel="manifest" href="manifest.webmanifest"' in html
    assert 'rel="apple-touch-icon" href="archivio-192.png"' in html
    app = json.loads((PUBLIC / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert app["scope"] == app["id"] == "./"
    assert app["start_url"] == "./#registry"
    assert app["display"] == "standalone"
    assert {item["url"] for item in app["shortcuts"]} == {"./#prefectures", "./#method"}
    assert {icon["sizes"] for icon in app["icons"]} == {"192x192", "512x512"}
    for icon in app["icons"]:
        size = int(icon["sizes"].split("x")[0])
        assert icon["src"] == f"archivio-{size}.png"
        png = (PUBLIC / icon["src"]).read_bytes()
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        assert unpack(">II", png[16:24]) == (size, size)
