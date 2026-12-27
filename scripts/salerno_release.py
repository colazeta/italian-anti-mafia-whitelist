"""Reproduce the reviewed Salerno projection. No evidence or parser output in logs."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import logging
from pathlib import Path
import subprocess
import sys
import tempfile

from white_list_archive.publishing import companies
from white_list_archive.publishing.documentary_depth import SALERNO_SHA, SALERNO_BYTES, SALERNO_INPUTS


def offline(root):
    import depth_replay as replay
    import depth_salerno
    parts = [replay.tables._read(root / f"{i:03d}.bin", replay.tables.LIMIT) for i in range(136)]
    replay.verify_order("salerno", parts, json.loads(replay.tables._read(root / "urls.json", 16384)))
    sectors, pages = parts[55:65], parts[2:55]
    replay.require(replay.bundle(sectors) == SALERNO_INPUTS["listed"]
                   and replay.bundle(pages) == SALERNO_INPUTS["applicant"])
    positions = []
    result = depth_salerno.review(sectors, pages, positions=positions, spacing=True, contextual=True)
    replay.require((result["listed"], result["applicant"]) == (696, 352))
    raw = companies.encode(sorted(positions, key=companies.encode))
    replay.require(len(raw) == SALERNO_BYTES and companies.digest(raw) == SALERNO_SHA)
    (root / "projection.json").write_bytes(raw)


def reproduce():
    import depth_replay as replay
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        config = replay.StoreConfig.from_env()
        store = replay.EvidenceStore(replay.client_for(config), config)
        proof = replay.receipts("salerno")
        with ThreadPoolExecutor(max_workers=4) as pool:
            urls = list(pool.map(lambda item: replay.restore(store, root, item), enumerate(proof)))
        replay.tables._save(root / "urls.json", json.dumps(urls).encode())
        subprocess.run([sys.executable, __file__, folder], env={"PYTHONUTF8": "1"},
                       capture_output=True, timeout=300, check=True)
        return replay.tables._read(root / "projection.json", SALERNO_BYTES)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            offline(Path(sys.argv[1]))
    except Exception:
        sys.exit(1)
