from hashlib import sha256

import pytest

from white_list_archive.acquisition import vercelli_archive_preflight as check


class Page:
    width = 500
    height = 700

    def __init__(self, text, tables=()):
        self.text = text
        self.tables = tables
        self.closed = False

    def crop(self, box):
        return self

    def extract_text(self):
        return self.text

    def extract_tables(self):
        return self.tables

    def close(self):
        self.closed = True


def test_separate_population_signals_and_explicit_date():
    pages = [Page("Elenco delle\nimprese iscritte\nAggiornamento al 27 novembre 2026",
                  [[["Nome", "Data di scadenza"], ["PRIVATE_PAYLOAD", "27/11/2026"]]]),
             Page("Elenco delle ditte richiedenti",
                  [[["Nome", "Data presentazione istanza"], ["PRIVATE_PAYLOAD", "27/11/2026"]]])]
    result = check.profile_pages(pages)
    assert result["heading_signal_pages"] == result["field_signal_tables"] == {"listed": 1, "applicant": 1}
    assert result["pages_with_explicit_date"] == 1
    assert result["pages_with_both_heading_signals"] == 0
    assert result["physical_nonblank_rows"] == 4
    assert "PRIVATE_PAYLOAD" not in repr(result)
    assert all(p.closed for p in pages)


def test_date_in_rows_and_procedural_mentions_do_not_count():
    result = check.profile_pages([Page(
        "Si ricorda che le imprese richiedenti devono presentare istanza\n27/11/2026",
        [[["Ragione sociale"], ["uno"], ["due"], ["tre"], ["data istanza"]]],
    )])
    assert result["heading_signal_pages"] == result["field_signal_tables"] == {"listed": 0, "applicant": 0}
    assert result["pages_with_explicit_date"] == 0


def test_mixed_fields_are_not_two_population_approval_signals():
    result = check.profile_pages([Page("",
        [[["Ragione sociale", "Data di iscrizione", "Data domanda"]]])])
    assert result["tables_with_both_field_signals"] == 1
    assert result["heading_signal_pages"] == {"listed": 0, "applicant": 0}


def test_readback_receipt_fails_closed_and_does_not_log_messages(monkeypatch):
    raw = b"%PDF- fake private data"
    pin = (sha256(raw).hexdigest(), len(raw))
    monkeypatch.setattr(check, "PIN", pin)

    class Store:
        data = raw

        def read_digest_verified(self, key):
            assert key == pin[0]
            return self.data

    store = Store()
    result = check.audit(store, scanner=lambda _: {"pages": 1})
    assert result["pdf_sha_verified"] and result["pdf_profile"]["pages"] == 1
    assert not result["publication_eligible"] and result["rows_released"] == 0
    store.data = b"wrong bytes"
    denied = check.audit(store, scanner=lambda _: pytest.fail("unverified bytes were parsed"))
    assert denied["profile_unverified"] and not denied["pdf_sha_verified"]
    assert "wrong bytes" not in repr(denied)



def test_successor_date_is_only_explicit_document_clue():
    page = Page("Aggiornamento al 15 dicembre 2026",
                [[["Nome", "Data iscrizione"], ["PRIVATE_PAYLOAD", "15/12/2026"]]])
    assert check.profile_pages([page], date_pattern=check.SUCCESSOR_DATE)["pages_with_explicit_date"] == 1
    assert check.profile_pages([Page("15/12/2026")], date_pattern=check.SUCCESSOR_DATE)["pages_with_explicit_date"] == 0
    assert check.profile_pages([Page("Aggiornamento al 15 dicembre 2026")])["pages_with_explicit_date"] == 0


def test_successor_exact_landing_and_receipts_fail_closed(monkeypatch):
    landing_url = "https://prefettura.interno.gov.it/it/prefetture/vercelli/evidenza/test"
    pdf_url = "https://prefettura.interno.gov.it/sites/default/files/15/2026-12/test.pdf"
    landing = ('<!doctype html><a href="' + pdf_url
               + '">AGIGIORNAMENTO W.L. AL 15 DICEMBRE 2026</a>').encode()
    pdf = b"%PDF- PRIVATE_PAYLOAD"
    pins = [(landing_url, sha256(landing).hexdigest(), len(landing)),
            (pdf_url, sha256(pdf).hexdigest(), len(pdf))]
    monkeypatch.setattr(check, "SUCCESSOR_LANDING", pins[0])
    monkeypatch.setattr(check, "SUCCESSOR_PDF", pins[1])
    resources = {}
    blobs = {}
    for pin, raw, media in zip(pins, (landing, pdf), ("text/html", "application/pdf"), strict=True):
        url, digest, size = pin
        blobs[digest] = raw
        resources[url] = {
            "sha256": digest, "archived_sha256": digest, "byte_size": size,
            "content_type": media, "source_keys": [],
            "capture_history": [{"capture_id": "test", "source_key": "vercelli-robot-discovery",
                                 "sha256": digest, "byte_size": size,
                                 "content_type": media + "; charset=UTF-8" if media == "text/html" else media,
                                 "http_status": 200, "reference_date": None}],
        }
    state = {"robots": {"vercelli": {"resources": resources}}}

    class Store:
        def read_digest_verified(self, key):
            return blobs[key]

    result = check.audit_successor(Store(), state, scanner=lambda _: {"pages": 1})
    assert result["pdf_sha_verified"] and result["landing_sha_verified"]
    assert result["candidate_label_anchors"] == 1 and result["pdf_discovery_receipts"] == 1
    assert not result["publication_eligible"] and not result["official_edition_date_approved"]
    assert "PRIVATE_PAYLOAD" not in repr(result)
    resources[pdf_url]["capture_history"][0]["source_key"] = "unrelated"
    failed = check.audit_successor(Store(), state, scanner=lambda _: pytest.fail("unverified input parsed"))
    assert failed["profile_unverified"] and not failed["pdf_sha_verified"]
    resources[pdf_url]["capture_history"][0]["source_key"] = "vercelli-robot-discovery"
    blobs[pins[1][1]] = b"wrong bytes"
    failed = check.audit_successor(Store(), state, scanner=lambda _: pytest.fail("unverified input parsed"))
    assert failed["profile_unverified"] and failed["landing_sha_verified"] and not failed["pdf_sha_verified"]


