"""Conservative handoff tests for the 4 December Catania source-only probe."""
import json

from white_list_archive.acquisition import catania_december04_archive_qa as qa


def test_frozen_pair_and_no_self_approval():
    assert len(qa.PINS) == 2
    assert {(key, population) for key, population, _ in qa.PINS} == {
        ("catania-listed", "listed"),
        ("catania-applicants", "applicant"),
    }
    assert len({sha for _, _, sha in qa.PINS}) == 2
    assert all(len(sha) == 64 and all(c in "0123456789abcdef" for c in sha)
               for _, _, sha in qa.PINS)
    assert qa._unavailable()["date_attribution_or_edition_approved"] is False
    assert qa._unavailable()["public_promotions"] == 0


def test_unavailable_store_never_claims_verified_originals():
    class BrokenStore:
        def read_digest_verified(self, digest):
            return b"unreviewed-source-bytes"

    result = qa.audit_archived_pair(BrokenStore())
    assert result["primary_originals_verified"] == 0
    assert result["provisional_extractions"] == 0
    assert all(x["primary_bytes"] == "unknown" for x in result["results"])
    assert result["scope"] == qa.SCOPE
    assert result["robot_discovery_revision"] == qa.ROBOT_STATE_REVISION
    assert result["date_attribution_or_edition_approved"] is False
    assert result["public_promotions"] == 0


def test_source_review_boundary_rejects_unexpected_approval(monkeypatch):
    def fake_audit(store, *, pins):
        return {
            "checked_pins": 2, "review_only": True,
            "capture_catalogue_verified_by_this_probe": False,
            "date_attribution_or_edition_approved": False,
            "postgresql_writes": 0, "public_promotions": 1,
            "results": [{"source_key": key, "population": pop}
                        for key, pop, sha in pins],
        }

    monkeypatch.setattr(qa, "audit_primary_archive", fake_audit)
    import pytest
    with pytest.raises(ValueError, match="review boundary"):
        qa.audit_archived_pair(object())


def test_main_infrastructure_failure_is_redacted(monkeypatch, capsys):
    from white_list_archive.storage import evidence
    def fail_env():
        raise RuntimeError("SECRET=private credential or URI")
    monkeypatch.setattr(evidence.StoreConfig, "from_env", fail_env)
    assert qa.main() == 0
    output = capsys.readouterr().out
    report = json.loads(output)
    assert report["primary_originals_verified"] == 0
    assert report["date_attribution_or_edition_approved"] is False
    assert report["public_promotions"] == 0
    assert "SECRET" not in output
    assert "private credential" not in output


def test_exact_december_pair_is_distinct_from_earlier_candidates():
    from white_list_archive.acquisition import catania_november13_archive_qa as nov13
    from white_list_archive.acquisition import catania_november20_archive_qa as nov20
    assert qa.PINS == (
        ("catania-listed", "listed", "11c4da4c4358fd1574e8e637d258b7317fa1d1c7736ec1eabc62c01763b3faa5"),
        ("catania-applicants", "applicant", "c99f6a94d9e13f2f7ee4e1b9f3d7394921e21d0880cfa3386af118676dd52f81"),
    )
    assert not {p[2] for p in qa.PINS} & {p[2] for p in nov13.PINS + nov20.PINS}
    assert qa.SCOPE == "catania_2026_12_04_filename_candidate_source_only"

def test_notice_explicit_statement_and_exact_pair_required():
    from hashlib import sha256
    from white_list_archive.acquisition import catania_december04_archive_qa as qa

    hrefs = [x[1] for x in qa.ATTACHMENTS]
    def run(statement, *, originals=2, duplicate=False):
        raw = (statement + f'<a href="{hrefs[0]}">file.xlsx</a>'
               + f'<a href="{hrefs[1]}">file.xlsx</a>'
               + (f'<a href="{hrefs[1]}">duplicate.xlsx</a>' if duplicate else "")).encode()
        digest = sha256(raw).hexdigest()

        class Store:
            def read_digest_verified(self, key):
                assert key == digest
                return raw

        result = qa.audit_notice(Store(), {"primary_originals_verified": originals},
                                 landing=(qa.LANDING[0], digest, len(raw)))
        assert not result["official_edition_date_approved"]
        return result

    positive = run("<p>White List aggiornata al <strong>4 dicembre 2026</strong></p>")
    assert positive["landing_readback_verified"]
    assert positive["date_evidence_bound_to_verified_pair"]
    for statement in (
        "<p>Ultimo aggiornamento 4 dicembre 2026</p>",
        "<p>White List aggiornata al 3 dicembre 2026</p>",
        "<script><p>White List aggiornata al 4 dicembre 2026</p></script>",
    ):
        assert not run(statement)["date_evidence_bound_to_verified_pair"]
    assert not run("<p>White List aggiornata al 4 dicembre 2026</p>",
                   originals=1)["date_evidence_bound_to_verified_pair"]
    assert not run("<p>White List aggiornata al 4 dicembre 2026</p>",
                   duplicate=True)["date_evidence_bound_to_verified_pair"]


def test_notice_corrupt_original_fails_closed():
    class Store:
        def read_digest_verified(self, digest):
            return b"not the pinned notice"
    report = qa.audit_notice(Store(), {"primary_originals_verified": 2})
    assert not report["landing_readback_verified"]
    assert not report["date_evidence_bound_to_verified_pair"]
    assert not report["official_edition_date_approved"]


def test_december_tail_comparisons_are_independent_and_denominator_checked(monkeypatch):
    from hashlib import sha256
    raw = b"synthetic pinned listed bytes"
    digest = sha256(raw).hexdigest()
    monkeypatch.setattr(qa, "PINS", (
        ("catania-listed", "listed", digest), qa.PINS[1],
    ))
    monkeypatch.setattr(qa, "ATTACHMENTS", (
        ("listed", "unused", digest, len(raw), "2026-12-04"), qa.ATTACHMENTS[1],
    ))

    class Store:
        def read_digest_verified(self, key):
            assert key == digest
            return raw

    def prior(store, path, key):
        assert key == qa.PRIOR_LISTED_SHA256
        assert path.read_bytes() == raw
        return {"prior_original_sha256_verified": True,
                "ambiguous_name_office_rows_compared": 10,
                "names_matching_prior_anchored": 3,
                "name_office_pairs_matching_prior_anchored": 2}

    def applicant(store, path, key):
        assert key == qa.PINS[1][2]
        return {"ambiguous_listed_rows_compared": 9}

    monkeypatch.setattr(qa, "_compare_ambiguous_to_prior_listed", prior)
    monkeypatch.setattr(qa, "_compare_ambiguous_to_current_applicants", applicant)
    report = {"results": [{
        "source_key": "catania-listed", "population": "listed",
        "primary_bytes": "sha256_verified",
        "candidate_blocker_class": "unclassified_data_like_row",
        "candidate_layout_triage": {"unclassified_with_name_and_office": 10},
    }]}
    got = qa.audit_tail_overlap(Store(), report)
    assert got["prior_selected_overlap"]["name_office_pairs_matching_prior_anchored"] == 2
    assert got["same_candidate_applicant_overlap"] == {"state": "unknown"}

    class CorruptStore:
        def read_digest_verified(self, key):
            return b"private provider error"

    unknown = qa.audit_tail_overlap(CorruptStore(), report)
    assert all(v == {"state": "unknown"} for v in unknown.values())
    assert "private provider error" not in json.dumps(unknown)
    report["results"][0]["primary_bytes"] = "unknown"
    assert qa.audit_tail_overlap(Store(), report) == unknown
