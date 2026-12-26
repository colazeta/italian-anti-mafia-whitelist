"""Preserve Salerno's bounded, official-linked multipart collection privately.

Two independent direct acquisitions, separate discovery and series receipts,
immutable archive readback and offline replay. No row, edition or release approval.
"""
import contextlib
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
import logging
from pathlib import Path
import tempfile
from unittest.mock import patch

import check_external_tables as tables
from white_list_archive.acquisition.archive_first import archive_payload
from white_list_archive.persistence.source_series_registration import reviewed_source_series_context
from white_list_archive.storage.capture_catalogue import CaptureCatalogue
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for


AUTHORITY = "salerno"
DISCOVERY = "salerno-robot-discovery"
KEYS = {"applicant": "salerno-applicants", "listed": "salerno-listed-by-sector"}
ROOT = Path(__file__).resolve().parents[1]
LANDING = tables.LANDING.format(AUTHORITY)
FIRST = tables.SA + "elencorichiedenti.php"
INDEX = tables.SA + "elencosettori.php"
PAGES = {FIRST, *(FIRST + f"?action=getfirms&page={i}" for i in range(2, 61))}
SECTORS = {tables.SA + f"elencoditteiscritte.php?action=getfirms&settore={i}"
           for i in range(3, 13)}


def role(url):
    if url in (LANDING, INDEX):
        return "discovery"
    if url in PAGES:
        return "applicant"
    if url in SECTORS:
        return "listed"
    raise ValueError("unreviewed locator")


def preflight():
    for population, key in KEYS.items():
        context = reviewed_source_series_context(
            key,
            authority_csv=ROOT / "data/source_registry/territorial_authorities.csv",
            series_csv=ROOT / "data/source_registry/source_series_inventory.csv",
        )
        if (context.authority_key, context.regime_code, context.population_types) != (
                AUTHORITY, "WL-REGIME-L190-2012", (population,)):
            raise ValueError("series boundary changed")


def safe_member(pass_name, position, population, result):
    m = result.manifest
    return {
        "pass": pass_name, "position": position, "role": population,
        "source_key": m["source_key"], "capture_id": m["capture_id"],
        "sha256": m["sha256"], "bytes": m["byte_size"],
        "captured_at": m["captured_at"],
        "url_sha256": sha256(m["resource_url"].encode()).hexdigest(),
        "catalogue_sha256": result.catalogue_receipt["catalogue_record_sha256"],
    }


def acquire_pass(store, root, pass_name, ledger, verified_discovery=()):
    if pass_name not in ("discovery", "series"):
        raise ValueError("invalid pass")
    if pass_name == "series" and not verified_discovery:
        raise ValueError("missing verified discovery")
    download = tables._download
    captures = []

    def preserve(url, pdf):
        population = role(url)
        if pdf or len(captures) >= 75:
            raise ValueError("capture boundary")
        raw = download(url, pdf)
        # Keep the byte and request budgets before any archive write. The
        # shared survey also enforces its original limits and role links.
        if not 0 < len(raw) <= tables.LIMIT:
            raise ValueError("capture size")
        if sum(x.manifest["byte_size"] for x in captures) + len(raw) > 128 * 1024 * 1024:
            raise ValueError("batch size")
        # Only bind a second, independently downloaded response to a reviewed
        # series when it exactly matches the corresponding previously verified
        # discovery member. A changed response is preserved as discovery only.
        source_key = DISCOVERY
        pos = len(captures)
        if pass_name == "series" and population in KEYS and pos < len(verified_discovery):
            prior = verified_discovery[pos]
            expected = (pos, population, sha256(url.encode()).hexdigest(),
                        sha256(raw).hexdigest(), len(raw))
            observed = tuple(prior[k] for k in ("position", "role", "url_sha256", "sha256", "bytes"))
            if expected == observed and prior["source_key"] == DISCOVERY:
                source_key = KEYS[population]
        archived = archive_payload(
            data=raw, source_key=source_key, resource_url=url,
            reference_date=None, content_type="text/html", store=store,
            work_dir=root / "staging", captured_at=datetime.now(timezone.utc),
            resolved_url=url, http_status=200, origin_type="official_current",
            authority_rank_code="primary_official", resource_type_code="html",
        )
        if (archived.manifest["sha256"], archived.manifest["byte_size"]) != (
                sha256(raw).hexdigest(), len(raw)):
            raise ValueError("capture identity")
        ledger.append(safe_member(pass_name, len(captures), population, archived))
        captures.append(archived)
        return raw

    folder = root / pass_name
    with patch.object(tables, "_download", preserve):
        direct = tables._run(AUTHORITY, folder, None)
    if direct["files"] != len(captures):
        raise ValueError("incomplete acquisition")

    # Reconstruct a fresh offline replay from the actual protected archive,
    # including the independent capture catalogue receipt for every member.
    replay = root / (pass_name + "-replay")
    replay.mkdir(mode=0o700)
    for position, item in enumerate(captures):
        CaptureCatalogue(store).verify_receipt(item.manifest, item.catalogue_receipt)
        raw = store.read_verified(item.manifest)
        original = tables._read(folder / f"{position:03d}.bin", tables.LIMIT)
        if raw != original:
            raise ValueError("official versus archive mismatch")
        tables._save(replay / f"{position:03d}.bin", raw)
    tables._save(replay / "manifest.json", tables._read(folder / "manifest.json", 65536))
    with patch.object(tables, "_download", side_effect=ValueError("offline replay")):
        reread = tables._run(AUTHORITY, replay, direct["receipt"])
    if direct != reread:
        raise ValueError("offline comparison")
    return direct, [safe_member(pass_name, i, role(x.manifest["resource_url"]), x)
                    for i, x in enumerate(captures)]


