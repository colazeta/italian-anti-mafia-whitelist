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


def test_semantic_notice_clue_accepts_split_inline_text_but_not_page_metadata():
    html = """<html><head><title>White list aggiornata al 4 dicembre 2026</title></head>
    <body><main><nav>White list aggiornata al 4 dicembre 2026</nav><article>
      <h2>White list <strong>aggiornata al</strong> 4 dicembre 2026: elenco e allegati</h2>
      <p>Pagina aggiornata al 4 dicembre 2026</p>
      <p>White list aggiornata al 3 dicembre 2026; avviso del 4 dicembre 2026</p>
      <p hidden>White list aggiornata al 4 dicembre 2026</p>
      <a href="white-list-4-dicembre.xlsx">White list aggiornata al 4 dicembre 2026</a>
      <script>White list aggiornata al 4 dicembre 2026</script>
    </article></main></body></html>"""
    assert qa.profile_main_notice_text(html) == {
        "explicit_candidate_date_cues": 1, "other_explicit_update_date_cues": 1,
    }


def test_semantic_notice_probe_keeps_strict_evidence_and_approval_unchanged():
    from hashlib import sha256
    base = qa.LANDING[0]
    anchors = " ".join(f'<a href="{url}">{"Imprese iscritte" if role == "listed" else "Richiedenti iscrizione"}</a>'
                       for role, url, *_ in qa.ATTACHMENTS)
    raw = ('<main><article><h2>White List provinciale aggiornata alla data del 4 dicembre 2026</h2>'
           + anchors + '</article></main>').encode()

    class Store:
        def read_digest_verified(self, key):
            return raw

    got = qa.audit_notice(Store(), {"primary_originals_verified": 2},
                          landing=(base, sha256(raw).hexdigest(), len(raw)))
    assert got["exact_nonconflicting_pair"]
    assert got["semantic_notice_date_probe"] == {
        "explicit_candidate_date_cues": 1, "other_explicit_update_date_cues": 0,
    }
    assert not got["date_evidence_bound_to_verified_pair"] and not got["official_edition_date_approved"]


def test_tail_regions_show_independent_workbook_boundaries_without_cell_values():
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.worksheet.table import Table
    from pytest import raises
    from white_list_archive.parsers.catania_candidate import HEADERS

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Foglio1"
    labels = [HEADERS["listed"].get(pos, "SETTORE") for pos in range(8)]
    sheet.append(labels)
    sheet.append(["PRIVATE NAME 1", "PRIVATE PLACE 1", "", "2", "00000000001", "", "", ""])
    sheet.append(["PRIVATE NAME 2", "PRIVATE PLACE 2", "", "3", "00000000002", "", "", ""])
    sheet.append(["TAIL NAME 1", "TAIL PLACE 1"])
    sheet.append(["TAIL NAME 2", "TAIL PLACE 2"])
    sheet["A5"].font = Font(bold=True)
    sheet.auto_filter.ref = "A1:H3"
    sheet.add_table(Table(displayName="Demo", ref="A1:H4"))
    sheet.print_area = ["A1:H4", "A5:B5"]
    sheet.merge_cells("D5:E5")
    sheet.row_dimensions[5].hidden = True

    report = qa.profile_tail_regions(sheet, expected_anchored=2, expected_tail=2)
    assert report["auto_filter"]["anchored_rows_inside"] == 2
    assert report["auto_filter"]["tail_rows_inside"] == 0
    assert report["structured_table"]["tail_rows_inside"] == 1
    assert report["print_area"] == {"configured_ranges": 2, "ranges_spanning_required_columns": 1,
                                    "anchored_rows_inside": 2, "tail_rows_inside": 1}
    assert report["explicit_hidden_tail_rows"] == 1
    assert report["tail_rows_with_merged_cell_across_sector_or_identifier"] == 1
    assert report["tail_style_equals_an_anchored_row_style"] == 1
    assert report["no_row_dispositions"]
    assert not any(v in repr(report) for v in ("PRIVATE", "TAIL NAME", "00000000001", "A1:H"))
    with raises(ValueError):
        qa.profile_tail_regions(sheet, expected_anchored=2, expected_tail=1)
    sheet["G5"] = "stray data"
    with raises(ValueError):
        qa.profile_tail_regions(sheet, expected_anchored=2, expected_tail=2)


def test_tail_regions_count_sparse_labels_without_ignoring_data_like_rows():
    from openpyxl import Workbook
    from pytest import raises
    from white_list_archive.parsers.catania_candidate import HEADERS

    sheet = Workbook().active
    sheet.title = "Foglio1"
    sheet.append([HEADERS["listed"].get(pos, "SETTORE") for pos in range(8)])
    sheet.append(["PRIVATE heading"])
    sheet.append(["PRIVATE firm", "PRIVATE office", None, "I", "00000000001"])
    sheet.append([None, None, "PRIVATE lone cell"])
    sheet.append(["PRIVATE tail", "PRIVATE tail office"])
    report = qa.profile_tail_regions(sheet, expected_anchored=1, expected_tail=1)
    assert report["other_nonempty_physical_shapes"] == 2
    assert report["name_office_tail_rows"] == 1
    assert "PRIVATE" not in repr(report)
    sheet["G4"] = "PRIVATE source value"
    with raises(qa._TailRegionUnavailable) as failed:
        qa.profile_tail_regions(sheet, expected_anchored=1, expected_tail=1)
    assert failed.value.stage is qa._TailRegionStage.ANCHOR_CENSUS
    assert "PRIVATE" not in str(failed.value)


def test_tail_region_audit_keeps_provider_errors_out_and_reports_only_stage():
    class Store:
        def read_digest_verified(self, key):
            raise RuntimeError("PRIVATE provider detail")

    assert qa.audit_tail_regions(Store(), {}) == {"state": "unknown", "stage": "primary_precondition"}
    primary_receipt = {"results": [{"source_key": "catania-listed", "population": "listed",
                                    "primary_bytes": "sha256_verified"}]}
    assert qa.audit_tail_regions(Store(), primary_receipt) == {"state": "unknown", "stage": "pinned_readback"}
