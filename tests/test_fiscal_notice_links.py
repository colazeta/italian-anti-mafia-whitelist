"""Synthetic catalogue, destinations and HTML. No private originals or network calls."""
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from white_list_archive.storage import capture_catalogue as catalogue
from white_list_archive.storage.evidence import EvidenceStore, object_key


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_notice_links
    return fiscal_notice_links


PAGE = "https://prefettura.interno.gov.it/it/prefetture/parma/evidenza/white-list"
TARGET = "https://prefettura.interno.gov.it/test/white-list.pdf"
TIME = "2026-12-28T13:00:00+00:00"


@pytest.mark.parametrize(("label", "attrs", "signal"), [
    ("Circolare <span>ministeriale</span>", "", "circular_label"),
    ("CIRCOLARE - White List", "", "circular_label"),
    ("Nota del Ministero", "", "notice_label"),
    ("Circolare su elenco ditte iscritte", "", "conflicting_signals"),
    ("Elenco richiedenti", 'aria-label="Circolare"', "conflicting_signals"),
    ("Circolare", 'title="Elenco ditte"', "conflicting_signals"),
    ("Elenco imprese iscritte", "", "possible_register"),
    ("Allegato", 'title="Circolare"', "insufficient_label"),
    ("<span hidden>Circolare</span> Allegato", "", "insufficient_label"),
    ("<span aria-hidden='true'>Circolare</span> Allegato", "", "insufficient_label"),
    ("Circolare.pdf", "", "insufficient_label"),
    ("", "", "insufficient_label"),
])
def test_link_text_is_separate_from_heading_attributes_and_filename(audit, label, attrs, signal):
    source = f'<h1>Circolari e decreti</h1><a href="/test/white-list.pdf" {attrs}>{label}</a>'.encode()
    result = audit._measure(source, PAGE, TARGET, "parma")
    assert result["signal"] == signal
    assert result["notice_heading"] and result["rediscovered"] and result["exact_anchors"] == 1
    assert not any(token in json.dumps(result) for token in ("Circolare", "https:", ".pdf"))


@pytest.mark.parametrize("body", [
    f'<a href="{TARGET}">Circolare</a>' * 2,
    f'<a href="{TARGET}#old">Circolare</a>',
    f'<a href="{TARGET}?rev=2">Circolare</a>',
    f'<div hidden><a href="{TARGET}">Circolare</a></div>',
    f'<noscript><a href="{TARGET}">Circolare</a></noscript>',
    '<a href="https://example.test/test/white-list.pdf">Circolare</a>',
    '<h1>Circolare</h1>',
])
def test_no_approximate_link_match(audit, body):
    assert audit._measure(body.encode(), PAGE, TARGET, "parma")["signal"] == "unconfirmed_link"


@pytest.mark.parametrize("body", [
    f'<a href="{TARGET}">unclosed',
    f'<a href="{TARGET}"><a href="other">nested</a></a>',
    f'<a href="{TARGET}" href="other">duplicate</a>',
    f'<a href="{TARGET}" title="first" title="second">duplicate</a>',
    f'<a href="{TARGET}">' + "x" * 2001 + "</a>",
    f'<a href="{TARGET}" title="' + "x" * 2001 + '">test</a>',
    '<base href="https://example.test/">',
])
def test_indeterminate_html_raises(audit, body):
    with pytest.raises(ValueError):
        audit._measure(body.encode(), PAGE, TARGET, "parma")


class Archive:
    def __init__(self):
        self.bodies = {}
        self.reads = []

    def get_object(self, *, Bucket, Key):
        self.reads.append(Key)
        return {"Body": BytesIO(self.bodies[Key])}


def build(audit, monkeypatch, *, defect=None):
    state, cases, client = {"schema_version": 1, "robots": {}}, [], Archive()
    for key, pin in audit.images.PINS.items():
        area = key.split("-")[0]
        page = audit._PAGES[key].page
        url = TARGET + "?area=" + area
        content = f'<h1>Private synthetic</h1><a href="{url}">Circolare</a>'.encode()
        if defect == "markup" and area == "pordenone":
            content = content[:-4]
        digest = sha256(content).hexdigest()
        monkeypatch.setitem(audit._PAGES, key, audit.Pin(page, len(content), digest, sha256(url.encode()).hexdigest()))
        resources = {}
        for endpoint, size, fingerprint in [(page, len(content), digest), (url, pin.size, pin.digest)]:
            event = dict(source_key=area + "-robot-discovery", captured_at=TIME,
                         content_type="text/html" if endpoint == page else "application/pdf",
                         capture_id=str(uuid4()), reference_date=None, byte_size=size,
                         sha256=fingerprint, http_status=200)
            resources[endpoint] = dict(role="landing" if endpoint == page else "candidate",
                                       resolved_url=endpoint, capture_history=[event], last_checked_at=TIME,
                                       byte_size=size, sha256=fingerprint, archived_sha256=fingerprint,
                                       capture_ids=[event["capture_id"]])
        record = dict(resources[page]["capture_history"][0], resource_url=page, resolved_url=page)
        if area == "pordenone" and defect == "redirect":
            record["resolved_url"] = "https://example.test/"
        if area == "pordenone" and defect == "manifest_time":
            record["captured_at"] = "2026-12-28T13:00:01+00:00"
        receipt = dict(sha256=digest, byte_size=len(content), verified_at=TIME,
                       manifest_sha256=catalogue._manifest_sha256(record))
        client.bodies[catalogue.capture_record_key(record)] = json.dumps(
            catalogue.freeze_capture_record(record, receipt)).encode()
        if area == "pordenone" and defect == "bytes":
            content = b"!" + content[1:]
        client.bodies[object_key(record)] = content
        report = dict(authority_key=area, status="changed", checked_at=TIME, last_successful_check_at=TIME,
                      resources=resources, discovered_documents=[url], captured_urls=[page, url],
                      document_observations={url: dict(landing_page=page, last_seen_at=TIME)},
                      errors=[], pending_urls=[])
        state["robots"][area] = report
        job = dict(url=url, authority_key=area, queue="current_check", capture=resources[url]["capture_history"][0],
                   config=dict(source_key=key, register_key=area + "-ordinary", population_scope=pin.population))
        identity = dict(document_url=url, source_series_hypothesis=key, source_reference_date=None,
                        capture_source_key=area + "-robot-discovery", document_sha256=pin.digest,
                        document_bytes=pin.size, publication_approved=False)
        cases.append((pin.shard, job, identity, pin.stage, pin.error))
    cases.extend([(0, {}, {"source_series_hypothesis": "unrelated"}, "", "")] * 12)
    monkeypatch.setattr(audit.prior, "cohort", lambda: cases)
    monkeypatch.setattr(audit.prior, "read", lambda *_: state)
    return EvidenceStore(client, SimpleNamespace(bucket="synthetic")), cases, state


