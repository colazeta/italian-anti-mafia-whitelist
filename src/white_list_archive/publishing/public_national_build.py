from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

from white_list_archive.acquisition.national_index import NATIONAL_INDEX_URL, NationalIndexEntry
from white_list_archive.publishing.frozen_release import (
    PUBLIC_PROJECTOR_REVISION,
    build_registry_from_release,
    validate_release_runtime,
)
from white_list_archive.publishing.public_contract import validate_registry
from white_list_archive.publishing.public_history import publish_history
from white_list_archive.publishing.public_snapshot import restore
from white_list_archive.publishing.public_national_registry import (
    build_prefecture_index,
    build_registry,
    _authority_key_from_url,
    _semantic_digest,
    write_prefecture_csv,
    write_registry_csv,
)
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

# Existing publication adapter keys deliberately differ from their physical
# parser diagnostic names. Keep the mapping explicit; unrelated identities fail.
# Exact reviewed binding for a public-field adapter whose output differs from
# the parser's source-semantic payload. This is scoped to the old approved release,
# not a way to approve or substitute a newer mutable source.
APPROVED_PUBLIC_DERIVATIVE_BINDING = (
    Path(__file__).resolve().parents[3] / 'data/publication/approved_semantic_public_derivative.json'
)
# A separate, exact reviewed binding for a multi-resource source whose parser's
# previously approved public derivative must not be rebuilt with altered fields.
APPROVED_BUNDLE_PUBLIC_DERIVATIVE_BINDING = (
    Path(__file__).resolve().parents[3] / 'data/publication/approved_bundle_public_derivative.json'
)

DECLARED_PARSER_IDENTITIES = {
    'cosenza_combined_v2': 'white_list_archive.parsers.cosenza_combined_v2',
    'ferrara-provincial-listed': 'ferrara_ordinary',
    'ferrara-provincial-applicants': 'ferrara_applicants',
    'ferrara-reconstruction-listed': 'ferrara_reconstruction_bundle',
    'pordenone-provincial-listed': 'pordenone_listed_bundle',
    'pordenone-provincial-applicants': 'pordenone_applicants',
}


