"""Private, bounded review of three groups. No publication or source approval."""
import argparse
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
import io
import json
import logging
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from unittest.mock import patch

import check_external_tables as tables
from white_list_archive.acquisition.archive_first import archive_payload
from white_list_archive.storage.capture_catalogue import CaptureCatalogue
from white_list_archive.storage.catalogue_recovery import load_catalogued_capture
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for


# The two Salerno captures were already preserved independently by #722.
# Bind position 55 of each pass to the first section, not all ten sectors.
SALERNO = (
    ("salerno-robot-discovery", "3d1516da-9b4a-4f82-b793-7175e0598735",
     "6d55592e1f02960b58e92cfd8cb716e2d850bb035dd8e5611f70cc0a6b307c62"),
    ("salerno-listed-by-sector", "21b3c39a-67f1-4587-a61f-3d2548e61827",
     "f327573071eb371671e1c94d8978eb53fb3fe8660741c78dfe78afdd1f903da4"),
)
SA_URL = tables.SA + "elencoditteiscritte.php?action=getfirms&settore=3"
SA_SHA = "000b4155ad1c636c997e870a0e9c339f41964ffc1c47468467db16eabef695b1"
POSITIONS = {"salerno": (0, 1), "sondrio": (1, 4), "varese": (2, 14)}
SO_VIEWS = (
    "ac2324a8b7fe04f57ae8db46e48c558e54760490e6cc79cbf55e2337f8b38a76",
    "4310aeda87eccb80175be244a7c4fb211514a3469b5932fa4fda91bec8c13195",
)


def require(ok):
    if not ok:
        raise ValueError("review boundary")


def plan(key):
    landing = tables._hash(tables.LANDING.format(key).encode())
    if key == "sondrio":
        return [(landing, False), *((d, False) for d in SO_VIEWS)] * 2
    require(key == "varese")
    index = tables._hash((tables.VA + "wl_consulta.php").encode())
    return [(landing, False), (index, False), *(
        (tables._hash((tables.VA + f"wl_sezioniPdf.php?sez={i}").encode()), True)
        for i in range(1, 11)
    )] * 2


def acquire(key, root):
    urls = []
    download = tables._download

    def track(url, pdf):
        urls.append(url)
        return download(url, pdf)

    with patch.object(tables, "_download", track):
        survey = tables._run(key, root / "direct", None)
    tables._save(root / "urls.json", json.dumps(urls).encode())
    return survey


def verify_capture(store, archive, pos, m, receipt):
    raw = store.read_verified(m)
    require(m["sha256"] == tables._hash(raw) and m["byte_size"] == len(raw))
    tables._save(archive / f"{pos:03d}.bin", raw)
    return dict(position=pos, capture_id=m["capture_id"], source_key=m["source_key"],
                captured_at=m["captured_at"], sha256=m["sha256"], bytes=m["byte_size"],
                catalogue_sha256=receipt["catalogue_record_sha256"])


def restore_salerno(store, archive):
    ledger = []
    for pos, (source, cid, digest) in enumerate(SALERNO):
        m, receipt = load_catalogued_capture(CaptureCatalogue(store), source_key=source, capture_id=cid)
        require(receipt["catalogue_record_sha256"] == digest and m["resource_url"] == SA_URL
                and m["resolved_url"] == SA_URL and m["sha256"] == SA_SHA and m["byte_size"] == 96812)
        ledger.append(verify_capture(store, archive, pos, m, receipt))
    return ledger


def archive_survey(store, key, root, survey):
    direct, archive = root / "direct", root / "archive"
    metadata = tables._read(direct / "manifest.json", 65536)
    require(tables._hash(metadata) == survey["receipt"])
    entries = json.loads(metadata)["entries"]
    urls = json.loads(tables._read(root / "urls.json", 65536))
    expected = plan(key)
    require(len(entries) == len(urls) == survey["files"] == len(expected))
    ledger = []
    total = 0
    for pos, (entry, url, (pin, pdf)) in enumerate(zip(entries, urls, expected, strict=True)):
        require(entry["url_sha256"] == pin == tables._hash(url.encode()) and entry["pdf"] is pdf)
        raw = tables._read(direct / f"{pos:03d}.bin", tables.LIMIT)
        total += len(raw)
        require(total <= 128 * 1024 * 1024 and len(raw) == entry["bytes"]
                and tables._hash(raw) == entry["sha256"])
        # Discovery observations only. Never assign a whole series to a single
        # section, or bind two differently generated PDF versions as one file.
        item = archive_payload(
            data=raw, source_key=key + "-robot-discovery", resource_url=url,
            reference_date=None, content_type="application/pdf" if pdf else "text/html",
            store=store, work_dir=root / "staging", captured_at=datetime.fromisoformat(entry["utc"]),
            resolved_url=url, http_status=200, origin_type="official_current",
            authority_rank_code="primary_official", resource_type_code="pdf" if pdf else "html",
        )
        m, receipt = item.manifest, item.catalogue_receipt
        CaptureCatalogue(store).verify_receipt(m, receipt)
        ledger.append(verify_capture(store, archive, pos, m, receipt))
        require(raw == tables._read(archive / f"{pos:03d}.bin", tables.LIMIT))
    tables._save(archive / "manifest.json", metadata)
    return ledger


