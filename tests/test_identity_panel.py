"""Synthetic full contracts only, including competing versions and repeated imports."""

import json
import unittest
from collections import Counter

from white_list_archive.publishing import companies, public_snapshot
from white_list_archive.semantic.identity_panel import audit, build_panel, changes

FIRST = "01234567897"
SECOND = "00234567899"
KEY = b"\x01" * 32


def fixture(*rows, day="2026-03-01", tag="one", authority="a", digest="a" * 64):
    source = {
        "authority_key": authority,
        "register_key": "main",
        "source_key": "a-listed",
        "population_scope": "listed",
        "reference_date": day,
    }
    records = [
        {
            **source,
            "name": "Test Servizi SRL",
            "authority_name": "Prefettura di Test",
            "source_page_url": "https://prefettura.interno.gov.it/it/test",
            "record_locator": f"synthetic-location-{i}",
            "source_row_ordinal": i,
            "source_status": "listed",
            "capture_sha256": digest,
            "identifier_field_raw": FIRST,
            "identifiers": [FIRST],
            **row,
        }
        for i, row in enumerate(rows or [{}], 1)
    ]
    n = len(records)
    authorities = Counter(r["authority_key"] for r in records)
    registers = Counter(r["register_key"] for r in records)
    sources = {
        r["source_key"]: {
            **{k: r[k] for k in source},
            "sha256": r["capture_sha256"],
        }
        for r in records
    }
    meta = {
        "authority_counts": authorities,
        "authority_count": len(authorities),
        "register_counts": registers,
        "register_count": len(registers),
        "source_count": len(sources),
        "record_count": n,
        "status_counts": {"listed": n},
        "sources": list(sources.values()),
    }
    raw = companies.encode({"meta": meta, "records": records})
    spec = {"bytes": len(raw), "sha256": companies.digest(raw)}
    return {
        "schema_version": 1,
        "repository": public_snapshot.REPOSITORY,
        "release_tag": "public-data-" + tag,
        "files": {name: spec for name in public_snapshot.FILES},
    }, raw


def cohort(total, shared):
    numbers = (f"1234567{i:04d}" for i in range(1000))
    valid = (n for n in numbers if companies.valid_number(n))
    rows = []
    for _ in range(total):
        number = next(valid)
        rows.append({"identifiers": [number], "identifier_field_raw": number})
    return rows + [
        dict(row, authority_key="b", source_key="b-listed", capture_sha256="b" * 64)
        for row in rows[:shared]
    ]


