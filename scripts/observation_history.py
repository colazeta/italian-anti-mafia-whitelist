"""Private, content-addressed history. No row or identifier goes to logs."""
from collections import Counter
import gzip
from hashlib import sha256
import io
import json
import re
import subprocess

from white_list_archive.publishing import public_snapshot as snapshot
from white_list_archive.publishing.observations import OBSERVATIONS

REGGIO = ("reggio-emilia", "reggio-calabria")


def encoded(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def retain(store, family, raw):
    if not raw or len(raw) > 250_000_000 or family not in {"registry", "captures", "observations", "source", "selection"}:
        raise ValueError("Invalid history payload")
    digest = sha256(raw).hexdigest()
    key = f"history/v1/{family}/{digest}.json.gz"
    packed = gzip.compress(raw, compresslevel=4, mtime=0)
    args = dict(Bucket=store.config.bucket, Key=key)
    try:
        store.client.put_object(**args, Body=packed, IfNoneMatch="*", ContentType="application/gzip",
                                Metadata={"sha256": digest})
    except Exception as exc:
        if str(getattr(exc, "response", {}).get("Error", {}).get("Code")) not in (
                "PreconditionFailed", "412", "ObjectLockedByBucketPolicy", "10069"):
            raise
    stream = store.client.get_object(**args)["Body"]
    try:
        with gzip.GzipFile(fileobj=stream) as f:
            if f.read(len(raw)+1) != raw:
                raise ValueError("Private history readback failed")
    finally:
        stream.close()
    return digest


def registry(store, manifest):
    snapshot.validate_manifest(manifest)
    item = manifest["files"]["registry.json"]
    url = f"https://github.com/{snapshot.REPOSITORY}/releases/download/{manifest['release_tag']}/registry.json.gz"
    packed = snapshot.download(url, item["bytes"] + 65536)
    with gzip.GzipFile(fileobj=io.BytesIO(packed)) as f:
        raw = f.read(item["bytes"] + 1)
    snapshot.verify(raw, item, "registry.json")
    data = json.loads(raw)
    from white_list_archive.publishing.public_contract import validate_registry
    validate_registry(data)
    saved = retain(store, "registry", raw)
    rows = data["records"]
    counts = Counter(r["source_status"] for r in rows)
    return dict(digest=saved, rows=len(rows), authorities=len({r["authority_key"] for r in rows}),
                expired=counts["expired_observed"], updating=counts["renewal_update_in_progress"],
                renewal=counts["renewal_requested"])


def capture_index(store, state, revision):
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Missing state revision")
    refs = {}
    for key, report in state["robots"].items():
        items = []
        for url, resource in report.get("resources", {}).items():
            for event in resource.get("capture_history", []):
                if event.get("capture_id") and event.get("sha256"):
                    items.append([url, event])
        refs[key] = sorted(items, key=encoded)
    digest = retain(store, "captures", encoded(refs))
    return dict(digest=digest, roster=len(refs), with_references=sum(bool(v) for v in refs.values()),
                references=sum(map(len, refs.values())))


def dated_states(state, revision):
    yield state
    # The protected checkout carries the complete robot branch. Treat it
    # solely as a locator, never as proof or executable code.
    revs = subprocess.check_output(["git", "rev-list", "--max-count=12", "--before=2026-12-22T05:00:00Z",
                                    revision], stderr=subprocess.DEVNULL).decode().split()
    for rev in revs:
        if not re.fullmatch("[a-f0-9]{40}", rev):
            raise ValueError("Invalid revision")
        yield json.loads(subprocess.check_output(["git", "show", rev+":state.json"], stderr=subprocess.DEVNULL))


def locate(store, states):
    from white_list_archive.storage.capture_catalogue import CaptureCatalogue
    from white_list_archive.storage.catalogue_recovery import load_catalogued_capture
    found = {}
    for state in states:
        for key in REGGIO:
            if key in found:
                continue
            meta = OBSERVATIONS[key]
            source = key+"-robot-discovery"
            resource = state["robots"][key]["resources"].get(meta["url"], {})
            for event in resource.get("capture_history", []):
                stamp = event.get("captured_at")
                if event.get("sha256") != meta["sha256"] or (isinstance(stamp, str) and stamp[:10] != meta["observed_on"]):
                    continue
                try:
                    manifest, receipt = load_catalogued_capture(CaptureCatalogue(store), source_key=source,
                                                                capture_id=event["capture_id"])
                except (KeyError, ValueError, RuntimeError):
                    continue
                if (manifest["resource_url"] != meta["url"] or manifest["resolved_url"] != meta["url"]
                        or not isinstance(manifest.get("captured_at"), str) or manifest["captured_at"][:10] != meta["observed_on"]
                        or manifest["sha256"] != meta["sha256"] or manifest["byte_size"] != meta["byte_size"]):
                    continue
                raw = store.read_verified(manifest)
                if len(raw) != meta["byte_size"] or sha256(raw).hexdigest() != meta["sha256"]:
                    raise ValueError("Original mismatch")
                found[key] = dict(capture_id=event["capture_id"], catalogue_sha256=receipt["catalogue_record_sha256"])
                break
        if len(found) == len(REGGIO):
            break
    return found


def run(store, state, revision, selector, national):
    result = {}
    for name, action in (
            ("references", lambda: capture_index(store, state, revision)),
            ("baseline", lambda: registry(store, selector)),
            ("reggio", lambda: locate(store, dated_states(state, revision)))):
        try:
            result[name] = action()
        except Exception:
            result[name] = {"unverified": True}
    if all("digest" in result[k] for k in ("references", "baseline")):
        result["selection"] = retain(store, "selection", encoded(dict(
            revision=revision, snapshot=selector, national=national, evidence=result)))
    return result
