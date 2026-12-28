"""Read back immutable paired originals. Only aggregate decisions leave the child."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import logging
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import check_external_tables as tables
from white_list_archive.storage.capture_catalogue import CaptureCatalogue
from white_list_archive.storage.catalogue_recovery import load_catalogued_capture
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for


SIZES = {"salerno": 136, "sondrio": 6, "varese": 24}
RECEIPT_SHA = "c08bf286646703f436faae9d5ad72710d09447565db46b3c67da53e034b32ee2"


def require(condition):
    if not condition:
        raise ValueError("depth check refused")


def receipts(key):
    raw = Path(__file__).with_name("depth_receipts.json").read_bytes()
    require(tables._hash(raw) == RECEIPT_SHA)
    proof = json.loads(raw)[key]
    require(len(proof) == len({cid for _, cid, _ in proof}) == SIZES[key])
    return proof


def restore(store, directory, entry):
    position, (source, cid, pin) = entry
    manifest, receipt = load_catalogued_capture(CaptureCatalogue(store), source_key=source, capture_id=cid)
    url = manifest["resource_url"]
    require(receipt["catalogue_record_sha256"] == pin and manifest["captured_at"][:10] == "2026-12-26"
            and manifest["resolved_url"] == url and 0 < manifest["byte_size"] <= tables.LIMIT)
    raw = store.read_verified(manifest)
    require(manifest["byte_size"] == len(raw) and manifest["sha256"] == tables._hash(raw))
    tables._save(directory / f"{position:03d}.bin", raw)
    return tables._hash(url.encode())


def verify_order(key, parts, urls):
    require(len(parts) == len(urls) == SIZES[key])
    offset = 0

    def get(url, pdf=False):
        nonlocal offset
        require(offset < len(parts) and tables._hash(url.encode()) == urls[offset])
        part = parts[offset]
        require(part.startswith(b"%PDF-") == pdf)
        offset += 1
        return part

    tables.survey(key, get)
    if key == "salerno":
        tables.survey(key, get)
    require(offset == len(parts))
    if key != "varese":
        require(parts[:offset // 2] == parts[offset // 2:])


def bundle(parts):
    return tables._hash("".join(map(tables._hash, parts)).encode("ascii"))


def replay(key, directory):
    parts = [tables._read(directory / f"{index:03d}.bin", tables.LIMIT) for index in range(SIZES[key])]
    verify_order(key, parts, json.loads(tables._read(directory / "urls.json", 16384)))
    if key == "salerno":
        import depth_salerno
        sectors, pages = parts[55:65], parts[2:55]
        audit = {}
        from white_list_archive.publishing import companies
        positions, diagnostics = [], {}
        history = {}
        result = depth_salerno.review(sectors, pages, audit=audit, positions=positions, diagnostics=diagnostics, spacing=True, history=history, contextual=True)
        tables._save(directory / "tables.json", json.dumps(history, ensure_ascii=False).encode())
        for role in ("listed", "applicant"):
            require(diagnostics.get(role + "_ready", 0) + diagnostics.get(role + "_review", 0) == result[role])
        for prefix, total in (("first_", "request_invalid_first"), ("status_", "request_status")):
            require(sum(v for k, v in diagnostics.items() if k.startswith(prefix)) == audit.get(total, 0))
        require(sum(v for k, v in diagnostics.items() if k.startswith("hold_")) ==
                sum(diagnostics.get(role + "_review", 0) for role in ("listed", "applicant")))
        require(sum(v for k, v in diagnostics.items() if k.startswith("hint_")) ==
                diagnostics.get("status_other", 0) ==
                diagnostics.get("update_present", 0) + diagnostics.get("update_empty", 0))
        result.update(diagnostics)
        body = companies.encode(sorted(positions, key=companies.encode))
        result.update(projection_bytes=len(body), projection_sha256=tables._hash(body))
        result.update(audit)
        result.update(listed_sha256=bundle(sectors), applicant_sha256=bundle(pages))
    elif key == "sondrio":
        import depth_sondrio
        result = depth_sondrio.review(parts[1:3], parts[4:6])
        result.update(listed_sha256=tables._hash(parts[2]), applicant_sha256=tables._hash(parts[1]))
    else:
        import review_varese
        import depth_varese
        for index in (1, 13):
            review_varese.check_index(parts[index])
        result = depth_varese.review(parts[2:12], parts[14:24])
        result["listed_sha256"] = result.pop("sha256")
    return safe(key, result)


def safe(key, result):
    report = {}
    for role in (["listed"] if key == "varese" else ["listed", "applicant"]):
        rows, count, digest = (result[k] for k in (role + "_rows", role, role + "_sha256"))
        require(type(rows) is type(count) is int and 10 <= count <= rows <= 10000
                and re.fullmatch("[a-f0-9]{64}", digest))
        report.update({role: count, role + "_rows": rows, role + "_sha256": digest})
    for k in ("accepted_rows", "repeated_rows", "excluded_rows", "listed_agree_rows",
              "listed_excluded_rows", "listed_repetitions", "section_i", "applicant_excluded_rows"):
        if k in result:
            require(type(result[k]) is int and 0 <= result[k] <= 10000)
            report[k] = result[k]
    if key == 'salerno':
        if "projection_sha256" in result:
            require(re.fullmatch("[a-f0-9]{64}", result["projection_sha256"]))
            require(type(result["projection_bytes"]) is int and 0 < result["projection_bytes"] <= 2_000_000)
            report.update(projection_sha256=result["projection_sha256"], projection_bytes=result["projection_bytes"])
            for name in ("listed_ready", "listed_review", "applicant_ready", "applicant_review",
                         "first_name_or_seat", "first_key_shape", "first_check_digit", "first_date",
                         "first_activity", "status_blank", "status_expiry_differs", "status_other",
                         "hold_code", "hold_contact_or_digits", "hold_leading_sign", "hold_spacing", "hold_control",
                         "hold_mixed_marker", "hold_via", "hold_typography", "hold_alphabet", "hold_other",
                         "hint_update", "hint_renewal", "hint_deadline", "hint_suspension", "hint_removal",
                         "hint_negative", "hint_review", "hint_registration", "hint_unclassified",
                         "update_present", "update_empty", "marker_identifier", "marker_contact",
                         "marker_address", "marker_other"):
                n = result.get(name, 0)
                require(type(n) is int and 0 <= n <= result["applicant_rows"])
                report[name] = n
        for prefix in ('sector_', 'request_'):
            for cause in ('invalid_first', 'ambiguous', 'status_only', 'sector_conflict',
                          'identity', 'status', 'update', 'dates', 'chronology', 'unmatched',
                          'documented', 'historical'):
                name = prefix + cause
                if name in result:
                    require(type(result[name]) is int and 0 <= result[name] <= 10000)
                    report[name] = result[name]
    return report


def run(key, directory, stage):
    proof = receipts(key)
    config = StoreConfig.from_env()
    store = EvidenceStore(client_for(config), config)
    with ThreadPoolExecutor(max_workers=4) as pool:
        urls = list(pool.map(lambda item: restore(store, directory, item), enumerate(proof)))
    tables._save(directory / "urls.json", json.dumps(urls).encode())
    stage["step"] = "offline"
    child = subprocess.run([sys.executable, __file__, key, str(directory)], env={"PYTHONUTF8": "1"},
                           capture_output=True, timeout=800, check=True)
    report = safe(key, json.loads(child.stdout))
    if key == "salerno":
        from observation_history import encoded, retain
        from documentary_six import replay
        screening = {}
        report["six_sources"] = replay(store, screening=screening)
        vercelli = screening.pop("vercelli_research", None)
        if "unverified" not in report["six_sources"]["vercelli"]:
            require(vercelli and vercelli["size"] > 0 and vercelli["alphanumeric"] == 0)
            require(all(vercelli[k] == 85 for k in ("rows", "source_cells", "numeric", "distinct_numeric", "passed")))
            report["vercelli_research"] = vercelli
        verbano = screening.pop("verbano-cusio-ossola_research", None)
        if "unverified" not in report["six_sources"]["verbano-cusio-ossola"]:
            require(verbano and verbano["size"] > 0 and verbano["alphanumeric"] == 0)
            require(all(verbano[k] == 73 for k in ("rows", "source_cells", "numeric", "distinct_numeric", "passed")))
            report["verbano_research"] = verbano
        isernia = screening.pop("isernia_research", None)
        if "unverified" not in report["six_sources"]["isernia"]:
            require(isernia and isernia["rows"] == 42 and isernia["size"] > 0)
            require(isernia["passed"] <= isernia["numeric"] <= isernia["source_cells"] <= 42)
            require(isernia["alphanumeric"] <= isernia["source_cells"])
            report["isernia_research"] = isernia
        trieste = screening.pop("trieste_research", None)
        if "unverified" not in report["six_sources"]["trieste"]:
            require(trieste and trieste["size"] > 0 and trieste["alphanumeric"] == 0)
            require(all(trieste[k] == 39 for k in ("rows", "source_cells", "numeric", "distinct_numeric", "passed")))
            report["trieste_research"] = trieste
        siena = screening.pop("siena_research", None)
        if "unverified" not in report["six_sources"]["siena"]:
            require(siena and siena["rows"] == 14 and siena["size"] > 0)
            report["siena_research"] = siena
        check_la_spezia(report["six_sources"])
        if "unverified" not in report["six_sources"]["la-spezia"]:
            # Only aggregate causes and a private readback receipt may leave the audit.
            research = screening.pop("research")
            require(research["rows"] == 13 and research["size"] > 0)
            require(research["passed"] + research["failed"] == research["numeric"] <= research["rows"])
            report["la_spezia_research"] = research
            report["la_spezia_field_screen"] = screening
        from avellino_bands import survey
        report["avellino_columns"] = survey(store)
        try:
            from avellino_bands import verify_anchors
            layout = verify_anchors(store)
            require(set(layout["anchors"]).isdisjoint(layout["holds"]))
            require(set(layout["anchors"]) | set(layout["holds"]) == {19, 80, 87, 150, 183})
            report["avellino_alignment"] = layout
        except Exception:
            report["avellino_alignment"] = "unverified"
        history = json.loads(tables._read(directory / "tables.json", tables.LIMIT))
        for field, role in (("sectors", "listed"), ("applications", "applicant")):
            require(sum(map(len, history[field])) == report[role + "_rows"])
        report["history_digest"] = retain(store, "source", encoded(dict(
            authority=key, observed_on="2026-12-26", receipts=proof, tables=history)))
        try:
            from small_editions import replacements
            report["small_editions_v3"] = replacements(store)
        except Exception:
            report["small_editions_v3"] = {"unverified": True}
        try:
            from cagliari_last import run as confirm_cagliari
            result = confirm_cagliari(store)
            if "digest" in result:
                require(set(result) == {"digest", "size", "proof", "result", "spelling_digest"})
                require(result["result"] in {"verified", "punctuation", "brand_tokens", "held_name"})
                require(3303 < result["size"] < 5000)
                for field in ("digest", "proof", "spelling_digest"):
                    require(bool(re.fullmatch("[0-9a-f]{64}", result[field])))
            else:
                require(set(result) == {"result"} and result["result"] in {
                    "different_edition", "no_unique_code", "ambiguous", "edition",
                    "identity", "listing_date", "status"})
            report["cagliari_residual"] = result
        except Exception:
            report["cagliari_residual"] = {"result":"unverified"}
    return dict(authority=key, archive_readback_verified=True, files=len(proof), observed_on="2026-12-26",
                reference_date=None, approved=False, publications=0, **report)


def check_la_spezia(outcomes):
    """Match the private readback in run 52171273801, job 161326712769."""
    receipt = outcomes.get("la-spezia")
    if isinstance(receipt, dict) and "unverified" in receipt:
        return
    expected = dict(digest="31a579a5bdf209b4e6cb3790339eae6e5d0c183fb0c0709acf31325fe754ad42",
                    rows=13, names=13, size=4125)
    if receipt != expected or any(type(receipt[k]) is not int for k in ("rows", "names", "size")):
        outcomes["la-spezia"] = {"unverified": "projection_receipt"}


def main(args):
    key = args[0]
    require(key in SIZES)
    stage = {"step": "catalogue"}
    logging.disable(logging.CRITICAL)
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            if len(args) == 2:
                result = replay(key, Path(args[1]))
            else:
                with tempfile.TemporaryDirectory() as root:
                    result = run(key, Path(root), stage)
    except Exception:
        print(json.dumps({"authority": key, "status": "blocked", **stage}))
        return 1
    if key == "salerno" and len(args) == 1:
        check_la_spezia(result.setdefault("six_sources", {}))
    print(json.dumps(result, sort_keys=True))
    if "six_sources" in result:
        from documentary_six import SOURCES
        outcomes = result["six_sources"]
        if set(outcomes) != set(SOURCES) or any("unverified" in r for r in outcomes.values()):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