class IdentityTests(unittest.TestCase):
    def test_numeric_candidate_and_no_inference(self):
        registry = fixture(
            {},
            {
                "identifier_field_raw": "P.IVA " + SECOND,
                "identifiers": [{"raw_value": SECOND}],
            },
            {"identifier_field_raw": "", "identifiers": []},
            {"identifier_field_raw": SECOND, "identifiers": [FIRST]},
            {"identifiers": [FIRST, SECOND]},
            {"identifier_field_raw": "01234567890", "identifiers": ["01234567890"]},
            {"identifiers": [{"raw_value": FIRST, "candidate_schemes": ["OTHER"]}]},
        )
        panel = build_panel([registry], KEY)
        self.assertEqual(panel["summary"]["distinct_keys"], 2)
        self.assertEqual(
            panel["summary"]["decisions"],
            {
                "candidate_link": 2,
                "missing": 1,
                "multiple_identifiers": 1,
                "unconfirmed_raw": 1,
                "invalid_or_out_of_scope": 1,
                "unverified_scheme": 1,
            },
        )
        for value in (FIRST, SECOND, "Test Servizi", "synthetic-location"):
            self.assertNotIn(value, json.dumps(panel))
        safe = audit([registry])
        self.assertNotIn("WL1_", json.dumps(safe))
        self.assertIsNone(safe["linked_rows"])
        self.assertEqual(safe["decisions"], {})

    def test_raw_only_even_valid_is_not_a_link(self):
        fields = [
            FIRST,
            "CF: " + FIRST,
            "----",
            FIRST + " " + SECOND,
            "00000000000",
            "AA" * 8,
            "UNKNOWN",
        ]
        registry = fixture(
            *({"identifier_field_raw": s, "identifiers": []} for s in fields)
        )
        summary = build_panel([registry], KEY)["summary"]
        self.assertEqual(summary["raw_only_rows"], len(fields))
        self.assertEqual(len(summary["raw_only"]), len(fields))
        self.assertEqual(summary["linked_rows"], 0)

    def test_history_deduplication_key_stability_and_reversal(self):
        first = fixture()
        later = fixture(day="2026-03-11", tag="two")
        conflict = fixture({"name": "Other Servizi SRL"}, day="2026-03-20", tag="three")
        history = build_panel([later, first, first], KEY)
        self.assertEqual(history, build_panel([first, later], KEY))
        self.assertEqual(history["summary"]["repeated_same_series"], 1)
        self.assertEqual(history["summary"]["observations"], 2)
        self.assertEqual(len({e["study_id"] for e in history["edges"]}), 1)
        revised = build_panel([first, later, conflict], KEY)
        self.assertEqual(revised["summary"]["decisions"], {"name_or_form_conflict": 3})
        self.assertEqual(
            changes(history, revised),
            [
                {"before": x["after"], "after": x["before"]}
                for x in changes(revised, history)
            ],
        )
        self.assertEqual(len({e["review_group"] for e in revised["edges"]}), 1)
        self.assertTrue(
            all(e["review_group"] and not e["study_id"] for e in revised["edges"])
        )
        other = build_panel([first], b"a" * 32)
        self.assertNotEqual(
            other["edges"][0]["study_id"], history["edges"][0]["study_id"]
        )
        with self.assertRaises(ValueError):
            changes(other, history)

    def test_competing_editions_and_binding(self):
        first = fixture()
        alternative = fixture({"registered_office": "Revised"}, tag="two")
        report = build_panel([first, alternative], KEY)
        self.assertEqual(report["summary"]["decisions"], {"competing_editions": 2})
        for cases in (
            [],
            [(first[0], alternative[1])],
            [first, fixture(authority="other", tag="two")],
        ):
            with self.assertRaises(ValueError):
                build_panel(cases, KEY)
        with self.assertRaises(ValueError):
            build_panel([first], b"bad")

    def test_geography_and_time_are_independent_and_preserve_multiplicity(self):
        first = fixture(
            {},
            {},
            {"source_key": "a-other", "register_key": "other"},
            {"source_key": "b-listed", "authority_key": "b"},
            {
                "source_key": "b-listed",
                "authority_key": "b",
                "identifier_field_raw": SECOND,
                "identifiers": [SECOND],
            },
        )
        once = build_panel([first, first], KEY)["summary"]
        self.assertEqual(once["distinct_keys"], 2)
        self.assertEqual(once["multi_authority_keys"], 1)
        self.assertEqual(once["multi_authority_rows"], 4)
        self.assertEqual(once["repeated_same_series"], 0)
        self.assertEqual(once["repeated_same_series_rows"], 0)
        later = fixture(day="2026-03-11", tag="later")
        history = build_panel([first, later, first], KEY)["summary"]
        self.assertEqual(history["multi_authority_rows"], 5)
        self.assertEqual(history["repeated_same_series"], 1)
        self.assertEqual(history["repeated_same_series_rows"], 3)
        local = fixture({}, {"source_key": "a-other", "register_key": "other"})
        self.assertEqual(build_panel([local], KEY)["summary"]["multi_authority_keys"], 0)

    def test_conflicts_and_competing_editions_cannot_support_links(self):
        one = fixture()
        other = fixture({"source_key": "b-listed", "authority_key": "b"}, tag="two")
        for revision in (
            fixture({"registered_office": "Updated"}, tag="revision"),
            fixture({"name": "Other Servizi SRL"}, day="2026-04-04", tag="revision"),
        ):
            summary = build_panel([one, other, revision], KEY)["summary"]
            for name in (
                "multi_authority_keys",
                "multi_authority_rows",
                "repeated_same_series",
                "repeated_same_series_rows",
            ):
                self.assertEqual(summary[name], 0)

    def test_hide_small_keys_complements_and_extra_multiplicity_together(self):
        rows = cohort(30, 10)
        for trial in (
            cohort(30, 9),  # rare group even with 18 rows
            cohort(19, 10),  # rare complementary keys
            rows + [rows[0]],  # one extra row in the cross-authority group
            rows + [rows[15]],  # one extra row outside that group
        ):
            result = audit([fixture(*trial)])
            self.assertIsNone(result["multi_authority_keys"])
            self.assertIsNone(result["multi_authority_rows"])
        self.assertEqual(audit([fixture(*rows)])["multi_authority_keys"], 10)
        # A rare residue would be disclosed by linked_rows minus distinct_keys.
        self.assertIsNone(audit([fixture(*cohort(30, 1))])["distinct_keys"])

    def test_history_hides_small_gains_losses_and_differences_of_complements(self):
        rows = cohort(50, 20)
        first = fixture(*rows, *([{"identifiers": [], "identifier_field_raw": ""}] * 10))
        selected = audit([first])
        self.assertEqual(selected["multi_authority_keys"], 20)
        for batch, keys in (
            ([rows[20]], 21),
            ([dict(rows[0], name="Other Servizi SRL")], 19),
            (rows[20:30] + [cohort(51, 0)[50]], 30),
        ):
            other = fixture(
                *(dict(row, source_key="c-listed", authority_key="c") for row in batch),
                tag="other",
            )
            samples = [first, other]
            actual = build_panel(samples, KEY)["summary"]
            self.assertEqual(actual["multi_authority_keys"], keys)
            protected = audit(samples, selected=selected)
            self.assertIsNone(protected["multi_authority_keys"])
            self.assertIsNone(protected["multi_authority_rows"])
        with self.assertRaises(ValueError):
            audit(samples, selected=protected)

    def test_joint_residual_requires_secondary_suppression(self):
        rows = cohort(90, 0)
        # Ten linked keys in both groups, ten repeated within one authority.
        prior = fixture(*rows[:10], *rows[20:30], day="2026-02-01", tag="prior")
        for extra in (0, 10):
            first = fixture(*cohort(60, 20), *rows[40 : 40 + extra])
            # The extra row is small by itself, or only by comparison to first.
            additional = rows[30:40] + rows[60:] + [rows[60]]
            third = fixture(
                *(dict(r, source_key="c-listed", authority_key="c") for r in additional),
                tag="third",
            )
            history = audit([first, prior, third], selected=audit([first]))
            self.assertEqual(history["repeated_same_series"], 20)
            self.assertEqual(history["repeated_same_series_rows"], 40)
            self.assertIsNone(history["multi_authority_keys"])
            self.assertIsNone(history["multi_authority_rows"])

    def test_multi_document_fingerprint_is_preserved(self):
        manifest, raw = fixture()
        registry = json.loads(raw)
        for prefix in ("bundle:", "unknown:"):
            token = prefix + "b" * 64
            registry["meta"]["sources"][0]["sha256"] = token
            registry["records"][0]["capture_sha256"] = token
            raw = companies.encode(registry)
            manifest["files"]["registry.json"] = {
                "bytes": len(raw),
                "sha256": companies.digest(raw),
            }
            if prefix == "bundle:":
                panel = build_panel([(manifest, raw)], KEY)
                self.assertEqual(panel["editions"][0]["capture_sha256"], token)
            else:
                with self.assertRaisesRegex(ValueError, "fingerprint"):
                    build_panel([(manifest, raw)], KEY)

    def test_scoped_name_variants_only_on_linked_edges(self):
        first = fixture()
        later = fixture({"name": "TEST SERVIZI S.R.L."}, day="2026-04-01", tag="later")
        panel = build_panel([first, later], KEY)
        self.assertEqual(panel["summary"]["keys_with_name_variants"], 1)
        self.assertEqual(len({e["alias_ref"] for e in panel["edges"]}), 2)
        same_name = build_panel(
            [fixture({}, {"identifiers": [SECOND], "identifier_field_raw": SECOND})],
            KEY,
        )
        self.assertEqual(len({e["alias_ref"] for e in same_name["edges"]}), 2)
        self.assertEqual(same_name["summary"]["keys_with_name_variants"], 0)
        conflict = fixture({"name": "Altro SRL"}, day="2026-05-01", tag="conflict")
        revised = build_panel([first, later, conflict], KEY)
        self.assertTrue(all(e["alias_ref"] is None for e in revised["edges"]))

    def test_small_decision_hidden_with_an_independent_complement(self):
        inputs = fixture(
            *(
                [{}] * 12
                + [{"identifiers": [], "identifier_field_raw": "----"}] * 10
                + [
                    {
                        "identifiers": [SECOND],
                        "identifier_field_raw": SECOND,
                        "name": "Impresa",
                    }
                ]
                * 35
                + [{"identifiers": [], "identifier_field_raw": ""}]
            )
        )
        decisions = audit([inputs])["decisions"]
        self.assertNotIn("missing", decisions)
        self.assertNotIn("corporate_filter_hold", decisions)

    def test_short_fields_require_another_date_and_capture_and_stay_held(self):
        def pending(day="2026-04-04", sha="b" * 64, **edit):
            return fixture(
                {"identifiers": [], "identifier_field_raw": FIRST[1:], **edit},
                day=day,
                tag="later",
                digest=sha,
            )

        eligible = build_panel([fixture(), pending()], KEY)
        self.assertEqual(eligible["summary"]["short_numeric_with_evidence"], 1)
        full, short = eligible["edges"]
        self.assertEqual(short["decision"], "raw_only")
        self.assertIsNone(short["study_id"])
        self.assertIsNone(short["alias_ref"])
        self.assertEqual(
            short["review_evidence"],
            [{"version": full["version"], "row_ref": full["row_ref"]}],
        )
        for held in [
            pending(sha="a" * 64),
            pending(day="2026-03-01"),
            pending(name="Different SRL"),
            pending(identifier_field_raw=SECOND[2:]),
        ]:
            result = build_panel([fixture(), held], KEY)
            self.assertEqual(result["summary"]["short_numeric_with_evidence"], 0)
            self.assertFalse(any("review_evidence" in e for e in result["edges"]))

    def test_decisions_without_independent_complement_hide_related_subtotals(self):
        registry = fixture(
            *(
                [{}] * 10
                + [{"identifiers": [], "identifier_field_raw": "----"}] * 20
                + [{"identifiers": [], "identifier_field_raw": ""}]
            )
        )
        result = audit([registry])
        self.assertEqual(result["observations"], 31)
        self.assertEqual(result["decisions"], {})
        self.assertEqual(result["raw_only"], {})
        for field in (
            "linked_rows",
            "held_rows",
            "raw_only_rows",
            "distinct_keys",
            "multi_authority_keys",
            "multi_authority_rows",
            "repeated_same_series",
            "repeated_same_series_rows",
            "short_numeric_with_evidence",
        ):
            self.assertIsNone(result[field])