def test_archive_reads_exact_pages_only(audit, monkeypatch):
    assert sum(pin.size for pin in audit._PAGES.values()) == 217831
    store, _, _ = build(audit, monkeypatch)
    result = audit.run(store)
    assert result["verified"] == result["measured"] == result["confirmed_links"] == 2
    assert result["visual_review_required"] and not result["publication_approved"]
    assert result["promotions"] == result["quarantine_changes"] == 0
    content = [key for key in store.client.reads if key.startswith("sha256/")]
    assert len(content) == len(set(content)) == 2 and len(store.client.reads) == 6
    assert all(key.rsplit("/", 1)[-1] in {p.digest for p in audit._PAGES.values()} for key in content)
    assert not any(token in json.dumps(result) for token in ("https:", ".pdf", "Private", "Circolare"))


@pytest.mark.parametrize("defect", [
    "wrong_role", "candidate_changed", "stale", "partial", "wrong_origin", "old_observation",
    "not_captured", "not_linked", "wrong_key", "different_url", "missing_event", "size",
])
def test_metadata_drift_blocks_all_store_reads(audit, monkeypatch, defect):
    store, cases, state = build(audit, monkeypatch)
    _, job, identity, _, _ = cases[0]
    robot = state["robots"][job["authority_key"]]
    resource = robot["resources"][job["url"]]
    observation = robot["document_observations"][job["url"]]
    if defect == "wrong_role":
        job["config"]["population_scope"] = "unverified"
    elif defect == "candidate_changed":
        identity["document_sha256"] = "0" * 64
    elif defect == "stale":
        resource["last_checked_at"] = "earlier"
    elif defect == "partial":
        robot["errors"] = [{"http_status": 403}]
    elif defect == "wrong_origin":
        observation["landing_page"] = "other"
    elif defect == "old_observation":
        observation["last_seen_at"] = "earlier"
    elif defect == "not_captured":
        robot["captured_urls"] = [job["url"]]
    elif defect == "not_linked":
        robot["discovered_documents"].clear()
    elif defect == "wrong_key":
        cases.pop()
    elif defect == "different_url":
        identity["document_url"] += "#other"
    elif defect == "missing_event":
        resource["capture_history"] = []
    else:
        resource["byte_size"] += 1
    result = audit.run(store)
    assert not store.client.reads and result["blocked"] == "frozen_index"


@pytest.mark.parametrize("defect", ["redirect", "manifest_time", "bytes", "markup"])
def test_hold_does_not_hide_second_measurement(audit, monkeypatch, defect):
    store, _, _ = build(audit, monkeypatch, defect=defect)
    result = audit.run(store)
    assert result["measured"] == result["confirmed_links"] == 1
    assert result["verified"] == 1 + (defect == "markup")
    assert result["outcomes"]["pordenone-provincial-applicants"]["blocked"] == (
        "label_review" if defect == "markup" else "page_receipt")


def test_no_provider_information_escapes(audit, monkeypatch, capsys, caplog):
    store, _, _ = build(audit, monkeypatch)

    def fail(**_):
        print("private-test")
        logging.critical("private-test")
        raise SystemExit("private-test")

    before = logging.root.manager.disable
    monkeypatch.setattr(store.client, "get_object", fail)
    result = audit.run(store)
    assert not result["measured"] and logging.root.manager.disable == before
    assert "private-test" not in json.dumps(result) + str(capsys.readouterr()) + caplog.text


def test_cli_is_limited_to_protected_job(audit, monkeypatch, capsys, tmp_path):
    for key, value in {"GITHUB_JOB": "review-914", "GITHUB_EVENT_NAME": "push",
                       "GITHUB_REF": "refs/heads/main", "GITHUB_SHA": "1" * 40}.items():
        monkeypatch.setenv(key, value)
    store, _, _ = build(audit, monkeypatch)
    monkeypatch.setattr(audit.prior.StoreConfig, "from_env", lambda: store.config)
    monkeypatch.setattr(audit.prior, "client_for", lambda _: store.client)
    event = tmp_path / "push.json"
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    marker = "[notice-links-52385071265]"
    for sha, message in (("2" * 40, marker), ("1" * 40, "")):
        event.write_text(json.dumps({"head_commit": {"id": sha, "message": message}}))
        assert audit.main() == 1
        assert not store.client.reads
    event.write_text(json.dumps({"head_commit": {"id": "1" * 40, "message": marker}}))
    assert audit.main() == 0
    assert capsys.readouterr().out.startswith("candidate_notice_links ")
    store.client.bodies.clear()
    assert audit.main() == 1
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    with pytest.raises(SystemExit, match="Protected worker"):
        audit.main()
