"""Milano only. Report the exact read result separately from every other edition."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import fiscal_milano_changes as changes
import fiscal_originals as national
from review_current_holds import _trusted as trust
from white_list_archive.storage.capture_catalogue import CaptureCatalogue
from white_list_archive.storage.catalogue_recovery import load_catalogued_capture

KEY = "milano-combined"
URL = "https://whitelist.prefmi.it/elenco/elenco.php"
MARKER = "[milano-recovery]"
PLAN = "6be8877294c830206b5449e8e1cfaf18f92c87b928ff351b7e5a8811643f8a38"
HISTORY = "72b566cb12f32e129f54d89e0010eedaac834936f496f9a0326e1bae9fa26613"
PINS = changes.PINS
TARGETS = {"sep27": 0, "current": -1}
ERRORS = {"key_not_found", "access_denied", "unavailable", "transport", "integrity_hold"}
FIXED = dict(scope="milano_original_v1", selection=national.SELECTION, index=national.INDEX,
             plan=PLAN, writes=0, publications=0, substitutions=0)
require = national.require


def _fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _targets():
    require(_fingerprint(PINS) == PLAN)
    selected = national.selection()[KEY]
    config = national._configs()[KEY]
    size, digest = PINS["selected"]
    require(national.LEGACY[KEY] == (digest, size))
    for record in (selected, config):
        require(record["authority_key"] == "milano" and record["source_key"] == KEY
                and record["population_scope"] == "listed_and_applicant"
                and record["sha256"] == digest and record["reference_date"] == "2026-09-21")
    require(selected["date_basis"] == "observation" and selected["digest_basis"] == "raw"
            and selected["presences"] == config["expected_source_rows"] == 2611
            and config["expected_sector_rows"] == 4205 and config["resource_url"] == URL)
    resource = national._index()["milano"]["resources"][URL]
    history = resource["capture_history"]
    require(resource["resolved_url"] == URL and _fingerprint(history) == HISTORY)
    targets = {name: history[i] for name, i in TARGETS.items()}
    for key, row in targets.items():
        require(row["source_key"] == KEY and row["sha256"] == PINS[key][1] and row["capture_id"])
    return targets


def _failure(exc):
    # A generic HTTP 404, lack of GetObject, an incomplete body and catalogue errors
    # are not equivalent to the provider reporting NoSuchKey on this precise GET.
    if isinstance(exc, ValueError):
        return "integrity_hold"
    if isinstance(exc, (ConnectionError, TimeoutError)):
        return "transport"
    try:
        from botocore.exceptions import ClientError, ConnectionError as StorageConnectionError, HTTPClientError
        if isinstance(exc, (StorageConnectionError, HTTPClientError)):
            return "transport"
        if isinstance(exc, ClientError) and exc.operation_name == "GetObject":
            status = exc.response["ResponseMetadata"]["HTTPStatusCode"]
            code = exc.response["Error"]["Code"]
            if type(status) is int and status == 404 and code == "NoSuchKey":
                return "key_not_found"
            if type(status) is int and status == 403 and code == "AccessDenied":
                return "access_denied"
    except Exception:
        pass
    return "unavailable"


def _read(store, key):
    size, digest = PINS[key]
    try:
        value = store.read_verified(dict(sha256=digest, byte_size=size))
    except Exception as exc:
        return _failure(exc), None
    if type(value) is not bytes or len(value) != size or sha256(value).hexdigest() != digest:
        return "integrity_hold", None
    return "verified", value


def _catalogue(store, key, entry):
    try:
        manifest, receipt = load_catalogued_capture(
            CaptureCatalogue(store), source_key=KEY, capture_id=entry["capture_id"])
        size, digest = PINS[key]
        for item in (manifest, receipt):
            require(item["source_key"] == KEY and item["capture_id"] == entry["capture_id"]
                    and item["sha256"] == digest and type(item["byte_size"]) is int and item["byte_size"] == size)
        require(manifest["resource_url"] == manifest["resolved_url"] == URL and manifest["http_status"] == 200)
        # The earliest index has no clock, status, format or size. Do not copy
        # those from the next observation. Require the complete private manifest.
        for field in ("http_status", "byte_size", "content_type", "reference_date", "captured_at"):
            if key == "current" or entry[field] is not None:
                require(manifest[field] == entry[field])
        return "verified"
    except Exception as exc:
        return _failure(exc)


def _offline(folder, registry):
    # Closed filenames, no operator-supplied paths or provider environment.
    inputs = {k: (folder / k).read_bytes() for k in PINS if (folder / k).is_file()}
    return changes.review(inputs, registry=registry)


def _safe(result):
    try:
        require(type(result) is dict and result.keys() == FIXED.keys() | {"objects", "receipts", "review"})
        require(all(type(result[k]) is type(v) and result[k] == v for k, v in FIXED.items()))
        for key, names in (("objects", PINS), ("receipts", TARGETS)):
            statuses = result[key]
            require(type(statuses) is dict and statuses.keys() == names.keys())
            require(all(v in ERRORS | {"verified"} for v in statuses.values()))
        review = result["review"]
        if review is None:
            return True
        require(changes.safe_for_log(review))
        # Never pass another edition as the selected original. Never copy a
        # count from an absent or rejected document into the comparison.
        for key, state in result["objects"].items():
            require((state == "verified") == (review["versions"][key]["state"] != "missing"))
        return True
    except Exception:
        return False


def complete(result):
    """Completion of this diagnostic only. #1046 still requires the selected bytes."""
    if not _safe(result) or not result["review"]:
        return False
    for key, status in result["objects"].items():
        if status != "verified" and (key in TARGETS or status != "key_not_found"):
            return False
    return (set(result["receipts"].values()) == {"verified"}
            and result["review"]["registry"] == "verified" and changes.complete(result["review"]))