def compare_versions(first, second):
    # Ordered, role-aware member identity. Even an HTML wrapper change
    # remains a distinct byte version, never an inferred new edition.
    def key(row):
        return row["position"], row["role"], row["url_sha256"]
    if [key(x) for x in first] != [key(x) for x in second]:
        return {"same_layout": False, "matching_bytes": False, "different_members": None}
    differences = sum((x["sha256"], x["bytes"]) != (y["sha256"], y["bytes"])
                      for x, y in zip(first, second, strict=True))
    return {"same_layout": True, "matching_bytes": differences == 0,
            "different_members": differences}


def preserve(store, root, ledger):
    preflight()
    first, a = acquire_pass(store, root, "discovery", ledger)
    second, b = acquire_pass(store, root, "series", ledger, a)
    if len({x["capture_id"] for x in a + b}) != len(a) + len(b):
        raise ValueError("non-independent capture identities")
    report = compare_versions(a, b)
    paired = sum(x["source_key"] == KEYS.get(x["role"]) for x in b)
    required = sum(x["role"] in KEYS for x in b)
    complete_role_pairs = report["matching_bytes"] and paired == required
    return {
        "authority": AUTHORITY, "status": "archive_readback_verified",
        "complete_collections": 2, "archive_readback_verified": True,
        "paired_role_members": paired, "required_role_members": required,
        "complete_role_pairs": complete_role_pairs,
        "discovery_files": first["files"], "series_files": second["files"],
        "applicant_pages": second["applicant_pages"], "sectors": second["sectors"],
        "reference_date": None, "approved": False, "publications": 0,
        **report,
    }


def main():
    logging.disable(logging.CRITICAL)
    ledger = []
    failed = False
    try:
        # Never pass provider exceptions, HTML or reader output to the job log.
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            config = StoreConfig.from_env()
            store = EvidenceStore(client_for(config), config)
            with tempfile.TemporaryDirectory(prefix="wl-salerno-") as folder:
                report = preserve(store, Path(folder), ledger)
    except Exception:
        failed = True
        report = {"authority": AUTHORITY, "status": "incomplete_or_unverified",
                  "archive_readback_verified": False, "approved": False, "publications": 0}
    # These are capture metadata only; no source URLs or row/individual values.
    raw = json.dumps(ledger, sort_keys=True, separators=(",", ":")).encode()
    report["durable_capture_receipts"] = len(ledger)
    report["receipt_set_sha256"] = sha256(raw).hexdigest()
    for member in ledger:
        print(json.dumps({"salerno_capture": member}, sort_keys=True), flush=True)
    print(json.dumps(report, sort_keys=True), flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
