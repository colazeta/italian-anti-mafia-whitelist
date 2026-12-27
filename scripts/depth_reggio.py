"""Preserve every PDF table, independently of eligibility for documentary counts."""
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
import logging
import os
import subprocess
import sys
import tempfile
import json

import datetime as dt
from collections import Counter
from check_first_observations import clean, pdf_rows
from check_external_tables import _read, _save, _hash, LIMIT
from observation_history import encoded, retain, OBSERVATIONS, REGGIO
from depth_replay import require

PINS = {
    "reggio-calabria": {
        "capture_id": "ea57f9dc-4bfc-49b0-af1e-1e7f6c74fd67",
        "catalogue_sha256": "1da8587f976c3ced0996adf5d04074740c9a91ad5debdbe1bbb361d3c2bfdfb6"
    },
    "reggio-emilia": {
        "capture_id": "76492935-8209-4596-8f43-ded0c1fff25f",
        "catalogue_sha256": "faa1642e4372aa1dda0b94f3b43a20e758cd2a4c9595e99dec1daf4b7d22717f"
    }
}


def original(store, key):
    meta = OBSERVATIONS[key]
    from white_list_archive.storage.capture_catalogue import CaptureCatalogue
    from white_list_archive.storage.catalogue_recovery import load_catalogued_capture
    pin = PINS[key]
    manifest, proof = load_catalogued_capture(CaptureCatalogue(store), source_key=key+"-robot-discovery",
                                              capture_id=pin["capture_id"])
    require(proof["catalogue_record_sha256"] == pin["catalogue_sha256"]
            and manifest["resource_url"] == manifest["resolved_url"] == meta["url"]
            and manifest["captured_at"][:10] == meta["observed_on"]
            and manifest["sha256"] == meta["sha256"] and manifest["byte_size"] == meta["byte_size"])
    raw = store.read_verified(manifest)
    require(len(raw) == meta["byte_size"] and _hash(raw) == meta["sha256"])
    return raw


CATEGORIES = ("distinct", "repeat", "header", "blank", "other_table", "outside_dates",
              "missing_field", "unverified")


def balance(meta, pages, accepted):
    layout = meta["layout"]
    name = layout[3] if len(layout) > 3 else 0
    seat, date = layout[1:3]
    counts = Counter()
    seen = set()
    index = {}
    for p, r, row, stamp in accepted:
        require(pages[p][0][r] == row and (p, r) not in index)
        index[p, r] = stamp.date()
    ledger = []
    for p, page in enumerate(pages):
        for t, table in enumerate(page):
            for r, row in enumerate(table):
                fields = [clean(v) for v in row]
                values = " ".join(fields)
                link = None
                if t:
                    reason = "other_table"
                elif (p, r) in index:
                    day = index[p, r]
                    identity = (fields[name], fields[seat], day)
                    if not dt.date(2012, 1, 1) <= day <= dt.date(2026, 12, 21):
                        reason = "outside_dates"
                    else:
                        reason = "repeat" if identity in seen else "distinct"
                        seen.add(identity)
                        link = _hash(encoded([*identity[:2], day.isoformat()]))
                elif not any(fields):
                    reason = "blank"
                elif any(x in values for x in ("DENOMINAZIONE", "RAGIONESOCIALE", "IMPRESA", "DITTA")) and (
                        "DATA" in values and ("ISCRIZ" in values or "RICHIEST" in values or "DOMANDA" in values)):
                    reason = "header"
                elif len(row) == layout[0] and not all(fields[k] for k in (name, seat, date)):
                    reason = "missing_field"
                else:
                    reason = "unverified"
                counts[reason] += 1
                ledger.append([p, t, r, reason, link])
    require(counts["distinct"] == meta["count"])
    return ledger


def extract(key, root):
    import pdfplumber
    meta = OBSERVATIONS[key]
    path = root / meta["file"]
    with pdfplumber.open(path) as doc:
        pages = [page.extract_tables() for page in doc.pages]
    _save(root / "tables.json", encoded(pages))
    ledger = balance(meta, pages, pdf_rows(path, *meta["layout"], coordinates=True))
    _save(root / "ledger.json", encoded(ledger))


def save(store, key, pages):
    meta = OBSERVATIONS[key]
    require(isinstance(pages, list) and 0 < len(pages) <= 2000)
    rows = sum(len(table) for page in pages for table in page)
    require(meta["count"] <= rows <= 50000)
    digest = retain(store, "source", encoded(dict(
        authority=key, source=meta, receipt=PINS.get(key), pages=pages,
        reader="pdfplumber-0.11.9", order=["page", "table", "row", "cell"])))
    return dict(authority=key, history_digest=digest, pages=len(pages), table_rows=rows,
                pages_without_tables=sum(not page for page in pages),
                distinct=meta["count"], role=meta["role"], catalogue=key in PINS)


def run(key, stage):
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    config = StoreConfig.from_env()
    store = EvidenceStore(client_for(config), config)
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        raw = original(store, key)
        _save(root / OBSERVATIONS[key]["file"], raw)
        stage["step"] = "tables"
        subprocess.run([sys.executable, __file__, key, directory], env={"PYTHONUTF8": "1"},
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=360, check=True)
        stage["step"] = "retention"
        report = save(store, key, json.loads(_read(root / "tables.json", LIMIT)))
        ledger = json.loads(_read(root / "ledger.json", LIMIT))
        counts = Counter(item[3] for item in ledger)
        require(len(ledger) == report["table_rows"] and counts["distinct"] == report["distinct"]
                and not (set(counts) - set(CATEGORIES)))
        report["balance"] = {k: counts[k] for k in CATEGORIES}
        report["ledger_digest"] = retain(store, "observations", encoded(dict(
            source=report["history_digest"], coordinates="zero-based", rows=ledger)))
        return report


def main(args):
    logging.disable(logging.CRITICAL)
    if args:
        require(len(args) == 2 and args[0] in REGGIO)
        extract(args[0], Path(args[1]))
        return 0
    failed = False
    for key in REGGIO:
        stage = {"step": "original"}
        try:
            with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
                result = run(key, stage)
        except (Exception, SystemExit):
            failed = True
            result = dict(authority=key, status="blocked", **stage)
        print(json.dumps(result, sort_keys=True))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
