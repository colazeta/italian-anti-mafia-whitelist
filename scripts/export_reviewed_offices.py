"""Private projection of an already released registry. No receipt access or upload."""
import hashlib
import json
import os
from pathlib import Path

FIELDS = (
    "record_locator", "name", "registered_office", "secondary_office",
    "source_status", "reference_date", "capture_sha256",
)
CONTRACT = "reviewed-offices/1"


def export(registry: Path, selector: dict, locators: set[str], target: Path) -> None:
    """Use a trusted pinned public selector and an explicit private selection."""
    raw = registry.read_bytes()
    meta = selector["files"]["registry.json"]
    digest = hashlib.sha256(raw).hexdigest()
    if digest != meta["sha256"] or len(raw) != meta["bytes"]:
        raise ValueError("Unexpected registry")
    if not locators or not all(isinstance(k, str) and k.strip() for k in locators):
        raise ValueError("Missing scope")
    selected = []
    remaining = locators.copy()
    for row in json.loads(raw)["records"]:
        key = row["record_locator"]
        if key in locators:
            if key not in remaining:
                raise ValueError("Duplicate locator")
            remaining.remove(key)
            selected.append({field: row[field] for field in FIELDS})
    if remaining:
        raise ValueError("Incomplete scope")
    payload = json.dumps({
        "contract": CONTRACT, "release": selector["release_tag"],
        "sha256": digest, "offices": selected,
    }).encode()
    with os.fdopen(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as stream:
        stream.write(payload)
