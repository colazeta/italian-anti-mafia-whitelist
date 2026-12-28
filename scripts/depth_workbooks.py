"""Read back the exact originals for joint, separate and multi-section documents, with no public output rows."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
import logging
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from white_list_archive.publishing.observations import OBSERVATIONS
from white_list_archive.storage.capture_catalogue import CaptureCatalogue
from white_list_archive.storage.catalogue_recovery import load_catalogued_capture
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for


PAIRS = {
    "nuoro": (("nuoro-robot-discovery", "8ea9b00d-bbd1-4f2d-a001-0350a5fc4268"),
              ("nuoro-robot-discovery", "6db9d56e-2a84-4d5e-b9b9-c98e339f305b")),
    "rovigo": (("rovigo-robot-discovery", "412c97a1-1fc9-44b5-b79f-e79100bd10b5"),
               ("rovigo-robot-discovery", "ba1009cd-0154-454c-b5c1-824a06fada91")),
    "rieti-26": (("rieti-robot-discovery", "2fd08b86-cd06-4993-9ad8-bcaeba08e461"),
                 ("rieti-robot-discovery", "c12bad31-4126-4618-b849-d31f86125e22"),
                 ("rieti-robot-discovery", "f7bdb919-4b96-4c39-bdc4-806e2c0759de")),
    "monza-e-della-brianza": (("monza-e-della-brianza-robot-discovery", "a480373a-b6e7-41db-b8e3-540b00c2e202"),),
    "la-spezia": (("la-spezia-robot-discovery", "a96b6816-b35b-44ec-9c4a-abe3759e4547"),
                  ("la-spezia-robot-discovery", "ab7d2385-eb80-423a-8f97-f3201084328a")),
    "rieti": (("rieti-robot-discovery", "f989d348-df13-4f7d-b7ad-3794ca634cb9"),
              ("rieti-robot-discovery", "f7bdb919-4b96-4c39-bdc4-806e2c0759de")),
    "siena": (("siena-robot-discovery", "64756382-aab4-48d7-b729-777513f0448b"),
              ("siena-robot-discovery", "e38658a4-e3b9-4421-b43c-88ca4c97876a")),
    "trieste": tuple(("trieste-robot-discovery", cid) for cid in (
        "c0c510dd-f3bb-41cf-b03d-233a75a5f935",
        "11233027-da68-41ab-83a4-4da4d8967d8b",
        "3a9fa876-6a70-4e79-9771-02f813eac5d0",
        "6b2cf02e-17bb-422b-a403-b75e3f0fbe00",
        "a0c51c22-9020-4414-8c4c-1231a5d8c44b",
        "9475a873-b037-43fb-b92e-2916432363c0",
        "f3438454-72ba-478c-9960-45ca0d2c889c",
        "00eb3f15-901d-44e8-afc9-a78d3f5de368",
        "5a714b08-3100-4c7f-855c-6cc4eefe98fd",
        "cb39db21-fe75-431f-b821-d87bbf11e6a5",
    )),
    "ragusa": tuple(("ragusa-robot-discovery", cid) for cid in (
        "19eba952-ad2b-4ce0-b504-c52a04767fbb",  # i
        "34dba60e-faa8-402d-a816-f1d479414ef8",  # ii
        "3ec84fec-3a14-4156-89f3-f661b0a3351a",  # iii
        "62e1a358-ab85-47df-8c2f-93e1cd0cc603",  # iv
        "b6bf96bd-f0e9-47cd-95c6-eaa7b8ae1bd0",  # v
        "75b9a133-305e-4594-ae29-afdcabdbb0bf",  # vi
        "4e05063d-f7a1-47f9-b53f-96a1b22a5043",  # vii
        "6c625845-8ee8-4e14-8a2d-a4f8e7883813",  # viii
        "ad7fbd9c-042b-4fd5-8647-ecda95b58a44",  # ix
        "07b901e7-a47f-4949-9a1b-4df3ea1c6bce",  # x
        "a3143cc5-7d07-4200-bfc3-55bdac2d74a0",  # applicant
    )),
    "latina": (("latina-robot-discovery", "b2bba382-3921-4461-b839-8f301e2e07c7"),
               ("latina-robot-discovery", "300ddc52-b8ca-42a4-95d9-469263816d9c")),
    "novara": (("novara-robot-discovery", "00dd193f-56ec-4929-a395-884974ad5362"),
               ("novara-robot-discovery", "e21f952a-1a25-4a74-930a-2fdc701e671e")),
    "mantova": (("mantova-robot-discovery", "f3d207ed-d658-42fc-92d5-867704c4c37c"),),
    "terni": (("terni-robot-discovery", "1932dcf5-f04f-4502-aba1-d5df34379480"),),
    "vicenza": (("vicenza-listed", "728ad71f-dfe7-4078-bff6-c6cf85e23291"), ("vicenza-applicants", "f0040a4b-73f4-48e0-9da5-71da54b0c6f2")),
    "vicenza-28": (("vicenza-listed", "1cb45b23-c224-4dc8-a35f-a111be542bb9"),
                   ("vicenza-applicants", "ae5ea48e-8102-461c-833b-e6c9781d4532")),
}
METRICS = set(("listed applicant applicant_strict listed_rows applicant_rows review_distinct extra_listing_candidates "
               "text_listing_rows formula_rows layout_issues no_review no_note complete_dates exact_code "
               "valid_code unique_code named formulas sections listed_excluded_rows listed_agree_rows listed_repetitions "
               "legacy_listed legacy_headers column_headers name_headers seat_headers code_headers start_headers expiry_headers "
               "combined_rows unassigned_rows header_sections aligned_geometry applicant_agree_rows").split())
METRICS.update(("legacy_overlap legacy_retained active_sections pages dated_listing_rows renewal_rows held_rows "
                "doc_header_rows doc_native_columns doc_other_columns doc_other_rows doc_layout_equal doc_roles "
                "doc_date_headers doc_name_headers doc_address_headers doc_id_headers doc_dated_rows doc_complete_rows "
                "doc_unclassified_rows doc_duplicate_rows doc_overlap_rows doc_reader_ready doc_body_rows").split())
METRICS.update(("prior_listed prior_retained alternate_headers header_rows geometry_rejected reader_rejected "
                "pixels_rejected secondary_headers update_headers doc_status_headers doc_note_distinct "
                "doc_note_first doc_note_start doc_note_pending doc_note_unknown doc_note_blocked doc_code11 "
                "doc_code16 doc_code_partial doc_code_mixed doc_code_invalid doc_code_blank doc_id_cf doc_id_vat").split())
METRICS.update(("formula_identity formula_status formula_listing_date formula_expiry_date formula_other formula_empty "
                "formula_date formula_number formula_text formula_error formula_unsupported applicant_formulas "
                "formula_excluded_rows accepted_formula_rows numeric_code").split())
PAGE_COUNTS = set(("parsers_agree visible_text_equal h1_equal links_equal links_before links_after "
                   "expected_pdf_before expected_pdf_after pdf_targets_before pdf_targets_after "
                   "applicant_hints_before applicant_hints_after applicant_links_before applicant_links_after").split())
METRICS.update(role + "_" + reason for role in ("listed", "applicant")
               for reason in ("collision", "repeated", "status", "sector", "date", "identifier",
                              "unusable", "secondary", "overlap"))


def require(ok):
    if not ok:
        raise ValueError("workbook check refused")


def pins(key):
    if key == "nuoro":
        from depth_nuoro import PINS
        return list(PINS)
    if key == "rovigo":
        from white_list_archive.acquisition.rovigo_intake import _DEC21_PINS
        digest, size = _DEC21_PINS["applicant"]
        return [OBSERVATIONS[key], dict(
            url="https://prefettura.interno.gov.it/sites/default/files/0/2026-12/elenco-ditte-richiedenti-iscrizione-wl_1.doc",
            sha256=digest, byte_size=size)]
    if key == "rieti-26":
        from depth_rieti import PINS_26
        base = "https://prefettura.interno.gov.it/sites/default/files/7/2026-12/"
        return [dict(url=base + name, sha256=PINS_26[role][0], byte_size=PINS_26[role][1])
                for role, name in (("listed", "iscritti-new_0.xlsx"), ("applicant", "richiedenti-iscrizione-new_1.xlsx"))
                ] + [OBSERVATIONS["rieti"]]
    if key == "la-spezia":
        from depth_la_spezia import PIN
        return [PIN, OBSERVATIONS[key]]
    if key == "trieste":
        from depth_trieste import PINS
        return list(PINS)
    if key == "rieti":
        from depth_rieti import PINS
        digest, size = PINS["listed"]
        return [dict(url="https://prefettura.interno.gov.it/sites/default/files/7/2026-12/iscritti-new.xlsx",
                     sha256=digest, byte_size=size), OBSERVATIONS[key]]
    if key == "siena":
        from white_list_archive.acquisition.siena_presence_audit import PINS
        return [dict(url=PINS[r][0], sha256=PINS[r][1], byte_size=PINS[r][2]) for r in ("listed", "applicant")]
    if key == "ragusa":
        from white_list_archive.acquisition.ragusa_archive_preflight import PINS, _FILES
        require([s for s, *_ in PINS] == ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "applicant"])
        return [dict(sha256=digest, byte_size=size, url=_FILES + name) for _, name, digest, size in PINS]
    if key == "vicenza-28":
        from depth_vicenza import PINS_28
        base = "https://prefettura.interno.gov.it/sites/default/files/85/2026-12/"
        return [dict(url=base + name, sha256=PINS_28[role][0], byte_size=PINS_28[role][1])
                for role, name in (("listed", "antimafia-white_list-imprese_iscritte_4.xlsx"),
                                   ("applicant", "antimafia-white-list-imprese-richiedenti_6.xlsx"))]
    if key == "vicenza":
        # PAIRS and the private depth reader replay the reviewed 18 December
        # originals, not the current ingestion bindings. Preserve those inputs
        # when the Prefecture publishes newer workbooks.
        from depth_vicenza import PINS
        url = "https://prefettura.interno.gov.it/sites/default/files/85/2026-12/"
        digest, size = PINS["listed"]
        applicant = OBSERVATIONS[key]
        require((applicant["sha256"], applicant["byte_size"]) == PINS["applicant"])
        return [dict(url=url + "antimafia-white_list-imprese_iscritte_3.xlsx",
                     sha256=digest, byte_size=size), applicant]
    if key == "latina":
        source = Path(__file__).parents[1] / "data/source_registry/reviewed_capture_bindings.json"
        pair = [r for r in json.loads(source.read_bytes())["bindings"] if r["authority_key"] == key]
        require([r["population_scope"] for r in pair] == ["listed", "applicant"])
        return pair
    if key == "novara":
        listed = dict(
            sha256="db8376d3a4fc4994e77f1f6261b482753eba7d2325b66513df6b04e0cd09c6e4", byte_size=37064,
            url="https://prefettura.interno.gov.it/sites/default/files/0/2026-12/imprese-iscritte-white-list.xlsx")
        return [listed, OBSERVATIONS[key]]
    return [OBSERVATIONS[key]]


def checked(raw, expected):
    require(len(raw) == expected["byte_size"] and sha256(raw).hexdigest() == expected["sha256"])
    return raw


def validate(metrics, key=None):
    if key == "nuoro":
        require(set(metrics) == PAGE_COUNTS)
        require(all(type(v) is int and 0 <= v <= 10000 for v in metrics.values()))
        return metrics
    report = {k: v for k, v in metrics.items() if k in METRICS}
    require(all(type(v) is int and 0 <= v <= 10000 for v in report.values()))
    require({"listed", "listed_rows", "applicant_rows"} <= report.keys())
    return report


def analyze(key, folder):
    docs = [checked((folder / f"{i}.bin").read_bytes(), pin) for i, pin in enumerate(pins(key))]
    if key == "vicenza-28":
        import depth_vicenza
        return dict(counts=validate(depth_vicenza.profile_28(*docs)), candidate=False)
    if key == "nuoro":
        import depth_nuoro
        return dict(counts=validate(depth_nuoro.diagnostics(*docs), key), candidate=False)
    if key == "rieti-26":
        import depth_rieti
        return dict(counts=validate(depth_rieti.diagnostics_26(*docs)), candidate=False)
    if key == "terni":
        import depth_terni
        return dict(counts=validate(depth_terni.diagnostics(*docs)), candidate=False)
    if key == "rovigo":
        import depth_rovigo as reader
        values = reader.diagnostics(*docs)
    elif key == "monza-e-della-brianza":
        import depth_monza as reader
        values = reader.diagnostics(*docs)
    elif key == "la-spezia":
        import depth_la_spezia as reader
        values = reader.diagnostics(*docs)
    elif key == "siena":
        import depth_siena as reader
        values = reader.diagnostics(*docs)
    elif key == "rieti":
        import depth_rieti as reader
        values = reader.diagnostics(*docs)
    elif key == "trieste":
        import depth_trieste as reader
        values = reader.diagnostics(*docs)
    elif key == "mantova":
        import depth_mantova as reader
        values = reader.diagnostics(*docs)
    elif key == "latina":
        import depth_latina as reader
        values = reader.diagnostics(*docs)
    elif key == "novara":
        import depth_novara as reader
        values = reader.diagnostics(*docs)
    elif key == "ragusa":
        import depth_ragusa as reader
        values = reader.diagnostics(*docs)
    else:
        import depth_vicenza as reader
        values = reader.profile(*docs)
    report = validate(values)
    try:
        decision = (reader.review_metrics(report) if key in {"monza-e-della-brianza", "la-spezia"}
                    else reader.review(*docs))
    except ValueError:
        return dict(counts=report, candidate=False)
    require(all(report[k] == decision[k] for k in ("listed", "applicant", "listed_rows", "applicant_rows")))
    return dict(counts=report, candidate=True)


def process(key, folder, progress):
    config = StoreConfig.from_env()
    store = EvidenceStore(client_for(config), config)
    evidence = []
    for i, ((source, cid), pin) in enumerate(zip(PAIRS[key], pins(key), strict=True)):
        progress["index"] = i
        manifest, receipt = load_catalogued_capture(CaptureCatalogue(store), source_key=source, capture_id=cid)
        require(manifest["resource_url"] == pin["url"] and manifest["sha256"] == pin["sha256"]
                and manifest["byte_size"] == pin["byte_size"])
        if key in {"nuoro", "rovigo", "rieti-26", "la-spezia", "trieste", "siena", "monza-e-della-brianza", "rieti"}:
            day = "2026-12-21" if key == "rieti" or (key == "rieti-26" and i == 2) else "2026-12-26"
            require(manifest["captured_at"][:10] == day and manifest["resolved_url"] == pin["url"])
        if key == "ragusa":
            require(manifest["captured_at"][:10] == "2026-12-26" and manifest["resolved_url"] == pin["url"])
        if key == "vicenza-28":
            require(manifest["captured_at"][:10] == "2026-12-28" and manifest["resolved_url"] == pin["url"])
        raw = checked(store.read_verified(manifest), pin)
        with (folder / f"{i}.bin").open("xb") as target:
            target.write(raw)
        evidence.append(dict(sha256=pin["sha256"], captured_at=manifest["captured_at"],
                             catalogue_sha256=receipt["catalogue_record_sha256"]))
    progress["stage"] = "offline"
    child = subprocess.run([sys.executable, __file__, key, str(folder)], env={"PYTHONUTF8": "1"},
                           capture_output=True, timeout=300, check=True)
    metrics = json.loads(child.stdout)
    if "refused" in metrics:
        require(type(metrics["refused"]) is int and 0 <= metrics["refused"] <= 20)
        return dict(authority=key, refused=metrics["refused"], candidate=False, approved=False)
    return dict(authority=key, evidence=evidence, counts=validate(metrics["counts"], key),
                candidate=key not in {"nuoro", "rieti-26", "vicenza-28"} and metrics["candidate"] is True, approved=False, publications=0)


def main(args):
    key = args[0]
    require(key in PAIRS)
    progress = {"stage": "catalogue"}
    logging.disable(logging.CRITICAL)
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            if len(args) == 2:
                try:
                    result = analyze(key, Path(args[1]))
                except ValueError as exc:
                    code = re.fullmatch(r"Vicenza check ([0-9]{1,2})", str(exc))
                    result = {"refused": int(code[1]) if code else 20}
            else:
                with tempfile.TemporaryDirectory() as root:
                    result = process(key, Path(root), progress)
    except Exception:
        print(json.dumps({"authority": key, "status": "blocked", **progress}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return int(len(args) == 1 and "refused" in result)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
