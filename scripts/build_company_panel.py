"""Build the private company panel outside Git. Run from a complete, trusted checkout."""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import io
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
import tempfile
import zipfile

import company_index as ci
from white_list_archive.acquisition.reuse_profile import _row_flags
from white_list_archive.resolution.company_panel import build_panel


def git(*args):
    return subprocess.check_output(["git", *args]).strip()


def national():
    if git("rev-parse", "--is-shallow-repository") != b"false":
        raise ValueError("Full first-parent history required")
    revisions = git("log", "--first-parent", "--format=%H", "--", str(ci.SELECTOR)).decode().splitlines()
    if not revisions:
        raise ValueError("No approved national selection")
    seen = set()
    for rev in revisions:
        doc = json.loads(git("show", rev + ":" + str(ci.SELECTOR)))
        ci.snapshot.validate_manifest(doc)
        spec = doc["files"]["registry.json"]
        sha = spec["sha256"]
        yield rev, doc["release_tag"], spec, sha not in seen
        seen.add(sha)


def supplements():
    active = ci.reviews()
    for sha, entry in sorted(active.items()):
        yield sha, entry, "attiva"
    # Superseded, reviewed releases can overlap by series. Check them individually
    # without loosening the disjointness rule in the live Pages publisher.
    seen = set(active)
    for path in sorted((ci.ROOT / "history").glob("*.json")):
        if path.is_symlink() or not re.fullmatch("[a-z0-9][a-z0-9_-]{0,100}", path.stem):
            raise ValueError("Unsafe archived decision")
        pin = json.loads(path.read_bytes())
        review = path.with_suffix(".md").read_bytes()
        trial = ci.TRIALS / path.name
        spec = pin["corporate_projection"]
        sha = spec["sha256"]
        if (pin["schema_version"] != 1 or pin["decision"] != "company_index_only"
                or not re.fullmatch("[a-f0-9]{40}", pin["trial_revision"])
                or not re.fullmatch(re.escape(ci.REPO) + "/actions/runs/[0-9]+", pin["verification_url"])
                or not ci.SHA.fullmatch(sha) or sha in seen or not 0 < spec["bytes"] <= 100_000_000
                or sha.encode() not in review or pin["verification_url"].encode() not in review
                or pin["review_sha256"] != ci.digest(review)
                or pin["filter_sha256"] != ci.digest(ci.FILTER.read_bytes())
                or pin["trial_sha256"] != ci.digest(ci.encode(json.loads(trial.read_bytes())))):
            raise ValueError("Unbound archived decision")
        seen.add(sha)
        yield sha, (trial, pin), "storica"


def read_bound(cache, name, url, limit):
    if cache is None:
        return ci.snapshot.download(url, limit)
    path = cache / name
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise ValueError("Invalid cached asset")
    return path.read_bytes()


def registry(tag, spec, cache):
    name = spec["sha256"] + ".gz"
    url = f"{ci.REPO}/releases/download/{tag}/registry.json.gz"
    packed = read_bound(cache, name, url, spec["bytes"] + 65536)
    with gzip.GzipFile(fileobj=io.BytesIO(packed)) as stream:
        raw = stream.read(spec["bytes"] + 1)
    ci.snapshot.verify(raw, spec, tag)
    return json.loads(raw)


def projections(cache, sources, current):
    for rev, tag, spec, distinct in national():
        sha = spec["sha256"]
        sources.append(dict(fonte=sha, tipo="nazionale", rilascio=tag, revisione=rev,
                            byte=spec["bytes"], usata=int(distinct)))
        if not distinct:
            continue
        data = registry(tag, spec, cache)
        batch = ci.project(data)
        if not current:
            # One cross-section only. Never match or store rejected records.
            current.update(righe=len(data["records"]),
                           societarie=sum(len(s["rows"]) for s in batch["series"]),
                           indicatore_16=sum(_row_flags(r)["identifier_shape_rows"]
                                             for r in data["records"]))
        del data
        yield sha, batch
    for sha, entry, kind in supplements():
        trial, pin = entry
        spec = pin["corporate_projection"]
        url = f"{ci.REPO}/releases/download/companies-{sha}/{sha}.json"
        data = read_bound(cache, sha + ".json", url, spec["bytes"])
        batch = ci.checked(data, trial, pin)
        sources.append(dict(fonte=sha, tipo=kind, rilascio=trial.stem, revisione=pin["trial_revision"],
                            byte=spec["bytes"], usata=1))
        yield sha, batch


def private(path):
    resolved = path.resolve()
    if (path.is_symlink() or resolved.is_relative_to(Path.cwd())
            or any((p / ".git").is_file() or (p / ".git/HEAD").exists()
                   for p in [resolved, *resolved.parents])):
        raise ValueError("Use a private location outside Git")


def study_key(path, create):
    private(path)
    if create:
        with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as file:
            file.write(secrets.token_bytes(32))
    if not path.is_file() or path.stat().st_mode & 0o077 or path.stat().st_size != 32:
        raise ValueError("Use a private 32-byte study key with owner-only permissions")
    return path.read_bytes()


def study_id(secret):
    return ci.digest(b"white-list/study/v1\0" + secret)[:16]


def verify_previous(previous, secret):
    private(previous)
    with zipfile.ZipFile(previous) as archive:
        if archive.getinfo("manifest.json").file_size > 100_000:
            raise ValueError("Invalid manifest")
        manifest = json.loads(archive.read("manifest.json"))
    if manifest.get("schema") != 1 or manifest.get("studio") != study_id(secret):
        raise ValueError("Different study. Do not mix identifiers.")


