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


def replay(store, folder=Path("data/publication")):
    from white_list_archive.publishing import public_national_registry as registry
    trial = json.loads((folder / "archive_trials" / (STEM + ".json")).read_bytes())
    if presences.fingerprint(trial) != presences.SELECTION[STEM]:
        raise ValueError("Trial drift")
    current = json.loads(presences.exports(folder)["presenze.json"])
    selected = {s["source_key"]: s for s in current["series"] if s["authority_key"] == "brescia"}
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
        records.extend(rows)
    if set(reports) != set(SIZES) or len(records) != 3187:
        raise ValueError("Incomplete Brescia pair")
    digest = save_snapshot(store, dict(schema_version=1, trial=presences.SELECTION[STEM],
                                        records=records, publication_approved=False))
    return records, dict(series=reports, combined=measure(records), verified_sha256=digest)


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


def _fiscal_diagnostics(message, store, path, current, supplement):
    """Never use numeric display formats or similar glyphs to fill in digits."""
    held = []
    if "[fiscal-display]" in message:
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
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            cfg = StoreConfig.from_env()
            store = EvidenceStore(client_for(cfg), cfg)
            records, report = replay(store)
    except Exception as exc:
        # Keep exception messages and workbook values out of the runner log.
        import traceback
        frame = [f.lineno for f in traceback.extract_tb(exc.__traceback__) if f.filename == __file__]
        raise SystemExit(f"Brescia verification failed ({type(exc).__name__}, lines {frame})") from None
    print("Brescia verified", json.dumps(report, sort_keys=True))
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
    blocked = []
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
    import fiscal_workbooks
    for area in fiscal_workbooks.READERS:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                added = fiscal_workbooks.replay(store, area, current)
        except Exception as exc:
            import traceback
            lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                     if f.filename == fiscal_workbooks.__file__]
            print("Workbook held", area, type(exc).__name__, lines)
            continue
        supplement.extend(added)
        print("Workbook audited", area, len(added))
    import fiscal_remaining
    for area in fiscal_remaining.AREAS:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                added = fiscal_remaining.replay(store, area, current)
        except Exception as exc:
            import traceback
            lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                     if f.filename == fiscal_remaining.__file__]
            print("Series held", area, type(exc).__name__, lines)
            continue
        supplement.extend(added)
        print("Series audited", area, len(added))
    import fiscal_final
    for area in fiscal_final.AREAS:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                added = fiscal_final.replay(store, area, current)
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
    trusted = os.environ.get("GITHUB_EVENT_NAME") == "push" and os.environ.get("GITHUB_REF") == "refs/heads/main"
    commit = (json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes()).get("head_commit") or {}) if trusted else {}
    message = commit.get("message", "")
    checks, held = _fiscal_reviews(store, current, path, supplement, strict="[fiscal-display]" in message)
    blocked.extend(held)
    main(path, supplement=supplement, incomplete=bool(blocked), reviews=checks)
    if trusted:
        blocked.extend(_fiscal_diagnostics(message, store, path, current, supplement))
        blocked.extend(_selected_diagnostics(commit.get("message", ""), store, path,
                                             current, supplement, cagliari))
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