def _read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_rows(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


SOURCE_REGISTRY = Path(__file__).resolve().parents[3] / "data/source_registry"


def _selected_index_entries(directory: dict, aliases: Path) -> list[NationalIndexEntry]:
    """Take only the Ministry directory identities from the verified five-file restore."""
    expected = {row["authority_key"] for row in _read_rows(SOURCE_REGISTRY / "territorial_authorities.csv")}
    canonical = {row["national_index_key"]: row["catalog_authority_key"] for row in _read_rows(aliases)}
    meta, rows = directory["meta"], directory["prefectures"]
    if (meta["national_index_url"] != NATIONAL_INDEX_URL or meta["authority_count"] != len(rows)
            or len(rows) != len(expected) or len(expected) != 106):
        raise ValueError("Selected national directory has an invalid origin or denominator")
    seen, entries = set(), []
    for row in rows:
        key = canonical.get(row["authority_key"], row["authority_key"])
        urls = row["official_white_list_urls"]
        name, title = row["jurisdiction_name"], row["national_index_title"]
        if (key not in expected or key in seen or not isinstance(urls, list) or not urls
                or len(urls) != len(set(urls)) or not name or not title):
            raise ValueError("Invalid or duplicate selected territorial identity")
        seen.add(key)
        for url in urls:
            parsed = urlparse(url)
            slug = _authority_key_from_url(url, name)
            italian = parsed.path.startswith("/it/prefetture/")
            german = key == "bolzano-bozen" and parsed.path.startswith("/de/prefetture/bolzano/")
            if (parsed.scheme != "https" or parsed.netloc != "prefettura.interno.gov.it"
                    or not (italian or german) or canonical.get(slug, slug) != key):
                raise ValueError("Selected Ministry link does not match its territorial identity")
            entries.append(NationalIndexEntry(name, title, url, NATIONAL_INDEX_URL))
    return entries


def _alias_inputs(
    verified_pages: Path,
    source_series: Path,
    aliases: Path,
    work_dir: Path,
) -> tuple[Path, Path]:
    alias_rows = _read_rows(aliases)
    verified = _read_rows(verified_pages)
    series = _read_rows(source_series)

    for alias in alias_rows:
        national_key = alias["national_index_key"]
        catalog_key = alias["catalog_authority_key"]

        matches = [row for row in verified if row["authority_key"] == catalog_key]
        # A reviewed territorial alias can predate verification of the populations.
        # It must resolve to an actual robot landing page, and grants no mapping.
        if not matches and not any(row["authority_key"] == catalog_key for row in series):
            robots = json.loads((SOURCE_REGISTRY / "prefecture_robots.json").read_bytes())["robots"]
            landing = f"https://prefettura.interno.gov.it/it/prefetture/{national_key}/evidenza/white-list"
            if [r["authority_key"] for r in robots if landing in r["landing_pages"]] == [catalog_key]:
                continue
        if len(matches) != 1:
            raise RuntimeError(
                f"Authority alias {national_key}->{catalog_key}: expected exactly one verified primary page, got {len(matches)}"
            )
        alias_verified = dict(matches[0])
        alias_verified["authority_key"] = national_key
        if not any(row["authority_key"] == national_key for row in verified):
            verified.append(alias_verified)

        series_matches = [row for row in series if row["authority_key"] == catalog_key]
        if not series_matches:
            raise RuntimeError(
                f"Authority alias {national_key}->{catalog_key}: no source-series rows found"
            )
        if not any(row["authority_key"] == national_key for row in series):
            for source_row in series_matches:
                alias_series = dict(source_row)
                alias_series["authority_key"] = national_key
                series.append(alias_series)

    work_dir.mkdir(parents=True, exist_ok=True)
    verified_out = work_dir / "verified_primary_pages_with_aliases.csv"
    series_out = work_dir / "source_series_with_aliases.csv"
    _write_rows(verified_out, verified, list(verified[0]))
    _write_rows(series_out, series, list(series[0]))
    return verified_out, series_out


def _alias_publication_config(config: dict, aliases: Path) -> dict:
    """Add national-index authority-key views for index publication status only.

    The registry itself remains keyed to the canonical project authority. The
    national index, however, derives authority keys from Ministry URLs, which
    can legitimately differ (for example ``pesaro-urbino`` versus the canonical
    ``pesaro-e-urbino``). Duplicate source views here let the Prefecture index
    recognise an already-published canonical source without changing registry
    identity or source provenance.
    """
    sources = list(config["sources"])
    for alias in _read_rows(aliases):
        national_key = alias["national_index_key"]
        catalog_key = alias["catalog_authority_key"]
        matches = [source for source in config["sources"] if source["authority_key"] == catalog_key]
        if not matches:
            continue
        if any(source["authority_key"] == national_key for source in sources):
            continue
        for source in matches:
            alias_source = dict(source)
            alias_source["authority_key"] = national_key
            sources.append(alias_source)
    return {**config, "sources": sources}


def _canonicalise_prefecture_authority_keys(prefectures: dict, aliases: Path) -> dict:
    """Return the public directory with project-canonical authority identities."""
    alias_map = {
        row["national_index_key"]: row["catalog_authority_key"]
        for row in _read_rows(aliases)
    }
    rows = []
    seen: set[str] = set()
    for source_row in prefectures["prefectures"]:
        row = dict(source_row)
        row["authority_key"] = alias_map.get(row["authority_key"], row["authority_key"])
        if row["authority_key"] in seen:
            raise RuntimeError(
                f"Authority alias collision in public Prefecture directory: {row['authority_key']}"
            )
        seen.add(row["authority_key"])
        rows.append(row)
    return {**prefectures, "prefectures": rows}


def _restore_declared_parser_revisions(registry: dict, config: dict, work_dir: Path) -> dict:
    """Prevent the legacy generic publication adapter from erasing parser revisions.

    Modern parsers already expose their own ``parser_version`` in diagnostics. The
    legacy registry adapter historically rewrote records to a generic 1/2 value.
    Until that large adapter is decomposed, the serial release builder restores the
    parser-declared revision before history/publication and fails on identity drift.
    Parsers without a declared diagnostics revision keep their established legacy
    value; no revision is guessed.
    """
    source_config = {item["source_key"]: item for item in config["sources"]}
    if len(source_config) != len(config["sources"]):
        raise RuntimeError("Publication config contains duplicate source_key")
    declared: dict[str, str] = {}
    for source_key, cfg in source_config.items():
        path = work_dir / f"{source_key}.diagnostics.json"
        if not path.exists():
            raise RuntimeError(f"{source_key}: parser diagnostics missing after registry build")
        diagnostics = json.loads(path.read_text(encoding="utf-8"))
        diagnostic_identity = DECLARED_PARSER_IDENTITIES.get(cfg['parser'], cfg['parser'])
        if diagnostics.get("parser") not in (None, cfg["parser"], diagnostic_identity):
            raise RuntimeError(f"{source_key}: parser diagnostics identify another parser")
        version = diagnostics.get("parser_version")
        if version is None:
            continue
        if not isinstance(version, (str, int)) or not str(version).strip():
            raise RuntimeError(f"{source_key}: invalid parser_version in diagnostics")
        declared[source_key] = str(version)

    seen: set[str] = set()
    for record in registry["records"]:
        source_key = record["source_key"]
        cfg = source_config.get(source_key)
        if cfg is None:
            raise RuntimeError(f"Registry contains unconfigured source_key: {source_key}")
        if record.get("parser_name") not in (cfg['parser'], DECLARED_PARSER_IDENTITIES.get(cfg['parser'], cfg['parser'])):
            raise RuntimeError(f"{source_key}: public record parser identity drift")
        if source_key in declared:
            record["parser_version"] = declared[source_key]
        seen.add(source_key)
    if seen != set(source_config):
        missing = sorted(set(source_config) - seen)
        raise RuntimeError(f"Configured source produced no public records: {missing!r}")
    validate_registry(registry)
    return registry


def _build_registry_with_network_retries(config: dict, work_dir: Path) -> dict:
    """Legacy live candidate. Transient retries happen per request in _download.

    Never delete already acquired evidence or restart unrelated source downloads.
    Hash, parser, semantic and permanent HTTP failures still stop the candidate.
    """
    return build_registry(config, work_dir)


def _build_registry_from_selected_inputs(
    config: dict,
    work_dir: Path,
    release_manifest_path: Path | None,
    *,
    runtime_code_revision: str | None = None,
    preserved_source_keys: tuple[str, ...] = (),
    public_snapshot_manifest: Path | None = None,
    require_archived_changes: bool = False,
    selected_directory: Path | None = None,
) -> dict:
    """Select live legacy mode or strict archive-backed release replay.

    Archive mode has no source-network fallback. Store configuration/credentials are
    read only when an explicit frozen release is supplied. Missing/corrupt selected
    objects fail closed in ``EvidenceStore.read_verified``. Frozen replay additionally
    refuses to run unless the executing code, projector and parser revisions exactly
    match those pinned by the release.
    """
    if bool(preserved_source_keys) != bool(public_snapshot_manifest):
        raise ValueError("Public source preservation requires both explicit source keys and a reviewed snapshot manifest")
    if release_manifest_path is not None and not runtime_code_revision:
        raise ValueError("Frozen release replay requires an explicit runtime code revision")
    # A mixed candidate has new source scopes. Their approved frozen originals
    # must be supplied explicitly: never substitute mutable official URLs when
    # the unprivileged PR runner has no access to the protected archive.
    if require_archived_changes and preserved_source_keys and len(preserved_source_keys) != len(config["sources"]) and release_manifest_path is None:
        raise ValueError("Mixed public preservation requires an explicit frozen archive release manifest; live source fallback is forbidden")
    if preserved_source_keys:
        return _build_with_preserved_public_sources(
            config, work_dir, preserved_source_keys, public_snapshot_manifest,
            release_manifest_path=release_manifest_path,
            selected_directory=selected_directory,
            runtime_code_revision=runtime_code_revision,
        )
    release_manifest = None
    if release_manifest_path is None:
        registry = _build_registry_with_network_retries(config, work_dir)
    else:
        if not runtime_code_revision:
            raise ValueError("Frozen release replay requires an explicit runtime code revision")
        release_manifest = json.loads(release_manifest_path.read_text(encoding="utf-8"))
        store_config = StoreConfig.from_env()
        store = EvidenceStore(client_for(store_config), store_config)
        registry = build_registry_from_release(config, work_dir, release_manifest, store)
    registry = _restore_declared_parser_revisions(registry, config, work_dir)
    if release_manifest is not None:
        validate_release_runtime(
            release_manifest,
            registry,
            runtime_code_revision=runtime_code_revision,
            projector_revision=PUBLIC_PROJECTOR_REVISION,
        )
    return registry


def _public_scope_digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def _bound_public_scope_matches(binding: dict, cfg: dict, manifest: dict,
                                records: list[dict], report: dict) -> bool:
    """A later release can carry a scope only when every approved field is identical.

    Schema 1 remains bound to its single release tag. Schema 2 additionally pins
    all public observations and their original verification report, allowing the
    exact already approved derivative to survive a change of national release.
    restore() independently validates the entire selected five-file snapshot.
    """
    common = {"schema_version", "snapshot_tag", "purpose", "source"}
    if binding.get("source") != cfg:
        return False
    if binding.get("schema_version") == 1:
        return set(binding) == common and binding.get("snapshot_tag") == manifest.get("release_tag")
    if binding.get("schema_version") != 2 or set(binding) != common | {"records_sha256", "report_sha256"}:
        return False
    if not isinstance(binding.get("snapshot_tag"), str) or not binding["snapshot_tag"].startswith("public-data-"):
        return False
    return (binding["records_sha256"] == _public_scope_digest(sorted(records, key=lambda r: r["record_locator"]))
            and binding["report_sha256"] == _public_scope_digest(report))


def _read_scope_binding(path: Path, cfg: dict) -> dict:
    """Select exactly one approved scope; retain legacy single-binding formats."""
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise ValueError('Invalid public derivative binding')
    if value.get('schema_version') != 3:
        return value
    if set(value) != {'schema_version', 'bindings'} or not isinstance(value['bindings'], list) or not value['bindings']:
        raise ValueError('Invalid public derivative binding collection')
    by_key = {}
    for binding in value['bindings']:
        if not isinstance(binding, dict) or not isinstance(binding.get('source'), dict):
            raise ValueError('Invalid public derivative scope binding')
        key = binding['source'].get('source_key')
        if not isinstance(key, str) or not key or key in by_key:
            raise ValueError('Missing or duplicate public derivative scope binding')
        by_key[key] = binding
    if cfg['source_key'] not in by_key:
        raise ValueError('Approved public derivative scope binding unavailable')
    return by_key[cfg['source_key']]


def _build_with_preserved_public_sources(
    config: dict, work_dir: Path, keys: tuple[str, ...], manifest_path: Path,
    *, release_manifest_path: Path | None = None, runtime_code_revision: str | None = None,
    selected_directory: Path | None = None,
) -> dict:
    """Compose explicit approved public editions with newly checked source scopes.

    This is selected before acquisition, never as an automatic error fallback. It
    reuses public projections, not original evidence or a new source verification.
    Old reference/check times, parser revisions and record bytes remain unchanged.
    """
    by_key = {source['source_key']: source for source in config['sources']}
    if len(by_key) != len(config['sources']) or len(set(keys)) != len(keys) or set(keys) - by_key.keys():
        raise ValueError('Unknown or duplicate preserved source selection')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory(prefix='approved-public-editions-') as temporary:
        restore(manifest, Path(temporary))
        if selected_directory is not None:
            selected_directory.write_bytes((Path(temporary) / "prefectures.json").read_bytes())
        approved = json.loads((Path(temporary) / 'registry.json').read_text(encoding='utf-8'))
    validate_registry(approved)
    preserved_records, preserved_reports = [], []
    for key in keys:
        cfg = by_key[key]
        approval_mode = cfg.get('approval_mode', 'raw_sha256')
        if approval_mode not in {'raw_sha256', 'semantic_sha256'}:
            raise ValueError(f'{key}: public preservation requires a supported approval mode')
        reports = [s for s in approved['meta']['sources'] if s['source_key'] == key]
        if len(reports) != 1:
            raise ValueError(f'{key}: approved public edition is absent or ambiguous')
        report = reports[0]
        identity_fields = ('source_key', 'authority_key', 'register_key', 'population_scope', 'reference_date', 'parser')
        if approval_mode == 'raw_sha256':
            identity_fields += ('sha256',)
        for field in identity_fields:
            if report.get(field) != cfg.get(field):
                raise ValueError(f'{key}: preserved edition differs from configured {field}')
        if not report.get('document_checked_at'):
            raise ValueError(f'{key}: preserved edition has no original verification time')
        records = [r for r in approved['records'] if r['source_key'] == key]
        if not records or (cfg.get('expected_source_rows') is not None and len(records) != cfg['expected_source_rows']):
            raise ValueError(f'{key}: preserved observation count differs from reviewed configuration')
        if cfg.get('resources'):
            if approval_mode != 'raw_sha256':
                raise ValueError(f'{key}: bundled public preservation requires raw SHA approval')
            try:
                binding = _read_scope_binding(APPROVED_BUNDLE_PUBLIC_DERIVATIVE_BINDING, cfg)
            except (OSError, ValueError) as exc:
                raise ValueError(f'{key}: approved public source bundle binding unavailable') from exc
            if not _bound_public_scope_matches(binding, cfg, manifest, records, report):
                raise ValueError(f'{key}: approved bundle/public derivative provenance mismatch')
        if approval_mode == 'semantic_sha256' and _semantic_digest(records) != cfg.get('semantic_sha256'):
            # Some source parsers undergo an explicitly reviewed *public field*
            # projection after the approved raw semantic SHA is computed.
            # Rehashing those published fields as if they were the raw parser
            # payload will reject the already approved immutable derivative.
            # Permit reuse ONLY when the complete original approved source
            # descriptor matches an independently reviewed, release-specific
            # binding. restore() has already verified every byte of the approved
            # public snapshot; this does not check/approve today's live source.
            try:
                binding = _read_scope_binding(APPROVED_PUBLIC_DERIVATIVE_BINDING, cfg)
            except (OSError, ValueError) as exc:
                raise ValueError(f'{key}: reviewed public derivative binding unavailable') from exc
            if not _bound_public_scope_matches(binding, cfg, manifest, records, report):
                raise ValueError(f'{key}: preserved observations differ from approved semantic digest')
        for record in records:
            for field in ('authority_key', 'register_key', 'population_scope', 'reference_date', 'source_page_url', 'resource_url'):
                if record.get(field) != cfg.get(field):
                    raise ValueError(f'{key}: preserved observation differs from configured {field}')
            if record.get('parser_name') not in (cfg['parser'], DECLARED_PARSER_IDENTITIES.get(cfg['parser'], cfg['parser'])) or not record.get('parser_version'):
                raise ValueError(f'{key}: preserved parser provenance is missing or different')
        preserved_records.extend(records)
        preserved_reports.append(report)
    # Once every source in a selected public release has been reviewed and
    # explicitly carried forward, replay the fully verified prior derivative.
    # Never fetch mutable live HTML merely to rebuild an unchanged edition.
    # Each scope above has independently passed the descriptor, provenance,
    # parser and complete-public-record checks against the verified snapshot.
    if len(keys) == len(config['sources']):
        if (len(preserved_records) != len(approved['records'])
                or len(preserved_reports) != len(approved['meta']['sources'])):
            raise ValueError('All-preserved release does not cover every approved observation and report')
        return approved
    fresh_config = {**config, 'sources': [s for s in config['sources'] if s['source_key'] not in keys]}
    # The frozen manifest MUST contain every and only the non-preserved source.
    # Its existing validator authenticates source/config, each catalogue receipt,
    # original SHA, runtime and parser revisions before any result is combined.
    # A replay failure must never fall back to mutable source URLs.
    registry = _build_registry_from_selected_inputs(
        fresh_config, work_dir, release_manifest_path,
        runtime_code_revision=runtime_code_revision,
    )
    registry['records'].extend(preserved_records)
    registry['meta']['sources'].extend(preserved_reports)
    meta = registry['meta']
    meta['record_count'] = len(registry['records'])
    meta['source_count'] = len(meta['sources'])
    for dimension in ('authority', 'register', 'status'):
        field = 'source_status' if dimension == 'status' else f'{dimension}_key'
        counts = dict(Counter(r[field] for r in registry['records']))
        meta[f'{dimension}_counts'] = counts
        if dimension != 'status':
            meta[f'{dimension}_count'] = len(counts)
    validate_registry(registry)
    print('Preserved approved public editions (original verification dates unchanged): ' + ', '.join(keys))
    return registry


def _retain_directory_timestamp(directory: dict, selected_bytes: bytes) -> dict:
    """An identical, fully preserved directory is not a new edition.

    Only reuse the selected generation time if doing so reconstructs *all*
    verified bytes, including mapping status, dates, links and row order.
    """
    selected_time = json.loads(selected_bytes)["meta"]["generated_at"]
    prior = {**directory, "meta": {**directory["meta"], "generated_at": selected_time}}
    if json.dumps(prior, ensure_ascii=False, separators=(",", ":")).encode() == selected_bytes:
        return prior
    return directory


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build public national registry and Prefecture index with explicit source/canonical authority aliases"
    )
    parser.add_argument("--source-config", type=Path, required=True)
    parser.add_argument("--verified-pages", type=Path, required=True)
    parser.add_argument("--source-series", type=Path, required=True)
    parser.add_argument("--authority-aliases", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--registry-json", type=Path, required=True)
    parser.add_argument("--registry-csv", type=Path, required=True)
    parser.add_argument("--prefectures-json", type=Path, required=True)
    parser.add_argument("--prefectures-csv", type=Path, required=True)
    parser.add_argument('--require-archived-changes', action='store_true',
                        help='Fail closed if mixed preserved/new source scopes lack a frozen archive manifest.')
    parser.add_argument('--preserve-public-source', action='append', default=[],
                        help='Explicitly reuse an unchanged approved public source edition; repeat for each scope.')
    parser.add_argument('--preserved-public-sources', type=Path,
                        help='Reviewed JSON list of explicit source keys to preserve from the public snapshot.')
    parser.add_argument('--public-snapshot-manifest', type=Path,
                        help='Hash-pinned public derivative manifest required for explicit public source preservation.')
    parser.add_argument(
        "--release-manifest",
        type=Path,
        help="Frozen archive-backed release manifest. When supplied, source payloads are never fetched live.",
    )
    parser.add_argument(
        "--runtime-code-revision",
        default=os.environ.get("GITHUB_SHA"),
        help="Exact executing code revision. Required for frozen replay; defaults to GITHUB_SHA in Actions.",
    )
    args = parser.parse_args(argv)
    preserved_keys = args.preserve_public_source
    if args.preserved_public_sources:
        selected = json.loads(args.preserved_public_sources.read_text(encoding='utf-8'))
        if not isinstance(selected, list) or any(not isinstance(key, str) for key in selected):
            parser.error('--preserved-public-sources requires a JSON list of source-key strings')
        preserved_keys = [*preserved_keys, *selected]
    if args.release_manifest and not args.runtime_code_revision:
        parser.error("--runtime-code-revision is required for frozen release replay outside GitHub Actions")

    config = json.loads(args.source_config.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="white-list-public-aliases-") as tmp:
        verified, series = _alias_inputs(
            args.verified_pages,
            args.source_series,
            args.authority_aliases,
            Path(tmp),
        )
        selected_directory = Path(tmp) / "prefectures.json" if args.public_snapshot_manifest else None
        registry = _build_registry_from_selected_inputs(
            config,
            args.work_dir,
            args.release_manifest,
            runtime_code_revision=args.runtime_code_revision,
            preserved_source_keys=tuple(preserved_keys),
            public_snapshot_manifest=args.public_snapshot_manifest,
            require_archived_changes=args.require_archived_changes,
            selected_directory=selected_directory,
        )
        prefectures = build_prefecture_index(
            _alias_publication_config(config, args.authority_aliases),
            verified,
            series,
            entries=_selected_index_entries(json.loads(selected_directory.read_bytes()), args.authority_aliases)
            if selected_directory is not None else None,
        )
        prefectures = _canonicalise_prefecture_authority_keys(
            prefectures,
            args.authority_aliases,
        )

        if selected_directory is not None and len(preserved_keys) == len(config["sources"]):
            prefectures = _retain_directory_timestamp(prefectures, selected_directory.read_bytes())

    args.registry_json.parent.mkdir(parents=True, exist_ok=True)
    args.registry_json.write_text(
        json.dumps(registry, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    write_registry_csv(registry, args.registry_csv)
    args.prefectures_json.write_text(
        json.dumps(prefectures, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    write_prefecture_csv(prefectures, args.prefectures_csv)
    publish_history(
        registry,
        Path(__file__).resolve().parents[3],
        args.registry_json.with_name("history.json"),
    )

    print(
        json.dumps(
            {
                "registry_records": registry["meta"]["record_count"],
                "authorities_published": registry["meta"]["authority_count"],
                "registers_published": registry["meta"]["register_count"],
                "prefectures_in_national_index": prefectures["meta"]["authority_count"],
                "mapped_prefectures": prefectures["meta"]["mapped_count"],
                "published_prefectures": prefectures["meta"]["published_count"],
                "directory_mode": "verified_selected_snapshot" if selected_directory else "live_discovery",
                "source_mode": "archived_frozen_release" if args.release_manifest else (
                    "preserved_public_derivatives" if preserved_keys else "legacy_live_migration_mode"),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
