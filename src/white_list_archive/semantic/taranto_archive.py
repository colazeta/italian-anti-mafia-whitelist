"""Bound, read-only corroboration of the remaining historical Taranto application.

Only the frozen, verified public registry can supply the original fingerprint.
No lookup by name, object listing, arbitrary path, publication or database call.
"""

import gzip
import hashlib
import io
import json
import os
import re
import tempfile
from pathlib import Path

from white_list_archive.publishing import public_contract, public_snapshot
from white_list_archive.semantic.temporal_review import (
    literal_on_page,
    targets,
    verify_projection,
)

RELEASE = "public-data-36342687206-1"
SPEC = {
    "bytes": 112828885,
    "sha256": "27683ba0bf5075a56f9154dea01977b4240617855cfb660511bd6181ddaaa7aa",
}
SERIES = "taranto-applicants"
DAY = "2026-09-07"
SEMANTIC = "b6bfcea34e1ff19a79164b4b0b13acbd55a8985c2cec66048d719e6704155982"


def _path():
    return Path(os.environ["RUNNER_TEMP"]) / "verified-217.json"


def prepare():
    url = f"https://github.com/{public_snapshot.REPOSITORY}/releases/download/{RELEASE}/registry.json.gz"
    packed = public_snapshot.download(url, SPEC["bytes"] + 65536)
    with gzip.GzipFile(fileobj=io.BytesIO(packed)) as stream:
        raw = stream.read(SPEC["bytes"] + 1)
    select(raw)
    with _path().open("xb") as file:
        file.write(raw)


def select(raw):
    public_snapshot.verify(raw, SPEC, "registry.json")
    data = json.loads(raw)
    public_contract.validate_registry(data)
    rows = sorted(
        (r for r in data["records"] if r["source_key"] == SERIES),
        key=lambda r: r["source_row_ordinal"],
    )
    return bind(rows), rows


def bind(rows):
    if len(rows) != 212 or sum(bool(targets(r)) for r in rows) != 1:
        raise ValueError("Unexpected historical scope")
    digest = rows[0]["capture_sha256"]
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Invalid source fingerprint")
    for n, r in enumerate(rows, 1):
        if (
            r["capture_sha256"] != digest
            or r["source_row_ordinal"] != n
            or r["source_key"] != SERIES
            or r["authority_key"] != "taranto"
            or r["register_key"] != "taranto-ordinary"
            or r["reference_date"] != DAY
            or r["population_scope"] != "applicant"
            or r["record_locator"] != f"{SERIES}:{DAY}:{n}"
        ):
            raise ValueError("Historical binding drift")
    return digest


def read_original(store, rows):
    digest = bind(rows)
    body = store.read_digest_verified(digest)
    if not body or hashlib.sha256(body).hexdigest() != digest:
        raise ValueError("Different HTML capture")
    return body


def confirm(body, rows):
    from white_list_archive.parsers import taranto_html

    cfg = {
        k: rows[0][k]
        for k in (
            "source_key",
            "authority_key",
            "authority_name",
            "register_key",
            "register_name",
            "source_page_url",
            "resource_url",
            "reference_date",
            "population_scope",
        )
    }
    cfg.update(parser="taranto_html_applicants", sha256=bind(rows))
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "source.html"
        path.write_bytes(body)
        parsed = taranto_html.parse_taranto_applicants(path, cfg).records
        physical = taranto_html._find_rows(taranto_html._tables(path), applicant=True)
    verify_projection(parsed, rows)
    # Frozen semantic approval omits runtime parser lineage and capture digest.
    values = [
        {
            k: v
            for k, v in r.items()
            if k not in ("capture_sha256", "parser_name", "parser_version")
        }
        for r in parsed
    ]
    if (
        hashlib.sha256(
            json.dumps(
                values, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode()
        ).hexdigest()
        != SEMANTIC
    ):
        raise ValueError("Unverified historical projection")
    for row, cell in zip(rows, physical, strict=True):
        if not targets(row):
            continue
        if row["source_fields"].get("application_date_raw_variants") != [
            cell[4]
        ] or not literal_on_page(cell[4], row["application_date"]):
            raise ValueError("Different application evidence")


def verify():
    from white_list_archive.storage.evidence import (
        EvidenceStore,
        StoreConfig,
        client_for,
    )

    _, rows = select(_path().read_bytes())
    config = StoreConfig.from_env()
    store = EvidenceStore(client_for(config), config)
    try:
        body = read_original(store, rows)
    except Exception as exc:
        if getattr(exc, "response", {}).get("Error", {}).get("Code") in (
            "NoSuchKey",
            "404",
        ):
            print(
                "Historical Taranto evidence held. Exact immutable object unavailable."
            )
            return
        raise
    confirm(body, rows)
    print(
        "Historical Taranto evidence confirmed. All 212 observations and the flagged HTML date agree."
    )


if __name__ == "__main__":
    import sys

    try:
        if sys.argv[1:] == ["prepare"]:
            prepare()
            print("Historical Taranto release binding verified.")
        elif sys.argv[1:] == ["verify"]:
            verify()
        else:
            raise ValueError("Unsupported action")
    except Exception as exc:  # noqa: BLE001 - suppress row, credentials and provider detail
        import traceback

        last = traceback.extract_tb(exc.__traceback__)[-1]
        print(
            "Verification stopped",
            type(exc).__name__,
            Path(last.filename).name,
            last.lineno,
        )
        raise SystemExit(1) from None
