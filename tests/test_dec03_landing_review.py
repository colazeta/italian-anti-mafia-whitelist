from hashlib import sha256
import json

from white_list_archive.acquisition.dec03_landing_review import audit, review_html

BASE = "https://prefettura.interno.gov.it/it/prefetture/test/white-list"
ATTACHMENTS = (
    ("listed", "https://prefettura.interno.gov.it/a.pdf", "a" * 64, 10, "2026-12-02"),
    ("applicant", "https://prefettura.interno.gov.it/b.pdf", "b" * 64, 12, "2026-12-02"),
)


def test_exact_link_and_explicit_attachment_date_not_page_or_filename():
    raw = b"""<p>Ultimo aggiornamento del 02/12/2026</p>
        <a href="/a.pdf"><span>Elenco imprese iscritte aggiornato al</span> 02/12/2026</a>
        <a href="/b.pdf">richiedenti-02-12-2026.pdf</a>
        <a href="/b-old.pdf">Richiedenti aggiornato al 02/12/2026</a>
        <a href="https://example.org/b.pdf">Richiedenti aggiornato al 02/12/2026</a>"""
    listed, applicant = review_html(raw, BASE, ATTACHMENTS)
    assert listed["matched_exact_attachment_anchors"] == listed["population_label_matches"] == 1
    assert listed["explicit_candidate_date_label_matches"] == 1
    assert applicant["matched_exact_attachment_anchors"] == 1
    assert applicant["explicit_candidate_date_label_matches"] == 0
    assert applicant["population_label_matches"] == 0
    assert "Elenco" not in json.dumps([listed, applicant])


def test_conflicting_population_and_wrong_date_not_approval():
    raw = b"""<a href="/a.pdf">Richiedenti aggiornato al 02/12/2026</a>
        <a href="/b.pdf">Elenco richiedenti aggiornato al 01/12/2026</a>"""
    listed, applicant = review_html(raw, BASE, ATTACHMENTS)
    assert listed["conflicting_population_labels"] == 1
    assert listed["explicit_candidate_date_label_matches"] == 0
    assert applicant["population_label_matches"] == 1
    assert applicant["explicit_candidate_date_label_matches"] == 0


def test_audit_independent_readbacks_and_redaction():
    html = b'<a href="/a.pdf">Iscritte del 2 dicembre 2026 PRIVATE NAME</a><a href="/b.pdf">Richiedenti</a>'
    a, b = b"%PDF-AAA", b"%PDF-BBB"
    digest = lambda x: sha256(x).hexdigest()
    pins = {"test": ((BASE, digest(html), len(html)), (
        ("listed", ATTACHMENTS[0][1], digest(a), len(a), "2026-12-02"),
        ("applicant", ATTACHMENTS[1][1], digest(b), len(b), None),
    ))}
    blobs = {digest(x): x for x in (html, a, b)}

    class Store:
        def read_digest_verified(self, key):
            return blobs[key]

    result = audit(Store(), pins)
    assert result["exact_pairs_linked"] == 1
    assert result["attachment_readbacks_verified"] == 2
    assert result["official_edition_date_approved"] is False
    assert result["privacy_approved"] is False
    assert "PRIVATE NAME" not in json.dumps(result)
    del blobs[digest(html)]
    result = audit(Store(), pins)
    assert result["exact_pairs_linked"] == 0
    assert result["attachment_readbacks_verified"] == 2
    assert not result["results"][0]["landing_readback_verified"]


def test_combined_population_label_conflicts_with_separate_pin():
    html = b'<a href="/a.pdf">Elenco imprese iscritte e richiedenti</a><a href="/b.pdf">Richiedenti</a>'
    a, b = b"%PDF-AAA", b"%PDF-BBB"
    digest = lambda x: sha256(x).hexdigest()
    pins = {"test": ((BASE, digest(html), len(html)), (
        ("listed", ATTACHMENTS[0][1], digest(a), len(a), None),
        ("applicant", ATTACHMENTS[1][1], digest(b), len(b), None),
    ))}
    blobs = {digest(x): x for x in (html, a, b)}

    class Store:
        def read_digest_verified(self, key):
            return blobs[key]

    result = audit(Store(), pins)
    listed = result["results"][0]["results"][0]
    assert listed["matched_exact_attachment_anchors"] == 1
    assert listed["conflicting_population_labels"] == 1
    assert result["exact_pairs_linked"] == 0
    assert not result["public_release_eligible"]
