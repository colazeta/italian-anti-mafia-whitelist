"""Reproduce the candidate identity graph over reviewed first-parent selections."""

import gzip
import io
import json
import os
import subprocess
from pathlib import Path

from white_list_archive.publishing import public_snapshot
from white_list_archive.semantic.identity_panel import audit

SELECTOR = "data/publication/public_snapshot.json"


def git(*args):
    return subprocess.check_output(["git", *args]).strip()


def approved_history():
    if git("rev-parse", "--is-shallow-repository") != b"false":
        raise ValueError("Full first-parent history required")
    revisions = (
        git("log", "--first-parent", "--format=%H", "--", SELECTOR)
        .decode()
        .splitlines()
    )
    if not revisions:
        raise ValueError("Historical selections not found")
    seen = set()
    for rev in revisions:
        selector = json.loads(git("show", rev + ":" + SELECTOR))
        public_snapshot.validate_manifest(selector)
        item = selector["files"]["registry.json"]
        if item["sha256"] in seen:
            continue
        seen.add(item["sha256"])
        tag = selector["release_tag"]
        print("Checking national selection", len(seen), tag, flush=True)
        url = f"https://github.com/{public_snapshot.REPOSITORY}/releases/download/{tag}/registry.json.gz"
        packed = public_snapshot.download(url, item["bytes"] + 65536)
        with gzip.GzipFile(fileobj=io.BytesIO(packed)) as stream:
            raw = stream.read(item["bytes"] + 1)
        public_snapshot.verify(raw, item, "registry.json")
        yield selector, raw
        del raw, packed


def main():
    stream = approved_history()
    first = next(stream)
    if (
        first[0]["files"]["registry.json"]
        != json.loads(Path(SELECTOR).read_bytes())["files"]["registry.json"]
    ):
        raise ValueError("History does not start with the reviewed selection")
    from itertools import chain

    reports = {}
    reports["selected"] = audit([first])
    print(
        "Selected identity counts",
        json.dumps(reports["selected"], sort_keys=True),
        flush=True,
    )
    reports["historical"] = audit(chain([first], stream), selected=reports["selected"])
    print(
        "Historical identity counts", json.dumps(reports["historical"], sort_keys=True)
    )
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
            print(
                "### Corporate candidate links by reviewed scope\n\n```json", file=out
            )
            print(json.dumps(reports, indent=2, sort_keys=True), file=out)
            print(
                "```\nThe historical scope includes the selected rows. Each version counts once. Candidate keys do not certify legal identity.",
                file=out,
            )


if __name__ == "__main__":
    main()
