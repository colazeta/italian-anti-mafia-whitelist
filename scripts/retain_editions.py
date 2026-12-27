"""Preserve the complete selected series before projection, including partial releases."""
from contextlib import redirect_stdout, redirect_stderr
import logging
import os
import json

from observation_history import encoded, retain


def preserve(store, path, pin, registry):
    keys = set(json.loads(path.read_bytes())["changes"])
    rows = [r for r in registry["records"] if r["source_key"] in keys]
    if not keys or {r["source_key"] for r in rows} != keys:
        raise ValueError("Incomplete edition")
    digest = retain(store, "observations", encoded(dict(
        trial=path.stem, decision=pin, records=rows)))
    return dict(digest=digest, rows=len(rows), series=len(keys),
                expired=sum(r["source_status"] == "expired_observed" for r in rows),
                updating=sum(r["source_status"] == "renewal_update_in_progress" for r in rows))


def run():
    from company_index import reviews
    from replay_companies import _verified_pair
    from white_list_archive.publishing.presences import PARTIAL, SELECTION
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    config = StoreConfig.from_env()
    store = EvidenceStore(client_for(config), config)
    expected = set(PARTIAL) | set(SELECTION)
    saved = {}
    for path, pin in reviews().values():
        if path.stem in expected:
            registry, _ = _verified_pair(path, pin)
            saved[path.stem] = preserve(store, path, pin, registry)
    if set(saved) != expected or not saved:
        raise ValueError("Missing selected edition")
    return dict(index=retain(store, "selection", encoded(saved)), editions=len(saved),
                **{k: sum(v[k] for v in saved.values()) for k in ("rows", "series", "expired", "updating")})


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            result = run()
    except (Exception, SystemExit):
        raise SystemExit("Selected history unavailable") from None
    print(json.dumps(dict(retained_editions=result)))