def run(store, registry):
    targets = _targets()
    statuses = {}
    with TemporaryDirectory() as area:
        folder = Path(area)
        for key in PINS:
            statuses[key], raw = _read(store, key)
            if raw is not None:
                (folder / key).write_bytes(raw)
        receipts = {key: _catalogue(store, key, entry) for key, entry in targets.items()}
        result = dict(FIXED, objects=statuses, receipts=receipts, review=None)
        try:
            review = national._offline([__file__, "--compare", str(folder), str(registry)], folder)
            candidate = dict(result, review=review)
            if _safe(candidate):
                return candidate
        except (Exception, SystemExit):
            pass
        return result


def _trusted():
    if not trust(MARKER) or os.getenv("GITHUB_REPOSITORY") != national.REPO:
        return False
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    message = event["head_commit"]["message"]
    return (event["repository"]["full_name"] == national.REPO and event["ref"] == "refs/heads/main"
            and event["after"] == os.environ["GITHUB_SHA"] and message.count(MARKER) == 1
            and message.split().count(MARKER) == 1 and national.MARKER not in message
            and subprocess.check_output(["git", "rev-parse", "HEAD"], timeout=10).decode().strip() == event["after"])


def main(args):
    saved = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            if len(args) == 3 and args[0] == "--compare":
                result = _offline(Path(args[1]), Path(args[2]))
                require(changes.safe_for_log(result))
                prefix, ok = "", True
            elif not args and _trusted():
                from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
                registry = Path(os.environ["RUNNER_TEMP"]) / "selected" / "registry.json"
                require(registry.is_file() and registry.stat().st_size == changes.REGISTRY[0])
                cfg = StoreConfig.from_env()
                result = run(EvidenceStore(client_for(cfg), cfg), registry)
                require(_safe(result))
                prefix, ok = "Milano original ", complete(result)
            else:
                return 1
            text = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
            require(len(text) <= 8192)
        print(prefix + text)
        return int(not ok)
    except (Exception, SystemExit):
        print("Milano diagnostic unavailable")
        return 1
    finally:
        logging.disable(saved)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
