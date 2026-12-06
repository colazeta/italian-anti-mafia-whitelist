from hashlib import sha256
import json

from white_list_archive.acquisition import roma_december_archive_qa as qa


def _digest(obj):
    return sha256(obj).hexdigest()


def _fixtures():
    pages, pins = {}, []
    for role, noun in [("listed", "iscritte"), ("applicant", "richiedenti iscrizione")]:
        landing = f"https://example.test/{role}"
        attachment = f"https://example.test/{role}.pdf"
        html = (
            f'<a href="{attachment}">Elenco imprese {noun} aggiornato al 4 dicembre 2026</a>'
        ).encode()
        # Unclassified private source text must never appear in the report.
        pdf = f"synthetic SOURCE-VALUE-{role}".encode()
        pages.update({_digest(html): html, _digest(pdf): pdf})
        pins.append((role, (landing, _digest(html), len(html)),
                     (attachment, _digest(pdf), len(pdf))))
    return pages, pins


class _Store:
    def __init__(self, data):
        self.data = data

    def read_digest_verified(self, key):
        return self.data[key]


def test_title_candidate_date_requires_explicit_association_and_expected_role():
    fields = qa.FIELDS
    title = "Prefettura di Roma\nElenco imprese richiedenti iscrizione"
    expected = qa.printed_flags(title + "\nAggiornato al 04.12.2026", "", "applicant")
    assert expected == dict(zip(fields, (True, True, False, True, False), strict=True))
    assert qa.printed_flags(title + " al 4 dicembre 2026", "", "applicant")[fields[3]]
    assert qa.printed_flags(title, "valore data 04/12/2026", "applicant")[fields[4]]
    assert not qa.printed_flags(title + "\nRiga 1 04/12/2026", "", "applicant")[fields[3]]
    assert not qa.printed_flags(title + "\nAggiornato al 24/12/2026", "", "applicant")[fields[3]]
    assert not qa.printed_flags(title + "\nAggiornato al 04/12/20260", "", "applicant")[fields[3]]
    assert not qa.printed_flags(title + " al 04/12/2026", "", "listed")[fields[3]]
    assert not qa.printed_flags(
        title + " al 04/12/2026\nElenco imprese iscritte", "", "applicant"
    )[fields[3]]


def test_exact_role_associations_use_independent_landing_and_pdf_pins_and_approve_nothing():
    data, pins = _fixtures()
    report = qa.audit(_Store(data), pins, lambda _pdf, _: {"pdf_pages": 2})
    assert [r["population"] for r in report["results"]] == ["listed", "applicant"]
    assert all(r["matching_landing_role_verified"] for r in report["results"])
    assert all(r["explicit_candidate_date_label_matches"] == 1 for r in report["results"])
    assert report["review_only"]
    assert not any(report[k] for k in ("edition_reference_date_approved",
                                      "privacy_approved", "publication_approved"))
    assert "SOURCE-VALUE" not in json.dumps(report)


def test_same_size_wrong_bytes_and_read_failure_never_inherit_other_role():
    data, pins = _fixtures()
    data[pins[0][1][1]] = b"X" * pins[0][1][2]
    del data[pins[1][2][1]]
    report = qa.audit(_Store(data), pins, lambda _pdf, _: {"pdf_pages": 1})
    listed, applicant = report["results"]
    assert not listed["landing_readback_verified"]
    assert listed["landing_error_type"] == "ValueError"
    assert listed["attachment_readback_verified"]
    assert applicant["landing_readback_verified"]
    assert not applicant["attachment_readback_verified"]
    assert not any(r["matching_landing_role_verified"] for r in report["results"])


def test_source_pins_distinct_by_role_and_do_not_accept_earlier_date_as_candidate():
    assert len({sha for _, land, pdf in qa.PINS for _, sha, _ in (land, pdf)}) == 4
    assert qa.CANDIDATE_DATE == "2026-12-04"
    assert not qa.printed_flags("Elenco imprese iscritte al 14/09/2026", "", "listed")[
        "candidate_date_on_title_or_labeled_following_line_pages"
    ]


def test_job_uses_existing_protected_read_only_lane():
    from pathlib import Path

    yml = Path(".github/workflows/transform-reviewed-captures.yml").read_text()
    block = yml.split("name: Check exact archived Roma December landings and PDF titles", 1)[1]
    block = block.split("      # Exact archived ODS only", 1)[0]
    assert "matrix.shard == 2 && !cancelled()" in block
    assert "github.event_name == 'push' || github.event_name == 'workflow_dispatch'" in block
    assert "timeout-minutes: 2" in block
    assert "available" not in block
    assert "run: python -m white_list_archive.acquisition.roma_december_archive_qa" in block
