from hashlib import sha256
import json

import pytest

from white_list_archive.acquisition import rovigo_intake as doc
from white_list_archive.acquisition.transform_triage import summary
from white_list_archive.parsers import legacy_applicant_candidates as legacy
from white_list_archive.parsers import successor_candidates as reader


def _extract(tmp_path, monkeypatch, area, table, paragraphs, **changes):
    raw = bytes.fromhex("d0cf11e0a1b11ae1")+b"synthetic"
    path = tmp_path / "test.doc"
    path.write_bytes(raw)
    cfg = dict(source_key=area+"-applicants", register_key=area+"-ordinary",
               authority_name="Synthetic", authority_key=area, register_name="Synthetic",
               population_scope="applicant", reference_date="", parser=legacy.PARSERS[area],
               source_page_url="synthetic", resource_url="synthetic", sha256=sha256(raw).hexdigest())
    cfg.update(changes)
    monkeypatch.setattr(doc, "_docbook", lambda data: (table, paragraphs))
    return reader.parse(path, cfg)


def test_same_row_identity_continuations_and_missing_identifier(tmp_path, monkeypatch):
    header = list(legacy._APPLICANT_HEADER)
    header[5] = "Data di presentazione dell’istanza"
    row = ["Test srl", "Town", "", "01234567897", "activity", "date", "outcome"]
    table = [header, row, ["", "", "", "", "activity2", "", ""], header, row[:3]+[""]+row[4:]]
    batch = _extract(tmp_path, monkeypatch, "imperia", table, [])
    record, = batch.records
    assert record["source_fields"]["locator"] == [2]
    assert record["source_fields"]["continuations"][0][0] == 3
    assert record["identifier_field_raw"] == "01234567897"
    assert record["reference_date"] == record["application_date"] == ""
    assert record["source_status"] == "other_or_unknown"
    assert batch.diagnostics["held_positions"] == [[[5], "unconfirmed"]]
    header[3] = "other field"
    with pytest.raises(ValueError):
        _extract(tmp_path, monkeypatch, "imperia", table, [])


def test_pipe_coordinates_and_shift_guard(tmp_path, monkeypatch):
    row = ["Test srl", "Town", "", "01234567897", "activity", "01/01/2026", ""]
    paras = ["Secret", "|".join([*legacy._APPLICANT_HEADER, "", *row, "", *row, "", ""])]
    batch = _extract(tmp_path, monkeypatch, "prato", [], paras)
    assert [r["source_fields"]["locator"] for r in batch.records] == [[9, 15], [17, 23]]
    for changes in (dict(reference_date="2026-01-01"), dict(sha256="0"*64),
                    dict(parser="wrong"), dict(population_scope="listed")):
        with pytest.raises(ValueError):
            _extract(tmp_path, monkeypatch, "prato", [], paras, **changes)
    with pytest.raises(ValueError):
        _extract(tmp_path, monkeypatch, "prato", [], [paras[1].replace("Town", "To|wn")])


def test_specific_directory_requires_content_and_pin():
    text = "Prefettura di Parma telefoni centrali 0521 0000 0521 0001 0521 0002"
    assert legacy.directory_clues(text)
    assert not legacy.directory_clues(text + " Codice fiscale")
    assert not legacy.directory_clues("elenco_telefonico_per_sito.pdf")
    assert not legacy.telephone_review(text.encode())


def test_held_rows_and_attachments_never_join_candidate_counts():
    row = dict(status="extracted_candidate_for_review", source_series_hypothesis="prato-applicants",
               records=5, private_readback=True, held_grid_rows=2, candidate_url="PRIVATE")
    output = summary([row, dict(row, status="reused_candidate_extraction"),
                      dict(row, status="manual_attachment_review", source_series_hypothesis="parma-operational")],
                     lane="unbound", report_verified=True)
    done, = output["new_candidates"]
    assert (done["rows"], done["held"], done["authority"]) == (5, 2, "prato")
    assert output["new_attachments"][0]["authority"] == "parma"
    assert "PRIVATE" not in json.dumps(output)


@pytest.mark.parametrize("confirmed", [True, False])
def test_pinned_pdf_cannot_reach_company_reader(monkeypatch, confirmed):
    from test_candidate_extract import _store
    from white_list_archive.acquisition import candidate_extract as queue
    from white_list_archive.publishing import public_national_registry as registry
    monkeypatch.setattr(legacy, "telephone_review", lambda data: confirmed)
    monkeypatch.setattr(registry, "_parse_source", lambda *_: pytest.fail("company reader invoked"))
    cap = dict(source_key="parma-robot-discovery", sha256=legacy.PARMA_DIRECTORY, byte_size=240301,
               capture_id="synthetic")
    job = dict(url="https://example.test/a.pdf", capture=cap, authority_key="parma",
               config=dict(source_key="parma-operational", parser="parma_operational"))
    monkeypatch.setattr(queue, "_verified_capture", lambda *a: (cap, {}, b"synthetic"))
    store = _store()
    fresh, replay = (queue.extract_one(job, store=store, code_revision="a"*40) for _ in range(2))
    assert fresh["status"] == ("manual_attachment_review" if confirmed else "quarantined")
    assert replay["status"] == ("reused_attachment_review" if confirmed else "reused_candidate_quarantine")
    assert fresh["private_readback"] and not fresh["publication_approved"]
    assert store.client.writes == 1


def test_receipt_keys_preserve_history_and_include_every_new_doc_dependency(tmp_path):
    from test_interpretation_code import _code_repository
    from white_list_archive.acquisition import candidate_extract as queue

    commit = _code_repository(tmp_path)
    for name in queue._EXTRA_PATHS:
        path = tmp_path / name
        if not path.suffix:
            path = path / "fixture.py"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("test-only implementation")
    prior = queue._implementation(commit(), tmp_path)
    assert prior.startswith("objects:")
    for name in queue._WORD_PATHS:
        (tmp_path / name).write_text("reader")
    assert queue._implementation(commit(), tmp_path) == prior
    (tmp_path / "src/white_list_archive/parsers/legacy_applicant_candidates.py").write_text("profile")
    updated = queue._implementation(commit(), tmp_path)
    assert updated.startswith("objects:") and updated != prior
    for name in queue._WORD_PATHS:
        (tmp_path / name).write_text("reader change")
        changed = queue._implementation(commit(), tmp_path)
        assert changed.startswith("objects:") and changed != updated
        updated = changed
    (tmp_path / queue._WORD_PATHS[0]).unlink()
    incomplete = commit()
    assert queue._implementation(incomplete, tmp_path) == "commit:" + incomplete