def process(cache, secret):
    sources, current = [], {}
    tables, totals = build_panel(projections(cache, sources, current), secret)
    tables["fonti"] = sources
    meta = dict(schema=1, diffusione_automatica=False, revisione=git("rev-parse", "HEAD").decode(),
                filtro_sha256=ci.digest(ci.FILTER.read_bytes()),
                studio=study_id(secret),
                ultimo_registro_nazionale=current, storico=totals)
    return tables, meta


def screening(rows):
    """Count singleton trajectories under successively richer hypothetical exports."""
    paths = defaultdict(list)
    for r in rows:
        paths[r["id_studio"]].append((r["serie"], r["data"], r["stati"], r["forma"],
                                      r["sezioni"], r["righe"]))
    for n, label in [(2, "serie_data"), (3, "con_stati"), (4, "con_forma"),
                     (5, "con_sezioni"), (6, "con_molteplicita")]:
        counts = Counter(tuple(sorted(v[:n] for v in obs)) for obs in paths.values())
        yield dict(profilo=label, id_totali=len(paths), id_unici=sum(v == 1 for v in counts.values()),
                   id_gruppi_sotto_5=sum(v for v in counts.values() if v < 5),
                   id_gruppi_sotto_10=sum(v for v in counts.values() if v < 10))


KEYS = {
    "edizioni": "serie,data", "presenze": "id_studio,serie,data", "attivita": "id_studio",
    "confronti": "serie,dal,al", "stati_registro": "autorita,registro,dal,al",
    "provenienza": "fonte,serie,data", "fonti": "fonte,tipo,rilascio,revisione",
    "distinguibilita": "profilo",
}
TEXT = set(("id_studio serie data autorita registro popolazione url forma stati sezioni prima_data "
            "ultima_data dal al esito fonte versione tipo rilascio revisione profilo").split())


def csv_file(rows):
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue().encode("utf-8")


def database(tables):
    db = sqlite3.connect(":memory:")
    try:
        db.execute("PRAGMA foreign_keys=ON")
        for name, rows in tables.items():
            if not rows:
                continue
            fields = list(rows[0])
            columns = ", ".join(f'"{c}" ' + ("TEXT" if c in TEXT else "INTEGER") for c in fields)
            links = ""
            if name in {"presenze", "provenienza"}:
                links = ", FOREIGN KEY (serie,data) REFERENCES edizioni(serie,data)"
            if name == "presenze":
                links += ", FOREIGN KEY (id_studio) REFERENCES attivita(id_studio)"
            db.execute(f'CREATE TABLE "{name}" ({columns}, PRIMARY KEY ({KEYS[name]}){links}) STRICT')
        for name in sorted(tables):
            rows = tables[name]
            if not rows:
                continue
            fields = list(rows[0])
            marks = ", ".join("?" for _ in fields)
            db.executemany(f'INSERT INTO "{name}" VALUES ({marks})',
                           (tuple(r[k] for k in fields) for r in rows))
        if tables["presenze"]:
            db.execute("CREATE INDEX per_edizione ON presenze(serie,data)")
        db.commit()
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("Invalid SQLite file")
        return db.serialize()
    finally:
        db.close()


def report(tables, meta):
    # Explicit table allowlist. No tokens, source labels, URLs or file fingerprints.
    data = {k: tables[k] for k in ("confronti", "stati_registro", "distinguibilita")}
    data["edizioni"] = [{k: v for k, v in e.items() if k != "url"} for e in tables["edizioni"]]
    data["totali"] = meta["storico"]
    data["nazionale"] = meta["ultimo_registro_nazionale"]
    template = Path("research/company_panel/report.html").read_bytes()
    return template.replace(b"__AGGREGATES__", ci.encode(data).replace(b"<", b"\\u003c"))


def package(tables, meta, output):
    private(output)
    tables = {**tables, "distinguibilita": list(screening(tables["presenze"]))}
    if not tables["presenze"]:
        raise ValueError("No admissible observations")
    files = {f"{name}.csv": csv_file(rows) for name, rows in tables.items() if rows}
    files["panel.sqlite"] = database(tables)
    files["White_List_longitudinale.html"] = report(tables, meta)
    files["LEGGIMI.md"] = Path("docs/research/company-panel.md").read_bytes()
    checks = {name: ci.digest(data) for name, data in files.items()}
    files["manifest.json"] = json.dumps({**meta, "sha256": checks}, indent=2, sort_keys=True).encode()
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        path = Path(temp) / "panel.zip"
        with zipfile.ZipFile(path, "x") as archive:
            for name, data in files.items():
                member = zipfile.ZipInfo(name)
                member.external_attr = 0o600 << 16
                archive.writestr(member, data, compress_type=zipfile.ZIP_DEFLATED)
        path.chmod(0o600)
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise ValueError("Invalid ZIP file")
        os.link(path, output)  # Atomic, no clobber, even on a concurrent build.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--init-key", action="store_true", help="Only for a new independent study")
    parser.add_argument("--previous", type=Path, help="Require the same study as the preceding ZIP")
    parser.add_argument("--cache-dir", type=Path, help="Offline, reverified input files only")
    parser.add_argument("--output", type=Path, required=True, help="New private ZIP path")
    args = parser.parse_args()
    if os.environ.get("GITHUB_ACTIONS"):
        parser.error("Private research only. Do not run in Actions.")
    if args.previous and args.init_key:
        parser.error("Re-use the study key when refreshing")
    if args.output.exists() or args.output.resolve() == args.key_file.resolve():
        parser.error("Use a new ZIP path separate from the key")
    private(args.output)
    if args.cache_dir:
        private(args.cache_dir)
    secret = study_key(args.key_file, args.init_key)
    if args.previous:
        verify_previous(args.previous, secret)
    tables, meta = process(args.cache_dir, secret)
    package(tables, meta, args.output)
    print(json.dumps(meta["storico"], sort_keys=True))


if __name__ == "__main__":
    main()
