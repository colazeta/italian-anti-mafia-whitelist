"""Exact Savona company supplement. The historical worksheet alone grants no rights."""
from contextlib import redirect_stderr, redirect_stdout
import json
import logging
import os
from pathlib import Path
import re
from urllib.error import HTTPError

import savona_national_review as national
from white_list_archive.publishing import companies, documentary_depth as depth, presences
from white_list_archive.publishing.official_names import FIELDS
from white_list_archive.publishing.public_artifact import index_summary
from white_list_archive.publishing.public_snapshot import REPOSITORY

STEM = "savona-2026-12-23"
# Entire derivative decision, including document hash and the authenticated job receipt.
AUTHORIZED = "4906977724d66089f291371e60768d22dfc99f4bceb3da7cf16305f28f1771e1"
REPO = "https://github.com/" + REPOSITORY


def load(root, reviews):
    path = root / "supplements" / (STEM + ".json")
    note = path.with_suffix(".md")
    if path.parent.is_symlink() or path.is_symlink() or note.is_symlink():
        raise ValueError("Unexpected Savona decision path")
    if not path.exists() and not note.exists():
        return None
    if not path.is_file() or not note.is_file():
        raise ValueError("Incomplete Savona supplement decision")
    raw = path.read_bytes()
    if companies.digest(raw) != AUTHORIZED:
        raise ValueError("Unreviewed Savona decision")
    decision = json.loads(raw)
    report = decision["savona_national_review"]
    text = note.read_bytes()
    pair = reviews.get(depth.SAVONA_INDEX_SHA)
    receipt = root / "review_receipts" / path.name
    if (not receipt.is_file() or receipt.is_symlink() or not pair or pair[0].stem != STEM
            or pair[1]["trial_sha256"] != depth.SAVONA_TRIAL
            or presences.PARTIAL.get(STEM) != (depth.SAVONA_TRIAL, {"savona-listed": 134, "savona-applicants": 0})):
        raise ValueError("Inactive Savona edition")
    if (set(decision) != {"decision", "review_sha256", "proof_url", "proof_revision", "trial_sha256", "original_sha256",
                          "proof_attempt", "savona_national_review"}
            or decision["proof_attempt"] != 1
            or decision["decision"] != "company_index_and_github_copy_only"
            or decision["review_sha256"] != companies.digest(text)
            or decision["trial_sha256"] != depth.SAVONA_TRIAL
            or decision["original_sha256"] != depth.SAVONA_INDEX_SHA
            or report["proposal_sha256"] != national.PROPOSAL[1]
            or report["baseline_sha256"] != national.INDEX[1]
            or report["selection_sha256"] != national.SELECTION[1]
            or report["minimal_sha256"] != national.MINIMAL[1]
            or not re.fullmatch("[a-f0-9]{40}", decision["proof_revision"])
            or decision["proof_revision"].encode() not in text
            or not re.fullmatch(re.escape(REPO) + r"/actions/runs/[0-9]+/job/[0-9]+", decision["proof_url"])
            or decision["proof_url"].encode() not in text):
        raise ValueError("Unbound Savona decision")
    for key in ("savona_candidate", "national_candidate"):
        proof = report[key]
        if (not re.fullmatch("[a-f0-9]{64}", proof["sha256"]) or proof["sha256"].encode() not in text
                or type(proof["bytes"]) is not int or not 0 < proof["bytes"] <= 100_000_000):
            raise ValueError("Unbound Savona proof")
    return Supplement(pair, decision)


class Supplement:
    def __init__(self, pair, decision):
        self.pair = pair
        self.revision = decision["proof_revision"]
        self.report = decision["savona_national_review"]
        self.local = self.report["savona_candidate"]
        self.result = self.report["national_candidate"]
        self.sha = self.local["sha256"]

    def checked(self, body):
        national._check(body, (self.local["bytes"], self.sha))
        pair = json.loads(body)
        if companies.encode(pair) != body or companies.encode(index_summary(pair)) != companies.encode(self.local):
            raise ValueError("Incorrect Savona derivative")
        entries = []
        original = []
        for group in pair["series"]:
            rows = []
            for row in group["rows"]:
                if "source_name" in row:
                    entries.append([group["key"], group["date"], row])
                    row = dict({k: v for k, v in row.items() if k not in FIELDS}, name="")
                rows.append(row)
            original.append(dict(group, rows=sorted(rows, key=companies.encode)))
        if companies.summary(dict(pair, series=original))["sha256"] != depth.SAVONA_INDEX_SHA:
            raise ValueError("Unexpected Savona preimage")
        national._check(companies.encode(sorted(entries, key=companies.encode)), national.PROPOSAL)
        return entries

    def fetch(self):
        from company_index import read_release
        url = f"{REPO}/releases/download/companies-{self.sha}/{self.sha}.json"
        return self.checked(read_release(url, self.local["bytes"]))

    def missing(self):
        try:
            self.fetch()
        except HTTPError as exc:
            if exc.code != 404:
                raise
            return True
        return False

    def selection(self):
        """Recheck the local 188-series selection independently in both release jobs."""
        body = presences.exports(self.pair[0].parent.parent)["presenze.json"]
        national._check(body, national.SELECTION)
        return json.loads(body)

    def _replay(self):
        from company_index import restore_edition_names
        from company_review import at_revision
        at_revision(Path("scripts/savona_national_review.py"), self.revision)
        selection = self.selection()
        from replay_companies import _verified_pair
        registry, projection = _verified_pair(*self.pair)
        stats = restore_edition_names(projection, registry["records"], set(depth.SAVONA_COUNTS))
        if stats != {"restored": 51}:
            raise ValueError("Savona replay mismatch")
        body = companies.encode(projection)
        entries = self.checked(body)
        baseline = national._read("companies.json", national.INDEX)
        report = national.review(baseline, json.loads(baseline), selection, entries)
        if companies.encode(report) != companies.encode(self.report):
            raise ValueError("Savona national comparison mismatch")
        return body

    def prepare(self, directory):
        if not self.missing():
            return 0
        prior = logging.root.manager.disable
        try:
            logging.disable(logging.CRITICAL)
            with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
                body = self._replay()
        except (Exception, SystemExit):
            raise ValueError("Protected Savona replay unavailable") from None
        finally:
            logging.disable(prior)
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (directory / (self.sha + ".json")).open("xb") as target:
            target.write(body)
        return 1

    def apply(self, data, selection, minimal, preview):
        national._check(companies.encode(data), national.INDEX)
        national._check(companies.encode(selection), national.SELECTION)
        national._check(minimal, national.MINIMAL)
        try:
            entries = self.fetch()
        except HTTPError as exc:
            if not preview or exc.code != 404:
                raise
            return data
        updated = national._replace(data, entries)
        if companies.encode(index_summary(updated)) != companies.encode(self.result):
            raise ValueError("Unexpected national delivery")
        return updated
