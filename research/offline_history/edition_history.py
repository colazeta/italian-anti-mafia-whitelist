"""Offline, aggregate-only Parquet projection of a verified public history file."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import date
import json
import os
from pathlib import Path
import re
import sys
import tempfile

import duckdb

from white_list_archive.publishing import public_history, public_snapshot

ROOT = Path(__file__).resolve().parents[2]
STATUSES = tuple(sorted(public_history.STATUSES))
SCOPES = ("authority_key", "register_key", "source_key", "population_scope")
COLUMNS = (
    "edition_id", *SCOPES, "parser_signature", "reference_date", "data_fingerprint",
    "presences", *STATUSES, "checks",
)
TYPES = ("VARCHAR",) * 6 + ("DATE", "VARCHAR") + ("BIGINT",) * (2 + len(STATUSES))


def projection(history_path: Path, manifest_path: Path):
    manifest = json.loads(manifest_path.read_bytes())
    public_snapshot.validate_manifest(manifest)
    spec = manifest["files"]["history.json"]
    with history_path.open("rb") as stream:
        raw = stream.read(spec["bytes"] + 1)
    public_snapshot.verify(raw, spec, "history.json")
    history = json.loads(raw)
    public_history.validate_history(history)
    checks = Counter(check["edition_id"] for check in history["checks"])
    rows = []
    known_versions = {}
    for edition in history["editions"]:
        keys = tuple(edition[k] for k in SCOPES)
        if any(not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,119}", k) for k in keys):
            raise ValueError("Invalid public scope")
        if not re.fullmatch(r"[a-zA-Z0-9._-]+@[a-zA-Z0-9._-]+", edition["parser_signature"]):
            raise ValueError("Invalid parser signature")
        day = edition["reference_date"]
        counts = (edition["total"], *(edition["status_counts"].get(s, 0) for s in STATUSES))
        version = (*keys, edition["parser_signature"], date.fromisoformat(day) if day else None,
                   edition["data_fingerprint"])
        if day and edition["data_fingerprint"] and known_versions.setdefault(version, counts) != counts:
            raise ValueError("Conflicting counts for the same substantive edition")
        rows.append((edition["id"], *version, *counts, checks[edition["id"]]))
    return spec["sha256"], sorted(rows)


def connect():
    return duckdb.connect(":memory:", config={
        "autoinstall_known_extensions": False, "autoload_known_extensions": False,
    })


def _verify(db, path, rows):
    relation = db.read_parquet(str(path), hive_partitioning=False)
    if (tuple(relation.columns) != COLUMNS or tuple(map(str, relation.types)) != TYPES
            or relation.order("edition_id").fetchall() != rows):
        raise ValueError("Parquet readback disagrees with approved aggregate history")


def export(history_path: Path, manifest_path: Path, output_dir: Path) -> Path:
    digest, rows = projection(history_path, manifest_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / f"editions-{digest}.parquet"
    with connect() as db:
        if not target.exists():
            schema = ", ".join(f'"{k}" {t}' for k, t in zip(COLUMNS, TYPES, strict=True))
            db.execute(f"CREATE TABLE editions ({schema}, PRIMARY KEY (edition_id))")
            if rows:
                params = ", ".join("?" for _ in COLUMNS)
                db.executemany(f"INSERT INTO editions VALUES ({params})", rows)
            # Work on the same filesystem and publish only a completely verified file.
            with tempfile.TemporaryDirectory(dir=output_dir) as work:
                tmp = Path(work) / "edition-history.parquet"
                db.table("editions").order("edition_id").write_parquet(str(tmp), compression="zstd")
                _verify(db, tmp, rows)
                try:
                    os.link(tmp, target)
                except FileExistsError:
                    pass  # A second writer won. Check its complete file below.
        _verify(db, target, rows)
    return target


def versions(path: Path, authority: str):
    sql = Path(__file__).with_name("versions.sql").read_text(encoding="utf-8")
    with connect() as db:
        db.read_parquet(str(path), hive_partitioning=False).create_view("edition_history")
        result = db.execute(sql, [authority])
        return [col[0] for col in result.description], result.fetchall()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", required=True, type=Path)
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/publication/public_snapshot.json")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--authority", default="taranto")
    args = parser.parse_args()
    path = export(args.history, args.manifest, args.output_dir)
    columns, values = versions(path, args.authority)
    output = csv.writer(sys.stdout, lineterminator="\n")
    output.writerow(columns)
    output.writerows(values)


if __name__ == "__main__":
    main()
