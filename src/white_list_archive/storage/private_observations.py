"""Immutable private byte retention shared by history and archive ingestion."""
import gzip
from hashlib import sha256
import json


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


def save_snapshot(store, payload):
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False,
                     separators=(",", ":")).encode()
    return retain(store, "observations", raw)
