"""Private acquisition proposals. No network, archive, parser or real company data."""

import json
from copy import deepcopy
from hashlib import sha256
from unittest import TestCase

from white_list_archive.acquisition import changed_pins as pins

REVISION = "d" * 40
REVIEW = (
    "https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/10/job/20"
)
PAGE = "https://prefettura.interno.gov.it/it/prefetture/demo/evidenza/white-list"
FILES = "https://prefettura.interno.gov.it/sites/default/files/1/2026-12/"
TIME = "2026-12-26T11:00:00+00:00"


def digest(obj):
    return sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def fixture():
    item = dict(
        authority="demo",
        pages=1,
        expected=1,
        links=dict(listed=1, applicant=1),
        status="distinct_labelled_pair",
        intake=dict(status="review_pins"),
        verified={},
    )
    robot = dict(
        authority_key="demo",
        sources=[],
        landing_pages=[PAGE],
        population_mapping_reviewed=False,
        allowed_hosts=["prefettura.interno.gov.it"],
        capture_bindings=[],
    )
    snapshot = dict(
        authority_key="demo",
        population_mapping_reviewed=False,
        status="changed",
        checked_at=TIME,
        last_successful_check_at=TIME,
        resources={},
    )
    links = {}
    for i, role in enumerate(("listed", "applicant")):
        prior = dict(
            authority_key="demo",
            population_scope=role,
            source_key="demo-" + role,
            landing_url=PAGE,
            url=FILES + f"old{i}.pdf",
            byte_size=10,
            sha256="ab"[i] * 64,
            review_url=REVIEW + "1",
        )
        robot["capture_bindings"].append(prior)
        # One role changes. The other must still have a current independent discovery.
        url, value = (
            (FILES + "new.pdf", "c" * 64) if i == 0 else (prior["url"], prior["sha256"])
        )
        head = dict(byte_size=10, sha256=value, content_type="application/pdf")
        receipt = dict(
            head, source_key="demo-robot-discovery", http_status=200, capture_id=str(i)
        )
        snapshot["resources"][url] = dict(
            head,
            role="candidate",
            source_keys=[],
            resolved_url=url,
            last_checked_at=TIME,
            archived_sha256=value,
            capture_ids=[str(i)],
            capture_history=[receipt],
        )
        item["verified"][role] = [value]
        links[url] = role
    snapshot.update(
        discovered_documents=list(reversed(links)), captured_urls=list(links)
    )
    return item, robot, snapshot, links


class TestChangedPins(TestCase):
    def test_digest_round_trip_keeps_roles_and_does_not_mutate_evidence(self):
        args = fixture()
        frozen = deepcopy(args)
        result = pins.review(*args, REVISION, digest)
        self.assertRegex(result, "^[0-9a-f]{64}$")
        rows = pins.reproduce(args[1], args[2], REVISION, result, REVIEW, digest)
        expected = [dict(p, review_url=REVIEW) for p in args[1]["capture_bindings"]]
        expected[0].update(url=FILES + "new.pdf", sha256="c" * 64)
        self.assertEqual(rows, expected)
        self.assertEqual(args, frozen)

    def test_no_proposal_for_incomplete_or_conflicting_evidence(self):
        for case in (
            "selected",
            "new",
            "successor",
            "html",
            "many",
            "missing",
            "ambiguous",
            "duplicate",
            "opposite",
            "sha",
            "unchanged",
            "wrong_source",
            "stale",
            "old_receipt",
            "redirect",
            "external",
            "wrong_mime",
            "failed",
            "detached",
            "unverified",
            "extra",
        ):
            with self.subTest(case=case):
                item, robot, state, links = fixture()
                old = robot["capture_bindings"][0]
                url = FILES + "new.pdf"
                doc = state["resources"][url]
                if case == "selected":
                    robot["sources"] = [old]
                if case == "new":
                    item["intake"]["status"] = "not_enrolled"
                if case == "successor":
                    old["replaces_sha256"] = "e" * 64
                if case == "html":
                    old["url"] = PAGE
                if case == "many":
                    robot["landing_pages"].append(PAGE + "-second")
                if case == "missing":
                    item["verified"]["listed"] = []
                if case == "ambiguous":
                    item["status"] = "ambiguous"
                if case == "duplicate":
                    del links[url]  # repeated anchors never enter the unique link map
                if case == "opposite":
                    old["sha256"] = "b" * 64
                if case == "sha":
                    doc["archived_sha256"] = "d" * 64
                if case == "unchanged":
                    old.update(url=url, sha256="c" * 64)
                if case == "wrong_source":
                    doc["capture_history"][0]["source_key"] = "other-robot-discovery"
                if case == "stale":
                    doc["last_checked_at"] = "previous"
                if case == "old_receipt":
                    doc["capture_ids"] = ["previous"]
                if case == "redirect":
                    doc["resolved_url"] = PAGE
                if case == "external":
                    robot["allowed_hosts"] = ["example.org"]
                if case == "wrong_mime":
                    doc["content_type"] = "text/html"
                if case == "failed":
                    state["last_successful_check_at"] = "previous"
                if case == "detached":
                    state["captured_urls"].remove(url)
                if case == "unverified":
                    item["verified"]["listed"] = ["e" * 64]
                if case == "extra":
                    state["discovered_documents"].append(FILES + "other.pdf")
                self.assertIsNone(
                    pins.review(item, robot, state, links, REVISION, digest)
                )

    def test_reproduction_rejects_changed_baseline_or_verification_job(self):
        item, robot, state, links = fixture()
        result = pins.review(item, robot, state, links, REVISION, digest)
        for revision, fingerprint, job in (
            (REVISION, result, "https://example.org"),
            ("e" * 40, result, REVIEW),
            (REVISION, "f" * 64, REVIEW),
        ):
            with self.assertRaises(ValueError):
                pins.reproduce(robot, state, revision, fingerprint, job, digest)
        robot["capture_bindings"][0]["sha256"] = "e" * 64
        with self.assertRaises(ValueError):
            pins.reproduce(robot, state, REVISION, result, REVIEW, digest)
