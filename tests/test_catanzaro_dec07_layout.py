from hashlib import sha256
import json

from white_list_archive.acquisition.catanzaro_dec07_layout import audit


def test_audit_checks_distinct_bytes_and_emits_only_known_aggregate_keys():
    roles = ("listed", "applicant")
    current = {role: b"%PDF-7-" + role.encode() for role in roles}
    previous = {role: b"%PDF-1-" + role.encode() for role in roles}
    sha = lambda raw: sha256(raw).hexdigest()
    pins = tuple((role, role, sha(current[role]), len(current[role]), "") for role in roles)
    prior = {role: (role, sha(previous[role]), len(previous[role])) for role in roles}
    objects = {sha(raw): raw for d in (current, previous) for raw in d.values()}

    class Store:
        def read_digest_verified(self, key):
            return objects[key]

    def inspect(baseline, new, role, sha_pin):
        assert baseline == previous[role]
        assert new == current[role]
        assert sha(new) == sha_pin
        return {"counts": {"family_data_rows": 2, "PRIVATE ROW": 1},
                "field_review_counts": {"strict_identifier_rows": 1,
                                        "identifier_requires_review_rows": 1,
                                        "PRIVATE STATUS": 1},
                "provisional_family_count": 2,
                "structural_reconciliation_complete": True,
                "candidate_projection_review": "PRIVATE PROJECTION"}

    report = audit(Store(), pins=pins, prior=prior, scan=inspect)
    assert all(x["layout_reconciled"] for x in report["results"])
    assert report["postgresql_writes"] == report["public_promotions"] == 0
    assert not report["privacy_approved"] and not report["logical_population_approved"]
    assert "PRIVATE" not in json.dumps(report)
    del objects[sha(previous["listed"])]
    report = audit(Store(), pins=pins, prior=prior, scan=inspect)
    assert report["results"][0]["error_type"] == "KeyError"
    assert report["results"][0]["exact_current_verified"]
    assert not report["results"][0]["exact_comparator_verified"]
    assert report["results"][1]["layout_reconciled"]


def test_identifier_totals_must_reconcile_before_reporting_provisional_groups():
    from white_list_archive.acquisition.catanzaro_dec07_layout import _aggregate
    report = _aggregate({"counts": {"family_data_rows": 2},
                         "field_review_counts": {"strict_identifier_rows": 1},
                         "provisional_family_count": 2,
                         "structural_reconciliation_complete": True})
    assert not report["layout_reconciled"] and report["provisional_family_count"] is None
