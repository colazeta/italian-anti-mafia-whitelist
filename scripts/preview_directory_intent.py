"""Preview one exact directory-only intent offline. No approval or release writes."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile

from white_list_archive.publishing import (
    public_national_build as build, public_national_registry as registry,
    public_snapshot as snapshot, publication_handoff as handoff,
)

ROOT = Path(__file__).resolve().parents[1]


def preview(selected_data: Path, authorities: list[str], review_document: str) -> tuple[dict, bytes]:
    """Return the proposed intent and exact CSV in memory, without exposing registry rows."""
    document = ROOT / review_document
    if (not re.fullmatch(r"docs/sources/[A-Za-z0-9_-]+\.md", review_document)
            or not document.is_file() or document.resolve() != document):
        raise ValueError("Expected an existing direct review document under docs/sources")
    if not authorities or len(set(authorities)) != len(authorities):
        raise ValueError("Expected a non-empty list of distinct authorities")
    sources = ROOT / "data/source_registry"
    if sources != build.SOURCE_REGISTRY:
        raise ValueError("Use the publishing package from this checkout")
    manifest = json.loads((ROOT / handoff.SELECTOR).read_bytes())
    snapshot.validate_manifest(manifest)
    for name, pin in manifest["files"].items():
        with (selected_data / name).open("rb") as stream:
            body = stream.read(pin["bytes"] + 1)
        snapshot.verify(body, pin, name)
        if name == "prefectures.json":
            before = json.loads(body)
        del body

    config = json.loads((ROOT / "data/publication/multi_prefecture_pilot.json").read_bytes())
    aliases = sources / "national_index_authority_aliases.csv"
    pages = sources / "verified_primary_pages.csv"
    series = sources / "source_series_inventory.csv"
    entries = build._selected_index_entries(before, aliases)
    with tempfile.TemporaryDirectory() as scratch:
        temp = Path(scratch)
        verified, inventory = build._alias_inputs(pages, series, aliases, temp)
        index = registry.build_prefecture_index(
            build._alias_publication_config(config, aliases), verified, inventory, entries=entries
        )
        after = build._canonicalise_prefecture_authority_keys(index, aliases)
        keys = {r["national_index_key"]: r["catalog_authority_key"] for r in build._read_rows(aliases)}
        changed = handoff.directory_delta(before, after, keys, build._read_rows(pages), build._read_rows(series))
        if changed != sorted(authorities):
            raise ValueError("The exact directory change does not match the requested authorities")
        csv_path = temp / "prefectures.csv"
        registry.write_prefecture_csv(after, csv_path)
        csv_bytes = csv_path.read_bytes()
    intent = dict(
        schema_version=1, baseline_manifest_sha256=handoff._digest(manifest),
        source_config_sha256=handoff._digest(config), review_document=review_document,
        mapped_authorities=changed, directory_rows_sha256=handoff._digest(after["prefectures"]),
        csv_sha256=hashlib.sha256(csv_bytes).hexdigest(),
    )
    return intent, csv_bytes


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--selected-data", type=Path, required=True)
    parser.add_argument("--authority", action="append", required=True)
    parser.add_argument("--review-document", required=True)
    options = parser.parse_args(args)
    try:
        intent, csv_bytes = preview(options.selected_data, options.authority, options.review_document)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError):
        print("Preview unavailable. Check the review path, selected files and exact mapping scope.",
              file=sys.stderr)
        return 1
    print(f"5/5 selected files verified. prefectures.csv {len(csv_bytes)} bytes, "
          f"SHA-256 {intent['csv_sha256']}", file=sys.stderr)
    print(json.dumps(intent, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
