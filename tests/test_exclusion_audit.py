import unittest

from test_reviewed_publication_isolation import script

diagnose = script("company_index").diagnose


class TestResidual(unittest.TestCase):
    def test_skip_replacements_and_aggregate_without_names(self):
        rows = [dict(source_key=k, name="PRIVATE", identifiers=[]) for k in "ab"]
        base = dict(series=[dict(key=k, date="2026-01-01", rows=[]) for k in "ab"])
        merged = dict(series=[base["series"][0], dict(key="b", date="2026-02-01", rows=[])])
        national = dict(series=[dict(source_key=k, presences=1) for k in "ab"])
        report = diagnose(dict(records=rows), base, merged, national)
        self.assertEqual(report, dict(total=2, first_failure={
            "missing_id": 1, "replacement_requires_replay": 1, "combined_conflicts": 0}))
        national["series"][0]["presences"] = 2
        self.assertRaises(ValueError, diagnose, dict(records=rows), base, merged, national)


def test_single_member_review_preserves_original_and_checks_conflicts():
    module = script("company_index")
    assert module.review_form("ALFA S.R.L. UNIPERSONALE") == ("SRL", "", ("SRL", "ALFA"))
    assert module.review_form("ALFA SPA a socio unico")[0] == "SPA"
    for name in ("ALFA SAS UNIPERSONALE", "ALFA UNIPERSONALE", "ALFA SRL SOCIO UNICO X",
                 "DITTA ALFA SRL UNIPERSONALE", "ALFA SPA SRL UNIPERSONALE"):
        assert module.review_form(name) is None
    original = "ALFA SRL UNIPERSONALE"
    row = dict(name=original, identifiers=["12345678903"], identifier_field_raw="12345678903",
               source_key="a", source_status="listed")
    base = dict(series=[dict(key="a", date="2026-01-01", rows=[])])
    national = dict(series=[dict(source_key="a", presences=1)])
    records = [row]
    result = diagnose(dict(records=records), base, base, national)
    assert result["qualified_for_review"] == 1 and row["name"] == original
    assert result["suffix_detail"] == {"single_member": 1}
    records.append(dict(row, source_key="b", name="BETA SPA"))
    assert diagnose(dict(records=records), base, base, national)["qualified_for_review"] == 0


def test_recovery_is_additive_and_never_replaces_a_previous_observation():
    import pytest
    m = script("company_index")
    source = dict(key="a", authority="roma", label="Roma", register="white", date="2026-01-01",
                  url="https://prefettura.interno.gov.it/it", population="listed", total=2, rows=[])
    original = dict(schema_version=1, series=[source])
    item = dict(identifier="12345678903", name="", form="SRL", status="listed",
                listed="", expiry="", application="", sections=[])
    additions = {"a": [(("SRL", "ALFA"), item)]}
    result, proof = m.recover(original, additions)
    assert source["rows"] == [] and result["series"][0]["rows"] == [item]
    assert len(proof) == 64
    with pytest.raises(ValueError):
        m.recover(result, additions)
    with pytest.raises(ValueError):
        m.recover(original, {"unknown": additions["a"]})


def test_publication_requires_exact_cohort_and_excludes_superseded_editions():
    import pytest
    m = script("company_index")
    assert len(m.SUPERSEDED) == 15
    with pytest.raises(ValueError, match="Unrecognised single-member cohort"):
        m.reviewed_additions({}, {"series": []}, {"series": []}, {})