def read_group(key, directory):
    def read(position):
        return tables._read(directory / f"{position:03d}.bin", tables.LIMIT)
    pair = [read(i) for i in POSITIONS[key]]
    if key == "varese":
        import review_varese as reader
        for position in (1, 13):
            reader.check_index(read(position))
    elif key == "sondrio":
        import review_sondrio as reader
        require(pair[0] == pair[1])
    else:
        import review_salerno as reader
        require(pair[0] == pair[1] and tables._hash(pair[0]) == SA_SHA)
        pair = pair[:1]
    result = reader.review(pair)
    if key != "varese":
        require(result["sha256"] == tables._hash(pair[0]))
    return safe_result(result)


def safe_result(result):
    rows, count, digest = (result[k] for k in ("rows", "count", "sha256"))
    require(type(rows) is type(count) is int and 10 <= count <= rows <= 10000
            and re.fullmatch("[a-f0-9]{64}", digest))
    return dict(rows=rows, count=count, sha256=digest)


def replay(key, root, receipt):
    archive = root / "archive"
    if key != "salerno":
        with patch.object(tables, "_download", side_effect=ValueError("offline")):
            survey = tables._run(key, archive, receipt)
        require(survey["receipt"] == receipt and survey["files"] == len(plan(key)))
    result = read_group(key, archive)
    if key != "salerno":
        require(read_group(key, root / "direct") == result)
    return result


def child(mode, key, root, receipt=""):
    # The HTTP and document readers do not inherit storage credentials.
    process = subprocess.run(
        [sys.executable, __file__, key, mode, str(root), receipt],
        env={"PYTHONUTF8": "1"}, capture_output=True, timeout=1000, check=True,
    )
    return json.loads(process.stdout)


def run(key, root, progress):
    archive = root / "archive"
    archive.mkdir(mode=0o700)
    receipt = ""
    if key != "salerno":
        progress["stage"] = "survey"
        survey = child("acquire", key, root)
        receipt = survey["receipt"]
    progress["stage"] = "archive"
    config = StoreConfig.from_env()
    store = EvidenceStore(client_for(config), config)
    ledger = (restore_salerno(store, archive) if key == "salerno"
              else archive_survey(store, key, root, survey))
    require(len({x["capture_id"] for x in ledger}) == len(ledger))
    proof = [ledger[i] for i in POSITIONS[key]]
    require({x["captured_at"][:10] for x in proof} == {"2026-12-26"})
    progress["stage"] = "offline_review"
    result = safe_result(child("replay", key, root, receipt))
    return ledger, dict(authority=key, archive_readback_verified=True, files=len(ledger),
                reference_date=None, approved=False, publications=0,
                observed_on=proof[0]["captured_at"][:10], positions=POSITIONS[key],
                digest_basis="semantic" if key == "varese" else "raw", **result)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", choices=tuple(POSITIONS))
    parser.add_argument("mode", choices=("run", "acquire", "replay"), nargs="?", default="run")
    parser.add_argument("root", nargs="?", type=Path)
    parser.add_argument("receipt", nargs="?")
    args = parser.parse_args(argv)
    logging.disable(logging.CRITICAL)
    progress = {"authority": args.key, "stage": "initialisation"}
    try:
        ledger = []
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            if args.mode == "acquire":
                result = acquire(args.key, args.root)
            elif args.mode == "replay":
                result = replay(args.key, args.root, args.receipt)
            else:
                with tempfile.TemporaryDirectory(prefix="wl-observe-") as tmp:
                    ledger, result = run(args.key, Path(tmp), progress)
    except Exception:
        print(json.dumps({**progress, "status": "unverified"}))
        return 1
    for member in ledger:
        print(json.dumps({"external_capture": member}, sort_keys=True))
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
