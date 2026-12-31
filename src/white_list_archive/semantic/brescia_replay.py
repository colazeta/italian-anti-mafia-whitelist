"""Recheck reviewed Brescia workbooks and Cagliari PDFs. Emit aggregate diagnostics only."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile

from white_list_archive.publishing import presences
from white_list_archive.publishing.public_contract import public_record
from white_list_archive.publishing.publication_handoff import records_digest
from white_list_archive.semantic.fiscal_audit import measure
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
from white_list_archive.storage.private_observations import save_snapshot

STEM = "brescia-2026-12-15"
SIZES = {"brescia-listed": 298430, "brescia-applicants": 107571}


def replay(store, folder=Path("data/publication"), *, originals=None):
    from white_list_archive.publishing import public_national_registry as registry
    trial = json.loads((folder / "archive_trials" / (STEM + ".json")).read_bytes())
    if presences.fingerprint(trial) != presences.SELECTION[STEM]:
        raise ValueError("Trial drift")
    current = json.loads(presences.exports(folder)["presenze.json"])
    selected = {s["source_key"]: s for s in current["series"] if s["authority_key"] == "brescia"}
    records, reports = [], {}
    verified = {}
    if originals is not None and (type(originals) is not dict or originals):
        raise ValueError("An empty in-memory buffer is required")
    for cfg in trial["config"]["sources"]:
        key = cfg["source_key"]
        series = selected[key]
        change = trial["changes"][key]
        if (any(series[k] != cfg[k] for k in ("authority_key", "reference_date", "register_key",
                                              "population_scope", "sha256"))
                or series["presences"] != change["count"]):
            raise ValueError("Current scope mismatch")
        body = store.read_digest_verified(cfg["sha256"])
        if len(body) != SIZES[key]:
            raise ValueError("Workbook changed")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / (key + ".xlsx")
            path.write_bytes(body)
            batch = registry._parse_source(path, cfg)
            registry._validate_batch(cfg, batch)
        rows = [public_record(row) for row in batch.records]
        if len(rows) != change["count"] or records_digest(rows) != change["records_sha256"]:
            raise ValueError("Reviewed rows changed")
        reports[key] = measure(rows)
        if originals is not None:
            verified[key] = body
        records.extend(rows)
    if set(reports) != set(SIZES) or len(records) != 3187:
        raise ValueError("Incomplete Brescia pair")
    digest = save_snapshot(store, dict(schema_version=1, trial=presences.SELECTION[STEM],
                                        records=records, publication_approved=False))
    result = dict(series=reports, combined=measure(records), verified_sha256=digest)
    if originals is not None:
        originals.update(verified)
    return records, result


def cagliari_pair(store, folder=Path("data/publication")):
    return december_pair(store, folder, "cagliari", "2026-12-13", 806, 31)


def lucca_pair(store, folder=Path("data/publication")):
    return december_pair(store, folder, "lucca", "2026-12-15", 356, 107)


def december_pair(store, folder, area, day, listed, applicants):
    from white_list_archive.publishing import public_national_registry as registry
    from white_list_archive.parsers import december_pairs
    stem = area + "-" + day
    expected = {area+"-listed": listed, area+"-applicants": applicants}
    total = listed + applicants
    trial = json.loads((folder / "archive_trials" / (stem + ".json")).read_bytes())
    if presences.fingerprint(trial) != presences.SELECTION[stem]:
        raise ValueError("Trial drift")
    current = json.loads(presences.exports(folder)["presenze.json"])
    selected = {s["source_key"]: s for s in current["series"] if s["authority_key"] == area}
    if set(selected) != set(expected) or len(trial["config"]["sources"]) != 2:
        raise ValueError("Unexpected Cagliari series" if area == "cagliari" else "Unexpected Lucca series")
    records, reports = [], {}
    for cfg in trial["config"]["sources"]:
        key = cfg["source_key"]
        series = selected[key]
        change = trial["changes"][key]
        if (any(series[k] != cfg[k] for k in ("authority_key", "reference_date", "register_key",
                                              "population_scope", "sha256"))
                or series["presences"] != change["count"]):
            raise ValueError("Current scope mismatch")
        body = store.read_digest_verified(cfg["sha256"])
        if change["count"] != expected[key] or change["sha256"] != cfg["sha256"]:
            raise ValueError("Unexpected source")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / (key + ".pdf")
            path.write_bytes(body)
            batch = december_pairs.measure(path, cfg)
            registry._apply_parser_lineage(batch, cfg["parser"], "2")
        rows = [public_record(row) for row in batch.records]
        if len(rows) != change["count"] or records_digest(rows) != change["records_sha256"]:
            raise ValueError("Reviewed rows changed")
        reports[key] = measure(rows)
        records.extend(rows)
    if (set(reports) != set(expected) or len(records) != total
            or len({r["record_locator"] for r in records}) != total):
        raise ValueError("Incomplete December pair")
    digest = save_snapshot(store, dict(schema_version=1, trial=presences.SELECTION[stem],
                                        records=records, publication_approved=False))
    return records, dict(series=reports, combined=measure(records), verified_sha256=digest)


def taranto_pair(store, folder=Path("data/publication")):
    from white_list_archive.publishing import public_national_registry as registry
    from white_list_archive.acquisition.taranto_field_review import reconcile
    from white_list_archive.acquisition.release_readiness import taranto_evidence_rows
    stem = "taranto-2026-12-18-rcb6684e66ff7aa35"
    expected = {"taranto-listed": 400, "taranto-applicants": 228}
    trial = json.loads((folder / "archive_trials" / (stem + ".json")).read_bytes())
    if presences.fingerprint(trial) != presences.SELECTION[stem]:
        raise ValueError("Trial drift")
    current = json.loads(presences.exports(folder)["presenze.json"])
    selected = {s["source_key"]: s for s in current["series"] if s["authority_key"] == "taranto"}
    if set(selected) != set(expected) or len(trial["config"]["sources"]) != 2:
        raise ValueError("Unexpected Taranto series")
    records, reports = [], {}
    for cfg in trial["config"]["sources"]:
        key = cfg["source_key"]
        series = selected[key]
        change = trial["changes"][key]
        if (any(series[k] != cfg[k] for k in ("authority_key", "reference_date", "register_key",
                                              "population_scope"))
                or series["digest_basis"] != "semantic" or series["sha256"] != cfg["semantic_sha256"]
                or series["presences"] != change["count"]):
            raise ValueError("Current scope mismatch")
        body = store.read_digest_verified(cfg["sha256"])
        if change["count"] != expected[key] or change["sha256"] != cfg["sha256"]:
            raise ValueError("Unexpected source")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / (key + ".html")
            path.write_bytes(body)
            batch = registry._parse_source(path, cfg)
            registry._validate_batch(cfg, batch)
            reconcile(taranto_evidence_rows(path, cfg["population_scope"]), batch.records, cfg)
            if registry._semantic_digest(batch.records) != cfg["semantic_sha256"]:
                raise ValueError("Semantic source mismatch")
        rows = [public_record(row) for row in batch.records]
        if len(rows) != change["count"] or records_digest(rows) != change["records_sha256"]:
            raise ValueError("Reviewed rows changed")
        reports[key] = measure(rows)
        records.extend(rows)
    if (set(reports) != set(expected) or len(records) != 628
            or len({r["record_locator"] for r in records}) != 628):
        raise ValueError("Incomplete Taranto pair")
    digest = save_snapshot(store, dict(schema_version=1, trial=presences.SELECTION[stem],
                                        records=records, publication_approved=False))
    return records, dict(series=reports, combined=measure(records), verified_sha256=digest)


def _selected_diagnostics(message, store, path, current, supplement, cagliari):
    """Keep independent measurements and withhold success for incomplete execution."""
    blocked = []
    if "[name-residue]" in message:
        import fiscal_name_evidence
        import fiscal_residual_names

        result = fiscal_name_evidence.run(store, path, cagliari)
        print("Selected name evidence", json.dumps(result, sort_keys=True))
        if (result["approvals"] or result["publications"]
                or any(result[k].get("unverified") or result[k].get("cards") != n
                       or result[k].get("occurrences") != count
                       or sum(result[k].get("outcomes", {}).values()) != n
                       for k, n, count in (("macerata", 8, 13), ("cagliari", 1, 1)))):
            blocked.append("selected-names")
        report = fiscal_residual_names.run(store, path, current, supplement)
        print("Residual name evidence", json.dumps(report, sort_keys=True))
        if (report["expected"] != 11 or report["reviewed"] != 11 or report["unverified"]
                or sum(report["outcomes"].values()) != 11 or report["approvals"] or report["publications"]):
            blocked.append("residual-names")
    if "[minimal-review]" in message:
        import fiscal_minimal_review

        report = fiscal_minimal_review.review(path, current, supplement)
        print("Minimal review", json.dumps(report, sort_keys=True))
        if (report["status"] != "compared" or report["detailed"] != 85088 or report["series"] != 188
                or report["rows"] != 1362 or report["publication_approved"] is not False
                or report["recoverable_cards"] is not None):
            blocked.append("minimal-review")
    if "[access-residue]" in message:
        import fiscal_access_residue

        report = fiscal_access_residue.review(path, current, supplement)
        print("Access residue", json.dumps(report, sort_keys=True))
        expected = dict(status="compared", rows=2401, series=18, authorities=14, listed=1183,
                        applicant=1218, receipt_rows=266, detailed=85088, national_series=188,
                        decision_only_cards=None, writes=0, recoverable_cards=None)
        if (report.get("publication_approved") is not False or not expected.items() <= report.items()):
            blocked.append("access-residue")
    markers = message.split()
    if "[activity-groups]" in markers and "[partial-sources]" not in markers:
        raise SystemExit("Unverified access comparison")
    if "[mixed-access]" in markers and "[partial-sources]" not in markers:
        import fiscal_mixed_access

        report = fiscal_mixed_access.run(store, path, current, supplement)
        print("Mixed access", json.dumps(report, sort_keys=True))
        expected = dict(status="compared", series=6, selected=2518, cards=921, one_to_one=509,
                        equal_multiplicity=412, minimal=1597, detailed=85088, writes=0,
                        recoverable_cards=None)
        if (report.get("publication_approved") is not False or not expected.items() <= report.items()):
            blocked.append("mixed-access")
    if "[partial-sources]" in markers or "[access-dossier]" in markers:
        # The two reviews use different cohorts, share the staged products and
        # publish no card count. A failed gate does not suppress its sibling.
        blocked.extend(_access_groups(markers, store, path, current, supplement))
    return blocked


def _access_groups(markers, store, path, current, supplement):
    head = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    repo = "colazeta/italian-anti-mafia-whitelist"
    if (os.getenv("GITHUB_REPOSITORY") != repo or head["repository"]["full_name"] != repo
            or os.getenv("GITHUB_JOB") != "protected-pairs" or os.getenv("GITHUB_EVENT_NAME") != "push"
            or os.getenv("GITHUB_REF") != "refs/heads/main" or head["ref"] != "refs/heads/main"
            or not head["after"] or head["after"] != os.getenv("GITHUB_SHA")
            or head["head_commit"]["id"] != head["after"] or head["head_commit"]["message"].split() != markers
            or any(markers.count(key) > 1 for key in ("[access-dossier]", "[partial-sources]", "[activity-groups]"))
            or ("[activity-groups]" in markers
                and any(head["head_commit"]["message"].count(key) != 1
                        for key in ("[partial-sources]", "[activity-groups]")))):
        raise SystemExit("Unverified access comparison")
    blocked = []
    common = dict(status="compared", detailed=85088, writes=0,
                  decision_only_cards=None, recoverable_cards=None)
    requests = {"[original-sheets]", "[bound-sheets]", "[sequence-sheets]", "[partial-sheets]", "[ragusa-sheets]", "[vibo-status]", "[vibo-sheets]", "[paired-requests]", "[terni-pair]", "[pdf-labels]", "[paired-pdfs]"}.intersection(markers)
    if requests:
        marker, = requests
        _sheet_request(head["head_commit"]["message"], marker)
        if marker == "[paired-pdfs]":
            import fiscal_paired_pdfs as producer
        elif marker == "[pdf-labels]":
            import fiscal_pdf_labels as producer
        elif marker == "[terni-pair]":
            import fiscal_terni_pair as producer
        elif marker == "[paired-requests]":
            import fiscal_paired_requests as producer
        elif marker == "[vibo-sheets]":
            import fiscal_vibo_sheets as producer
        elif marker == "[vibo-status]":
            import fiscal_vibo_status as producer
        elif marker == "[ragusa-sheets]":
            import fiscal_ragusa_sections as producer
        elif marker == "[partial-sheets]":
            import fiscal_partial_sheets as producer
        elif marker == "[sequence-sheets]":
            import fiscal_sequence_sheets as producer
        elif marker == "[bound-sheets]":
            import fiscal_bound_sheets as producer
        else:
            import fiscal_original_names as producer
        import logging
        previous = logging.root.manager.disable
        try:
            logging.disable(logging.CRITICAL)
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                receipt = producer.retain(store, path, current, supplement)
        except (Exception, SystemExit) as exc:
            import traceback
            lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                     if f.filename == producer.__file__]
            blocked.append(marker[1:-1])
            print("Original sheets held", type(exc).__name__, lines)
        else:
            print("Original sheets", json.dumps(receipt, sort_keys=True))
            if marker == "[paired-pdfs]" and receipt.get("incomplete"):
                blocked.append("paired-pdfs")
        finally:
            logging.disable(previous)
    elif "[access-dossier]" in markers:
        import fiscal_access_dossier

        transfer = [] if "[terni-members]" in markers else None
        options = {} if transfer is None else dict(terni_transfer=transfer)
        sheets = [] if "[dossier-sheets]" in markers else None
        if sheets is not None:
            _sheet_request(head["head_commit"]["message"])
            options["sheets"] = sheets
        report = fiscal_access_dossier.run(store, path, current, supplement, **options)
        print("Access dossier", json.dumps(report, sort_keys=True))
        expected = dict(common, rows=268, dossier_review=70, source_review=198, selected=2401,
                        series=18, receipt_rows=266, national_series=188)
        if (report.get("publication_approved") is not False or not expected.items() <= report.items()
                or set(report.get("outcomes", {})) != set(fiscal_access_dossier.OUTCOMES)):
            blocked.append("access-dossier")
        elif sheets is not None:
            try:
                payload, = sheets
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    receipt = fiscal_access_dossier.retain_sheets(store, payload)
            except (Exception, SystemExit):
                blocked.append("dossier-sheets")
                print("Dossier sheets held")
            else:
                print("Dossier sheets", json.dumps(receipt, sort_keys=True))
        elif transfer is not None:
            import terni_members
            try:
                payload, = transfer
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    receipt = terni_members.retain(store, payload)
            except (Exception, SystemExit):
                blocked.append("terni-members")
                print("Terni membership held")
            else:
                print("Terni membership", json.dumps(receipt, sort_keys=True))
    if "[partial-sources]" in markers:
        import fiscal_partial_sources

        if "[activity-groups]" in markers:
            import fiscal_activity_groups

            activity = {}
            report = fiscal_partial_sources.run(store, path, current, supplement, activity=activity)
            if fiscal_activity_groups.complete(activity):
                print("Activity groups", json.dumps(activity, sort_keys=True))
            else:
                stage = activity.get("status")
                if stage not in ("held_baseline", "held_selection", "held_cells", "held_attributes", "held_summary"):
                    stage = "unverified"
                print("Activity groups", json.dumps({"status": stage}))
                blocked.append("activity-groups")
        else:
            report = fiscal_partial_sources.run(store, path, current, supplement)
        print("Partial sources", json.dumps(report, sort_keys=True))
        expected = dict(common, series=6, selected=2518, cards=921, one_to_one=509, approvals=0,
                        equal_multiplicity=412, minimal=1597, single_pair=112, repeated=521, publications=0)
        if (report.get("publication_approved") is not False or not expected.items() <= report.items()
                or set(report.get("headings", {})) != set(fiscal_partial_sources.SINGLE)
                or set(report.get("reasons", {})) != set(fiscal_partial_sources.REPEATED)):
            blocked.append("partial-sources")
    return blocked


def _sheet_request(message, marker="[dossier-sheets]"):
    _bound_markers(message, "[access-dossier]", marker)
    if message.count("[") != 2 or message.count("]") != 2:
        raise SystemExit("Require the isolated dossier request")


def _field_source(store):
    """Observe three ordinary read paths only on the requested protected main push."""
    if os.getenv("GITHUB_EVENT_NAME") != "push" or os.getenv("GITHUB_REF") != "refs/heads/main":
        return store, []
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    head = event.get("head_commit") or {}
    markers = head.get("message", "").split()
    if "[paired-pdfs]" in head.get("message", ""):
        _sheet_request(head["message"], "[paired-pdfs]")
    if "[pdf-labels]" in head.get("message", ""):
        _sheet_request(head["message"], "[pdf-labels]")
    if "[terni-pair]" in head.get("message", ""):
        _sheet_request(head["message"], "[terni-pair]")
    if "[paired-requests]" in head.get("message", ""):
        _sheet_request(head["message"], "[paired-requests]")
    if "[vibo-sheets]" in head.get("message", ""):
        _sheet_request(head["message"], "[vibo-sheets]")
    if "[vibo-status]" in head.get("message", ""):
        _sheet_request(head["message"], "[vibo-status]")
    if "[ragusa-sheets]" in head.get("message", ""):
        _sheet_request(head["message"], "[ragusa-sheets]")
    if "[partial-sheets]" in head.get("message", ""):
        _sheet_request(head["message"], "[partial-sheets]")
    if "[sequence-sheets]" in head.get("message", ""):
        _sheet_request(head["message"], "[sequence-sheets]")
    if "[bound-sheets]" in head.get("message", ""):
        _sheet_request(head["message"], "[bound-sheets]")
    if "[original-sheets]" in head.get("message", ""):
        _sheet_request(head["message"], "[original-sheets]")
    if "[dossier-sheets]" in head.get("message", ""):
        _sheet_request(head["message"])
    if "[terni-members]" in markers:
        _bound_markers(head["message"], "[access-dossier]", "[terni-members]")
        if head["message"].count("[") != 2 or head["message"].count("]") != 2:
            raise SystemExit("Require the isolated Terni request")
    if "[documentary-columns]" in head.get("message", ""):
        _bound_markers(head["message"], "[access-sources]", "[documentary-columns]")
        if head["message"].count("[") != 2 or head["message"].count("]") != 2:
            raise SystemExit("Require the documentary columns request on its own")
    if "[series-sheets]" in head.get("message", ""):
        _bound_markers(head["message"], "[access-sources]", "[access-candidates]",
                       "[access-eligibility]", "[series-sheets]")
        if head["message"].count("[") != 4 or head["message"].count("]") != 4:
            raise SystemExit("Require the isolated series request")
    if "[vicenza-sheets]" in head.get("message", ""):
        _bound_markers(head["message"], "[access-sources]", "[access-candidates]",
                       "[access-eligibility]", "[vicenza-sheets]")
        if head["message"].count("[") != 4 or head["message"].count("]") != 4:
            raise SystemExit("Require the isolated Vicenza request")
    if "[access-projection]" in markers:
        _bound_markers(head["message"], "[access-sources]", "[access-candidates]",
                       "[access-eligibility]", "[access-projection]")
        if head["message"].count("[") != 4 or head["message"].count("]") != 4:
            raise SystemExit("Unverified access projection")
    extra = "[access-eligibility]"
    if extra in head.get("message", "") and (
        head["message"].count(extra) != 1 or markers.count(extra) != 1
        or "[access-candidates]" not in markers
    ):
        raise SystemExit("Unverified access eligibility request")
    if "[access-candidates]" in markers:
        if (event.get("ref") != "refs/heads/main" or event.get("after") != head.get("id")
                or event.get("repository", {}).get("full_name") != os.getenv("GITHUB_REPOSITORY")
                or any(head["message"].count(key) != 1 or markers.count(key) != 1
                       for key in ("[access-sources]", "[access-candidates]"))):
            raise SystemExit("Unverified access comparison")
    added = {"[anchor-glyphs]", "[name-literals]"} & set(markers)
    if added:
        expected = added | ({"[name-boundaries]"} if "[anchor-glyphs]" in added else set())
        if (event.get("ref") != "refs/heads/main" or event.get("after") != head.get("id")
                or event.get("repository", {}).get("full_name") != os.getenv("GITHUB_REPOSITORY")
                or ("[name-literals]" in added and {"[name-residue]", "[fiscal-display]"} & set(markers))
                or any(head["message"].count(key) != 1 or markers.count(key) != 1 for key in expected)):
            raise SystemExit("Unverified name comparison")
    if not added and "[access-sources]" not in markers and "[name-boundaries]" not in markers:
        return store, []
    if (os.getenv("GITHUB_REPOSITORY") != "colazeta/italian-anti-mafia-whitelist"
            or os.getenv("GITHUB_JOB") != "protected-pairs"
            or not head.get("id") or head["id"] != os.getenv("GITHUB_SHA")):
        raise SystemExit("Unverified field check request")
    if "[access-sources]" in markers:
        import fiscal_access_sources
        return fiscal_access_sources.Inputs(store), markers
    return store, markers


def _field_checks(markers, source, store, path, current, supplement):
    """An incomplete result never qualifies the other measurement or any publication."""
    blocked = []
    if "[access-sources]" in markers:
        if "[access-candidates]" in markers:
            import fiscal_access_candidates

            eligibility, projection, transfer = {}, {}, []
            if "[access-eligibility]" in markers:
                options = {}
                expand = "[series-sheets]" in markers
                vicenza = "[vicenza-sheets]" in markers
                if expand or vicenza or "[access-projection]" in markers:
                    options = dict(projection=projection,
                                   on_projection=lambda raw, summary: transfer.append((raw, summary)))
                    if expand:
                        options["expand"] = True
                    if vicenza:
                        options["vicenza"] = True
                report, candidates = fiscal_access_candidates.run(
                    source, path, current, supplement, eligibility=eligibility, **options)
                if fiscal_access_candidates._digest(report) != fiscal_access_candidates.ANCHOR:
                    report = {"status": "held"}
            else:
                report, candidates = fiscal_access_candidates.run(source, path, current, supplement)
            if fiscal_access_candidates.complete(candidates):
                print("Access candidates", json.dumps(candidates, sort_keys=True))
            else:
                stage = candidates.get("status") if isinstance(candidates, dict) else None
                if stage not in ("held_sources", "held_products", "held_national", "held_review", "held_suppression"):
                    stage = "unverified"
                print("Access candidates", json.dumps({"status": stage}))
                blocked.append("access-candidates")
            if "[access-eligibility]" in markers:
                import fiscal_access_eligibility

                if (fiscal_access_eligibility.complete(eligibility)
                        and report.get("status") == "compared"
                        and fiscal_access_candidates._digest(candidates) == fiscal_access_eligibility.ANCHOR):
                    print("Access eligibility", json.dumps(eligibility, sort_keys=True))
                else:
                    print("Access eligibility", json.dumps({"status": "held"}))
                    blocked.append("access-eligibility")
                if expand or vicenza or "[access-projection]" in markers:
                    try:
                        validate = fiscal_access_eligibility.complete_projection
                        if expand:
                            import fiscal_documentary_series
                            validate = fiscal_documentary_series.complete
                        if vicenza:
                            import fiscal_vicenza_sheets
                            validate = fiscal_vicenza_sheets.complete
                        import recover_five_cells
                        from white_list_archive.publishing import companies
                        if (blocked or eligibility.get("technical_scope") != "whole"
                                or not validate(projection)):
                            raise ValueError()
                        (raw, summary), = transfer
                        if (summary != projection or type(raw) is not bytes
                                or len(raw) != projection["bytes"] or companies.digest(raw) != projection["sha256"]):
                            raise ValueError()
                        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                            digest, reused = recover_five_cells._retain(store, json.loads(raw))
                        if digest != projection["sha256"] or type(reused) is not bool:
                            raise ValueError()
                    except (Exception, SystemExit):
                        blocked.append("access-projection")
                        print("Access projection", json.dumps({"status": "held"}))
                    else:
                        print("Access projection", json.dumps(dict(projection, status="retained_private",
                                                                   reused=reused, publications=0), sort_keys=True))
                    finally:
                        transfer.clear()
        elif "[documentary-columns]" in markers:
            import fiscal_access_columns
            import fiscal_access_sources

            def save(report, evidence):
                transfer.append(fiscal_access_columns.retain(source, report, evidence, supplement))

            transfer = []
            report = fiscal_access_sources.run(source, path, current, supplement, on_columns=save)
            if (report.get("status") == "compared" and len(transfer) == 1
                    and fiscal_access_columns.complete(transfer[0])):
                print("Documentary columns", json.dumps(transfer[0], sort_keys=True))
            else:
                print("Documentary columns held")
                blocked.append("documentary-columns")
        else:
            import fiscal_access_sources

            report = fiscal_access_sources.run(source, path, current, supplement)
        print("Access sources", json.dumps(report, sort_keys=True))
        expected = dict(status="compared", rows=1362, isolated=1178, verified_series=11,
                        inputs=38, recoverable_cards=None)
        if (report.get("publication_approved") is not False or not expected.items() <= report.items()):
            blocked.append("access-sources")
    if "[name-boundaries]" in markers:
        import fiscal_name_boundaries
        witness = None
        if "[anchor-glyphs]" in markers:
            import fiscal_anchor_glyphs
            witness = fiscal_anchor_glyphs.Witness()
        try:
            args = {"witness": witness} if witness is not None else {}
            report = fiscal_name_boundaries.run(store, path, current, supplement, **args)
        except (Exception, SystemExit) as exc:
            raise SystemExit(f"Name boundary verification failed ({type(exc).__name__})") from None
        print("Name boundaries", json.dumps(report, sort_keys=True))
        expected = dict(expected=16, reviewed=16, unverified=0, approvals=0, publications=0)
        totals = dict(boundary_cards=9, boundary_occurrences=14, anchors=7, disagreements=2)
        if (not expected.items() <= report.items() or report.get("blocked")
                or any(sum(report.get(key, {}).values()) != value for key, value in totals.items())):
            blocked.append("name-boundaries")
        if witness is not None:
            result = witness.finish(report)
            if not fiscal_anchor_glyphs.complete(result) or "name-boundaries" in blocked:
                result = {"status": "unverified"}
                blocked.append("anchor-glyphs")
            print("Anchor glyphs", json.dumps(result, sort_keys=True))
    if "[name-literals]" in markers:
        import fiscal_name_literals
        try:
            literals = fiscal_name_literals.run(store, path, current, supplement)
            if not fiscal_name_literals.complete(literals):
                blocked.append("name-literals")
            shared = fiscal_name_literals.for_log(literals)
        except (Exception, SystemExit):
            shared = {"status": "unverified"}
            if "name-literals" not in blocked:
                blocked.append("name-literals")
        print("Name literals", json.dumps(shared, sort_keys=True))
    return blocked


def _fiscal_reviews(store, current, path, supplement, *, strict=False):
    """Treat the log-safe checks separately from the private callbacks."""
    import fiscal_residual
    import fiscal_spacing

    checks, held = [], []
    apply, report = fiscal_spacing.review(store, current)
    print("Fiscal spacing", json.dumps(report, sort_keys=True))
    if (report.get("status") != "checked" or report["publication_approved"] is not False
            or report["rows"] != 484 or report["candidates"] != 93
            or not 0 <= report["verified"] <= 93 or bool(report["verified"]) != callable(apply)):
        if strict or report.get("status") != "held_selection":
            held.append("spacing")
    elif apply is not None:
        checks.append(({fiscal_spacing.SOURCE}, apply, report["verified"]))

    apply, report = fiscal_residual.review(store, current, path=path, supplement=supplement)
    print("Fiscal residual", json.dumps(report, sort_keys=True))
    series = report["series"]
    # A missing original or a failed reader is distinct from a change of edition.
    # A certified edition may still be reviewed after another one is superseded.
    unavailable = [s for s in series.values() if s.get("unverified")]
    complete = {k: v for k, v in series.items() if not v.get("unverified")}
    if (series.keys() != fiscal_residual.PINS.keys() or report["publication_approved"] is not False
            or report["unverified_series"] != len(unavailable)
            or sum(v["verified"] for v in complete.values()) != report["verified"]
            or not 0 <= report["verified"] <= 32 or bool(report["verified"]) != callable(apply)):
        held.append("residual-balance")
    else:
        if ((strict and unavailable) or any(v.get("gate") != "selection" for v in unavailable)
                or (not unavailable and (sum(v["rows"] for v in complete.values()) != 2521
                                         or sum(v["unresolved_before"] for v in complete.values()) != 104))):
            held.append("residual-series")
        elif apply is not None:
            checks.append((set(complete), apply, report["verified"]))
    focus = report["focus"]
    if strict and (focus.keys() != fiscal_residual.FOCUS.keys()
                   or sum(s.get("rows", 0) for s in focus.values()) != 7140
                   or sum(s.get("unresolved", 0) for s in focus.values()) != 821):
        held.append("residual-focus")
    return checks, held


def _bound_markers(message, *markers):
    """Match the exact push revision and single, isolated opt-ins before callbacks."""
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    repo = "colazeta/italian-anti-mafia-whitelist"
    if (os.getenv("GITHUB_REPOSITORY") != repo or event["repository"]["full_name"] != repo
            or os.getenv("GITHUB_JOB") != "protected-pairs" or os.getenv("GITHUB_EVENT_NAME") != "push"
            or os.getenv("GITHUB_REF") != "refs/heads/main" or event["ref"] != "refs/heads/main"
            or not event["after"] or event["after"] != os.getenv("GITHUB_SHA")
            or event["head_commit"]["id"] != event["after"] or event["head_commit"]["message"] != message
            or any(message.split().count(k) != 1 or message.count(k) != 1 for k in markers)):
        raise SystemExit("Unverified protected fiscal comparison")


def _rieti_trace(message):
    marker = "[rieti-columns]"
    if marker not in message.split():
        return None
    _bound_markers(message, marker)
    if message.count("[") != 1 or message.count("]") != 1:
        raise SystemExit("Require the Rieti request on its own")
    return {}


def _brescia_inputs():
    if os.getenv("GITHUB_EVENT_NAME") == "push" and os.getenv("GITHUB_REF") == "refs/heads/main":
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        message = (event.get("head_commit") or {}).get("message", "")
        if "[brescia-cells]" in message.split():
            _bound_markers(message, "[brescia-cells]")
            return {}
    return None


def _brescia_cells(originals, records):
    if originals is None:
        return []
    import fiscal_brescia_cells

    try:
        report = fiscal_brescia_cells.run(originals, records)
        if fiscal_brescia_cells.complete(report):
            print("Brescia cells", json.dumps(report, sort_keys=True))
            return []
        stage = report.get("status") if isinstance(report, dict) else None
    except (Exception, SystemExit):
        stage = None
    finally:
        originals.clear()
    if stage not in ("held_selection", "held_records", "held_positions", "held_cells", "held_summary"):
        stage = "unverified"
    print("Brescia cells", json.dumps({"status": stage}))
    return ["brescia-cells"]


_FIELD_READERS = ("[word-cells]", "[html-cells]", "[pdf-fields]")


def _readback_markers(message):
    markers = tuple(m for m in _FIELD_READERS if m in message.split())
    # replay-916 predates the national Word reader and uses the same last
    # token. Only a complete, unambiguous candidate request belongs to it.
    if "[word-cells]" in markers and ("[word-52393971951]" in message or "[word-sectors]" in message):
        _bound_markers(message, "[word-52393971951]", "[word-sectors]", "[word-cells]")
        if "[residue-map]" in message or len(markers) != 1:
            raise SystemExit("Ambiguous Word comparison")
        return ()
    if markers:
        _bound_markers(message, "[residue-map]", *markers)
    return markers


def _field_results(markers, store, html_inputs):
    """Make each opt-in independent, even when another proof is unavailable."""
    jobs = []
    if "[word-cells]" in markers:
        import fiscal_word_cells
        jobs.append(("Word cells", fiscal_word_cells, store))
    if "[html-cells]" in markers:
        import fiscal_html_cells
        jobs.append(("HTML cells", fiscal_html_cells, html_inputs))
    if "[pdf-fields]" in markers:
        import fiscal_pdf_fields
        jobs.append(("PDF fields", fiscal_pdf_fields, store))
    return jobs


def _residue_map(message, path, current, supplement, checks, blocked, *, store=None, html_inputs=None):
    """Reuse the two verified overlays and the national proof, only on main."""
    marker = "[residue-map]"
    requested = _readback_markers(message)
    if marker not in message.split():
        return []
    _bound_markers(message, marker)
    if blocked:
        print("Fiscal residue map", json.dumps({"status": "held_prior"}))
        return ["residue-map"]
    import fiscal_residue_map

    jobs = _field_results(requested, store, html_inputs)
    outcomes = {}

    def observe(selected, groups, prior):
        for label, reader, source in jobs:
            try:
                # The comparison must not alter either the national groups
                # or the frozen map. Only return a closed, aggregated summary.
                result = reader.run(source, selected, groups, prior)
                if getattr(reader, "valid", reader.complete)(result):
                    outcomes[label] = result, reader.complete(result)
            except (Exception, SystemExit):
                continue

    options = dict(inspect_groups=observe) if jobs else {}
    report = fiscal_residue_map.review(path, current, supplement, checks, **options)
    if fiscal_residue_map.complete(report):
        print("Fiscal residue map", json.dumps(report, sort_keys=True))
        errors = []
        for label, reader, _ in jobs:
            result, complete = outcomes.get(label, ({"status": "unverified"}, False))
            print(label, json.dumps(result, sort_keys=True, allow_nan=False))
            if not complete:
                errors.append(reader.MARKER[1:-1])
        return errors
    stage = report.get("status") if isinstance(report, dict) else None
    if stage not in ("held_selection", "held_evidence", "held_national", "held_partition", "held_privacy"):
        stage = "unverified"
    print("Fiscal residue map", json.dumps({"status": stage}))
    return ["residue-map"]


def _fiscal_diagnostics(message, store, path, current, supplement):
    """Never use numeric display formats or similar glyphs to fill in digits."""
    held = []
    markers = message.split()
    hierarchy = "[fiscal-inheritance]" in markers
    if hierarchy:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        repo = "colazeta/italian-anti-mafia-whitelist"
        if (os.getenv("GITHUB_REPOSITORY") != repo or event["repository"]["full_name"] != repo
                or os.getenv("GITHUB_JOB") != "protected-pairs" or os.getenv("GITHUB_EVENT_NAME") != "push"
                or os.getenv("GITHUB_REF") != "refs/heads/main" or event["ref"] != "refs/heads/main"
                or not event["after"] or event["after"] != os.getenv("GITHUB_SHA")
                or event["head_commit"]["id"] != event["after"] or event["head_commit"]["message"] != message
                or any(markers.count(key) != 1 or message.count(key) != 1
                       for key in ("[fiscal-display]", "[fiscal-inheritance]"))):
            raise SystemExit("Unverified style comparison")
    if "[fiscal-display]" in message:
        if hierarchy:
            import fiscal_inheritance

            report, inheritance = fiscal_inheritance.review(store, current, path=path)
            if fiscal_inheritance.complete(inheritance):
                print("Fiscal inheritance", json.dumps(inheritance, sort_keys=True))
            else:
                stage = inheritance.get("status") if isinstance(inheritance, dict) else None
                if stage not in ("held_baseline", "held_hierarchy", "held_balance"):
                    stage = "unverified"
                print("Fiscal inheritance", json.dumps({"status": stage}))
                held.append("inheritance")
        else:
            import fiscal_display

            report = fiscal_display.review(store, current, path=path)
        print("Fiscal display", json.dumps(report, sort_keys=True))
        if (report["unverified"] or report["expected"] != 137 or report["reviewed"] != 137
                or len(report["series"]) != 9 or report["corrections"] or report["display_verified"]
                or report["publication_approved"] is not False):
            held.append("display")
    if "[pdf-literals]" in message:
        import fiscal_pdf_literals

        report = fiscal_pdf_literals.run(store, path, current, supplement)
        print("Fiscal PDF literals", json.dumps(report, sort_keys=True))
        if (report["unverified_cases"] or report["unverified_series"] or len(report["series"]) != 6
                or report["unresolved"] != 821 or report["observations"] != 7140
                or report["occurrences"] != 870 or report["documents"] != 15 or report["pages"] != 507
                or report["same_glyphs"] + report["review"] != 821
                or report["publication_approved"] is not False or report["census_changed"] is not False):
            held.append("pdf-literals")
    return held


def run(path):
    from white_list_archive.semantic.fiscal_audit import main
    originals = _brescia_inputs()
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            cfg = StoreConfig.from_env()
            store = EvidenceStore(client_for(cfg), cfg)
            records, report = replay(store, originals=originals) if originals is not None else replay(store)
    except Exception as exc:
        # Keep exception messages and workbook values out of the runner log.
        import traceback
        frame = [f.lineno for f in traceback.extract_tb(exc.__traceback__) if f.filename == __file__]
        raise SystemExit(f"Brescia verification failed ({type(exc).__name__}, lines {frame})") from None
    print("Brescia verified", json.dumps(report, sort_keys=True))
    brescia_holds = _brescia_cells(originals, records)
    if os.getenv("GITHUB_EVENT_NAME") == "push" and os.getenv("GITHUB_REF") == "refs/heads/main":
        message = (json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes()).get("head_commit") or {}).get("message", "")
        marker = "[brescia-successor]"
        if marker in message.split():
            _bound_markers(message, marker)
            if message.count("[") != 1 or message.count("]") != 1:
                raise SystemExit("Require isolated Brescia request")
            import fiscal_brescia_successor
            try:
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    balance = fiscal_brescia_successor.run(store)
            except Exception as exc:
                import traceback
                lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                         if f.filename == fiscal_brescia_successor.__file__]
                print(f"Brescia successor failed ({type(exc).__name__}, lines {lines})")
                brescia_holds.append("brescia-successor")
            else:
                print("Brescia successor", json.dumps(balance, sort_keys=True))
    from white_list_archive.semantic import venezia_replay
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            venezia, details = venezia_replay.replay(store)
    except Exception as exc:
        import traceback
        lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                 if f.filename == venezia_replay.__file__]
        raise SystemExit(f"Venezia verification failed ({type(exc).__name__}, lines {lines})") from None
    print("Venezia verified", json.dumps(details, sort_keys=True))
    from white_list_archive.semantic import potenza_replay
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            potenza, summary = potenza_replay.replay(store)
    except Exception as exc:
        import traceback
        lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                 if f.filename == potenza_replay.__file__]
        raise SystemExit(f"Potenza verification failed ({type(exc).__name__}, lines {lines})") from None
    print("Potenza verified", json.dumps(summary, sort_keys=True))
    import salerno_fiscal
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            salerno, receipt = salerno_fiscal.replay(store)
    except Exception as exc:
        import traceback
        lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                 if f.filename == salerno_fiscal.__file__]
        raise SystemExit(f"Salerno verification failed ({type(exc).__name__}, lines {lines})") from None
    print("Salerno verified", json.dumps(receipt, sort_keys=True))
    import reggio_emilia_fiscal
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            reggio, result = reggio_emilia_fiscal.replay(store)
    except Exception as exc:
        import traceback
        lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                 if f.filename == reggio_emilia_fiscal.__file__]
        raise SystemExit(f"Reggio Emilia verification failed ({type(exc).__name__}, lines {lines})") from None
    print("Reggio Emilia verified", json.dumps(result, sort_keys=True))
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            cagliari, summary = cagliari_pair(store)
    except Exception as exc:
        import traceback
        lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                 if f.filename == __file__]
        raise SystemExit(f"Cagliari verification failed ({type(exc).__name__}, lines {lines})") from None
    print("Cagliari verified", json.dumps(summary, sort_keys=True))
    import reggio_calabria_fiscal
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            calabria, result = reggio_calabria_fiscal.replay(store)
    except Exception as exc:
        import traceback
        lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                 if f.filename == reggio_calabria_fiscal.__file__]
        raise SystemExit(f"Reggio Calabria verification failed ({type(exc).__name__}, lines {lines})") from None
    print("Reggio Calabria verified", json.dumps(result, sort_keys=True))
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            taranto, summary = taranto_pair(store)
    except Exception as exc:
        import traceback
        lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                 if f.filename == __file__]
        raise SystemExit(f"Taranto verification failed ({type(exc).__name__}, lines {lines})") from None
    print("Taranto verified", json.dumps(summary, sort_keys=True))
    import savona_fiscal
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            savona, summary = savona_fiscal.replay(store)
    except Exception as exc:
        import traceback
        lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                 if f.filename == savona_fiscal.__file__]
        raise SystemExit(f"Savona verification failed ({type(exc).__name__}, lines {lines})") from None
    print("Savona verified", json.dumps(summary, sort_keys=True))
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            lucca, result = lucca_pair(store)
    except Exception as exc:
        raise SystemExit(f"Lucca verification failed ({type(exc).__name__})") from None
    print("Lucca verified", json.dumps(result, sort_keys=True))
    import brindisi_fiscal
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            brindisi, result = brindisi_fiscal.replay(store)
    except Exception as exc:
        import traceback
        lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                 if f.filename == brindisi_fiscal.__file__]
        raise SystemExit(f"Brindisi verification failed ({type(exc).__name__}, lines {lines})") from None
    print("Brindisi verified", json.dumps(result, sort_keys=True))
    supplement = (records + venezia + potenza + salerno + reggio + cagliari
                  + calabria + taranto + savona + lucca + brindisi)
    import documentary_fiscal
    current = json.loads(presences.exports(Path("data/publication"))["presenze.json"])["series"]
    blocked = brescia_holds
    for area in documentary_fiscal.PINS:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                added, result = documentary_fiscal.replay(store, area, current)
        except Exception as exc:
            import traceback
            lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                     if f.filename == documentary_fiscal.__file__]
            print("Documentary verification blocked", area, type(exc).__name__, lines)
            blocked.append(area)
            continue
        supplement.extend(added)
        print("Documentary verified", area, json.dumps(result, sort_keys=True))
    field_source, markers = _field_source(store)
    trusted = os.environ.get("GITHUB_EVENT_NAME") == "push" and os.environ.get("GITHUB_REF") == "refs/heads/main"
    commit = (json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes()).get("head_commit") or {}) if trusted else {}
    message = commit.get("message", "")
    vicenza_input = None
    if "[vicenza-history]" in message:
        _bound_markers(message, "[vicenza-history]")
        if message.count("[") != 1 or message.count("]") != 1:
            raise SystemExit("Require the isolated Vicenza request")
        vicenza_input = []
    terni_input = None
    if "[terni-literals]" in message.split():
        _bound_markers(message, "[terni-literals]")
        if message.count("[") != 1 or message.count("]") != 1:
            raise SystemExit("Require the isolated Terni request")
        terni_input = []
    import fiscal_workbooks
    terni_grid = terni_input if terni_input is not None else []
    for area in fiscal_workbooks.READERS:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                options = dict(terni_input=terni_grid) if area == "terni" else {}
                if area == "vicenza" and vicenza_input is not None:
                    options = dict(vicenza_input=vicenza_input)
                added = fiscal_workbooks.replay(field_source, area, current, **options)
        except Exception as exc:
            import traceback
            lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                     if f.filename == fiscal_workbooks.__file__]
            print("Workbook held", area, type(exc).__name__, lines)
            continue
        supplement.extend(added)
        print("Workbook audited", area, len(added))
    rieti_trace = _rieti_trace(message) if trusted else None
    import fiscal_remaining
    for area in fiscal_remaining.AREAS:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                options = dict(trace=rieti_trace) if area == "rieti" and rieti_trace is not None else {}
                added = fiscal_remaining.replay(field_source, area, current, **options)
        except Exception as exc:
            import traceback
            lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                     if f.filename == fiscal_remaining.__file__]
            print("Series held", area, type(exc).__name__, lines)
            continue
        supplement.extend(added)
        print("Series audited", area, len(added))
    html_inputs = {} if trusted and "[html-cells]" in _readback_markers(message) else None
    import fiscal_final
    vibo_cells = {}
    for area in fiscal_final.AREAS:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                options = dict(html_inputs=html_inputs) if html_inputs is not None and area in {"como", "biella"} else {}
                if area == "vibo-valentia":
                    options = dict(vibo_cells=vibo_cells)
                added = fiscal_final.replay(field_source, area, current, **options)
        except Exception as exc:
            import traceback
            lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                     if f.filename == fiscal_final.__file__]
            print("Selected cohort held", area, type(exc).__name__, lines)
            continue
        supplement.extend(added)
        print("Selected cohort audited", area, len(added))
    import fiscal_receipt_details
    details, checked = fiscal_receipt_details.replay(store, current, supplement)
    supplement.extend(details)
    print("Receipt details", json.dumps(checked, sort_keys=True))
    blocked.extend(area for area, result in checked["outcomes"].items() if result.startswith("held_"))
    strict = "[fiscal-display]" in message or "[residue-map]" in message.split()
    checks, held = _fiscal_reviews(store, current, path, supplement, strict=strict)
    blocked.extend(held)
    import fiscal_documentary_series
    import fiscal_terni_literals
    # Project from the original replay before applying other measurements.
    # Keep the independent documentary comparison on the frozen supplement.
    fiscal_base = supplement
    terni_failure = False
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            fiscal_base = fiscal_terni_literals.national(store, current, supplement, terni_grid)
    except Exception as exc:
        import traceback
        lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                 if f.filename == fiscal_terni_literals.__file__]
        print("Terni whole cells held", type(exc).__name__, lines)
        terni_failure = True
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            measured = fiscal_documentary_series.national(store, current, fiscal_base, vibo_cells=vibo_cells)
    except Exception:
        measured = fiscal_workbooks.national_literals(supplement)
        blocked.append("documentary-series")
        print("Documentary series held")
    main(path, supplement=measured, incomplete=bool(blocked) or terni_failure, reviews=checks)
    if terni_failure and "[bound-sheets]" not in message.split():
        blocked.append("terni-whole")
    del measured
    if vicenza_input is not None:
        import fiscal_vicenza_history
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                history = fiscal_vicenza_history.replay(store, vicenza_input)
        except Exception:
            raise SystemExit("Vicenza history held") from None
        print("Vicenza history", json.dumps(history, sort_keys=True))
    if terni_input is not None:
        import fiscal_terni_literals
        try:
            if blocked:
                raise ValueError()
            (raw, grid), = terni_input
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                receipt = fiscal_terni_literals.retain(store, current, supplement, raw, grid)
        except (Exception, SystemExit):
            raise SystemExit("Terni fiscal literals held") from None
        print("Terni fiscal literals", json.dumps(receipt, sort_keys=True))
    if rieti_trace is not None:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                retained = fiscal_remaining.retain_rieti(store, rieti_trace, supplement)
        except Exception as exc:
            print("Rieti columns held", type(exc).__name__)
            blocked.append("rieti-columns")
        else:
            print("Rieti columns", json.dumps(retained, sort_keys=True))
        finally:
            rieti_trace.clear()
    blocked.extend(_field_checks(markers, field_source, store, path, current, supplement))
    if trusted:
        blocked.extend(_fiscal_diagnostics(message, store, path, current, supplement))
        try:
            blocked.extend(_residue_map(message, path, current, supplement, checks, blocked,
                                        store=store, html_inputs=html_inputs))
        finally:
            if html_inputs is not None:
                html_inputs.clear()
        if blocked and {"[terni-members]", "[dossier-sheets]", "[original-sheets]", "[bound-sheets]", "[sequence-sheets]", "[partial-sheets]", "[ragusa-sheets]", "[vibo-status]", "[vibo-sheets]", "[paired-requests]", "[terni-pair]", "[pdf-labels]", "[paired-pdfs]"}.intersection(message.split()):
            raise SystemExit("Incomplete national comparison before documentary recovery")
        blocked.extend(_selected_diagnostics(commit.get("message", ""), store, path,
                                             current, supplement, cagliari))
        if terni_failure and "[bound-sheets]" in message.split():
            blocked.append("terni-whole")
        if "[archive-locations]" in commit.get("message", ""):
            import fiscal_archived_positions
            try:
                report = fiscal_archived_positions.run(store, path)
            except Exception as exc:
                raise SystemExit(f"Archive position check failed ({type(exc).__name__})") from None
            print("Archive locations", json.dumps(report, sort_keys=True))
            if report["failed"]:
                blocked.append("archive-locations")
            try:
                index = Path(os.environ["RUNNER_TEMP"]) / "position-index.json"
                profile, combined, scopes = fiscal_archived_positions.offline(store, path, index.read_bytes())
            except Exception as exc:
                raise SystemExit(f"Offline position census failed ({type(exc).__name__})") from None
            print("Offline originals", json.dumps(profile, sort_keys=True))
            print("Combined position coverage", json.dumps(combined, sort_keys=True))
            print("Position backlog by scope", json.dumps(scopes, sort_keys=True))
            if profile["objects_requested"] != profile["objects_verified"]:
                blocked.append("offline-originals")
        if "[palermo-933]" in commit.get("message", ""):
            import palermo_national
            try:
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    review = palermo_national.run(store, path, supplement)
            except Exception as exc:
                import traceback
                lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                         if f.filename == palermo_national.__file__]
                raise SystemExit(f"Palermo verification failed ({type(exc).__name__}, lines {lines})") from None
            print("Palermo national comparison", json.dumps(review, sort_keys=True))
        if "[mt-review]" in commit.get("message", ""):
            import matera_review
            try:
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    review = matera_review.run(store, path, supplement)
            except Exception as exc:
                import traceback
                lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                         if f.filename == matera_review.__file__]
                raise SystemExit(f"Matera verification failed ({type(exc).__name__}, lines {lines})") from None
            print("Matera national comparison", json.dumps(review, sort_keys=True))
        if "[mt-history]" in commit.get("message", ""):
            import matera_timeline
            try:
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    review = matera_timeline.run(store, path, supplement)
            except Exception as exc:
                import traceback
                lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                         if f.filename == matera_timeline.__file__]
                raise SystemExit(f"Matera history failed ({type(exc).__name__}, lines {lines})") from None
            print("Matera intermediate comparison", json.dumps(review, sort_keys=True))
            if review["failed"]:
                blocked.append("matera-history")
    if blocked:
        raise SystemExit("Incomplete documentary checks: " + ", ".join(blocked))


if __name__ == "__main__":
    run(sys.argv[1])