def test_dec21_pins_only_exact_new_edition_and_no_old_label(monkeypatch):
    landing_url = check.DEC21_LANDING[0]
    pdf_url = check.DEC21_PDF[0]
    landing = f'<a href="{pdf_url}">AGGIORNAMENTO W.L. AL 21 DICEMBRE 2026</a>'.encode()
    pdf = b"%PDF- SYNTHETIC PRIVATE PAYLOAD"
    pins = [(landing_url, sha256(landing).hexdigest(), len(landing)),
            (pdf_url, sha256(pdf).hexdigest(), len(pdf))]
    monkeypatch.setattr(check, "DEC21_LANDING", pins[0])
    monkeypatch.setattr(check, "DEC21_PDF", pins[1])
    resources, blobs = {}, {}
    for (url, digest, size), raw, media in zip(pins, (landing, pdf),
                                               ("text/html", "application/pdf"), strict=True):
        blobs[digest] = raw
        resources[url] = {"sha256": digest, "archived_sha256": digest,
                          "byte_size": size, "content_type": media, "source_keys": [],
                          "resolved_url": url, "role": "landing" if media == "text/html" else "candidate",
                          "capture_history": [{"capture_id": "test", "source_key": "vercelli-robot-discovery",
                                               "sha256": digest, "byte_size": size, "content_type": media,
                                               "http_status": 200, "reference_date": None}]}
    state = {"robots": {"vercelli": {"resources": resources}}}

    class Store:
        def read_digest_verified(self, key):
            return blobs[key]

    result = check.audit_dec21(Store(), state, scanner=lambda _: {"pages": 1})
    assert result["scope"] == check.DEC21_SCOPE
    assert result["robot_revision"] == check.DEC21_REVISION
    assert result["landing_sha_verified"] and result["pdf_sha_verified"]
    assert result["candidate_label_anchors"] == 1
    assert not result["publication_eligible"] and not result["population_approval"]
    assert not result["official_edition_date_approved"] and result["rows_released"] == 0
    assert "SYNTHETIC PRIVATE" not in repr(result)
    assert check.audit_successor(Store(), state)["profile_unverified"]
    resources[pdf_url]["resolved_url"] = landing_url
    wrong_route = check.audit_dec21(Store(), state, scanner=lambda _: pytest.fail("unbound source scanned"))
    assert wrong_route["profile_unverified"] and not wrong_route["landing_sha_verified"]
    resources[pdf_url]["resolved_url"] = pdf_url

    # Test bad anchor using correct updated metadata and original hash: labels
    # are an independent gate, not inferred from the URL or candidate date.
    wrong = landing.replace(b"21 DICEMBRE", b"15 DICEMBRE")
    digest = sha256(wrong).hexdigest()
    monkeypatch.setattr(check, "DEC21_LANDING", (landing_url, digest, len(wrong)))
    row = resources[landing_url]
    row["sha256"] = row["archived_sha256"] = digest
    row["capture_history"][0]["sha256"] = digest
    blobs[digest] = wrong
    fail = check.audit_dec21(Store(), state, scanner=lambda _: pytest.fail("unbound source scanned"))
    assert fail["landing_sha_verified"] and not fail["pdf_sha_verified"]
    assert fail["profile_unverified"] and fail["candidate_label_anchors"] == 0


def test_dec21_date_clues_never_accept_old_or_unlabelled_dates():
    pages = [Page("Aggiornamento al 21 dicembre 2026"),
             Page("Aggiornamento al 15 dicembre 2026"), Page("21/12/2026")]
    assert check.profile_pages(pages, date_pattern=check.DEC21_DATE)["pages_with_explicit_date"] == 1


def test_dec21_existing_workflow_keeps_protected_path_and_bound_state():
    from pathlib import Path
    workflow = Path(".github/workflows/transform-reviewed-captures.yml").read_text()
    start = workflow.index("      - name: Verify Vercelli 21 December edition clues")
    end = workflow.index("      - name:", start + 10)
    step = workflow[start:end]
    assert "matrix.shard == 0" in step and "steps.load-capture-index.outcome == 'success'" in step
    assert "steps.transform-contracts.outcome == 'success'" in step
    assert "github.event_name == 'push'" in step and "Verify Vercelli 21 December source" in step
    assert f"pin={check.DEC21_REVISION}" in step
    assert 'git merge-base --is-ancestor "$pin" "$ROBOT_STATE_REVISION"' in step
    assert '--dec21-state "${RUNNER_TEMP}/vercelli-dec21-state.json"' in step
    assert "timeout-minutes: 2" in step