def test_workflow_uses_selected_comparator_and_prints_only_aggregates(
    monkeypatch, tmp_path, capsys
):
    from test_reviewed_publication_isolation import script

    cli = script("verify_identity_history")
    rows = cohort(40, 20)
    first = fixture(*rows)
    older = fixture(*rows[:40], day="2026-02-01", tag="older", digest="c" * 64)
    selector = tmp_path / "manifest.json"
    selector.write_bytes(companies.encode(first[0]))
    log = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(log))
    monkeypatch.setattr(cli, "SELECTOR", str(selector))
    monkeypatch.setattr(cli, "approved_history", lambda: iter([first, older]))
    cli.main()
    stdout = capsys.readouterr().out
    report = json.loads(log.read_text().split("```json\n")[1].split("\n```")[0])
    assert report["selected"]["multi_authority_rows"] == 40
    history = report["historical"]
    assert history["multi_authority_keys"] == 20
    assert history["multi_authority_rows"] == 60
    assert history["repeated_same_series"] == 40
    assert history["repeated_same_series_rows"] == 80
    missing = audit([first, older])
    for key in (
        "multi_authority_keys",
        "multi_authority_rows",
        "repeated_same_series",
        "repeated_same_series_rows",
    ):
        assert missing[key] is None
    for needle in (
        rows[0]["identifier_field_raw"],
        "WL1_",
        "Test Servizi",
        "synthetic-location",
        "a-listed",
        "row_ref",
        "study_id",
    ):
        assert needle not in stdout + log.read_text()
