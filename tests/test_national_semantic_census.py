"""No network or private database required."""

import json
import unittest

from white_list_archive.semantic.national_census import (
    _audit_archive,
    archive_counts,
    census,
    index,
    validated_series,
)


class CensusTest(unittest.TestCase):
    def test_scopes_and_totals(self):
        report = census()
        rows = report["authorities"]
        summary = report["summary"]
        self.assertEqual(len(index(rows, "authority_key")), 106)
        self.assertEqual(sum(len(a["scopes"]) for a in rows), summary["scopes"])
        self.assertEqual(
            sum(a["presences"] or 0 for a in rows), summary["national_presences"]
        )
        self.assertEqual(
            sum(a["archive_rows"] or 0 for a in rows), summary["archive_expected"]
        )
        self.assertEqual(
            sum(len(s["series"]) for a in rows for s in a["scopes"]),
            summary["inventory_series"],
        )
        self.assertTrue(all(a["archive_fields"] is None for a in rows))
        self.assertIsNone(summary["archive_audit"])
        self.assertIsNone(report["parser_audit"])
        for a in rows:
            self.assertEqual(a["presences"] is None, not a["national"])
            self.assertTrue(
                any(s["regime"] == "WL-REGIME-L190-2012" for s in a["scopes"])
            )
            if a["authority_key"] in {"bologna", "modena", "ferrara", "reggio-emilia"}:
                self.assertIn(
                    "WL-REGIME-ER-SISMA-2012", {s["regime"] for s in a["scopes"]}
                )
            for scope in a["scopes"]:
                if scope["evidence"] == "PENDING_REVIEW":
                    self.assertFalse(scope["complete"])
                    self.assertIsNone(scope["gate"])
                self.assertTrue(set(scope["explicitly_bound"]) <= set(scope["series"]))

    def test_unverified_bytes(self):
        with self.assertRaisesRegex(ValueError, "integrity"):
            census(raw=b"{}")

    def test_invalid_key_or_contract(self):
        with self.assertRaises(ValueError):
            index([{"key": "a"}] * 2, "key")
        current = "validated_current"
        inputs = {
            "parser_bindings": [
                {
                    "binding_status": current,
                    "source_series_key": "s",
                    "parser_family_code": "f",
                }
            ],
            "parser_families": [
                {
                    "parser_family_code": "f",
                    "semantic_profile_code": "p",
                    "validation_status": current,
                    "record_contract_code": "A",
                }
            ],
            "semantic_profiles": [
                {
                    "semantic_profile_code": "p",
                    "validation_status": current,
                    "record_contract_code": "B",
                }
            ],
        }
        with self.assertRaisesRegex(ValueError, "binding"):
            validated_series(inputs.__getitem__, {("s",): {}})

    def test_populated_once_per_observation(self):
        scope = {
            "authority_key": "a",
            "source_key": "s",
            "register_key": "r",
            "population_scope": "listed_and_applicant",
            "reference_date": "2026-01-10",
        }
        selected = [dict(scope, expected_source_rows=1)]
        record = dict(
            scope,
            capture_sha256="hash",
            source_status="pending",
            record_locator="loc",
            name="SYNTHETIC",
            source_row_ordinal=1,
            identifiers=[" ", {"raw_value": "001"}],
            application_dates=["a", "b"],
            registered_office=" ",
            source_fields={"sections": ["I", "II"], "physical_locators": ["p1", "p2"]},
        )
        meta = {
            "record_count": 1,
            "source_count": 1,
            "authority_count": 1,
            "register_count": 1,
            "authority_counts": {"a": 1},
            "register_counts": {"r": 1},
            "status_counts": {"pending": 1},
            "sources": [dict(scope, sha256="hash")],
        }
        registry = {"meta": meta, "records": [record]}
        counts = archive_counts(registry, selected)["s", "2026-01-10"]
        for field in (
            "identifiers",
            "application_date",
            "sections",
            "physical_locator",
        ):
            self.assertEqual(counts[field], 1)
        self.assertEqual(counts["registered_office"], 0)
        self.assertNotIn("SYNTHETIC", json.dumps(counts))
        selected[0]["authority_key"] = "b"
        with self.assertRaisesRegex(ValueError, "scope"):
            archive_counts(registry, selected)
        selected[0]["authority_key"] = "a"
        selected[0]["expected_source_rows"] = 2
        with self.assertRaisesRegex(ValueError, "denominators"):
            archive_counts(registry, selected)

    def test_overlap_and_repetition_are_edition_local(self):
        scope = {
            "authority_key": "a",
            "register_key": "r",
            "population_scope": "listed",
            "reference_date": "2026-03-01",
        }
        sources = [dict(scope, source_key=k, sha256=k) for k in ("first", "next")]
        records = []
        for n, (raw, structured) in enumerate(
            [
                (True, True),
                (True, True),
                (False, True),
                (True, False),
                (False, False),
                (True, True),
            ]
        ):
            key = "first" if n < 5 else "next"
            records.append(
                dict(
                    scope,
                    source_key=key,
                    capture_sha256=key,
                    source_status="pending",
                    name="SYNTHETIC",
                    record_locator=str(n),
                    source_row_ordinal=n,
                    parser_name="parser",
                    parser_version="1" if n < 5 else "2",
                    identifier_field_raw="001" if raw else " ",
                    identifiers=["001"] if structured else [],
                    source_fields={
                        "application_date_raw_variants": [" ", "text"],
                        "physical_locators": [" ", "p1"],
                        "date_conflict_fields": ["d1", "d2"],
                        "malformed_date_pairs": ["bad"],
                    },
                    application_dates=["a", "b"],
                )
            )
        meta = {
            "record_count": 6,
            "source_count": 2,
            "authority_count": 1,
            "register_count": 1,
            "authority_counts": {"a": 6},
            "register_counts": {"r": 6},
            "status_counts": {"pending": 6},
            "sources": sources,
        }
        selected = [
            dict(s, expected_source_rows=n)
            for s, n in zip(sources, [5, 1], strict=True)
        ]
        _, audits, totals, parsers, _ = _audit_archive(
            {"records": records, "meta": meta}, selected
        )
        first = audits["first", "2026-03-01"]
        self.assertEqual(
            [
                first["identifiers." + k]
                for k in ("both", "raw_only", "structured_only", "neither")
            ],
            [2, 1, 1, 1],
        )
        self.assertEqual(totals["application_date.both"], 6)
        self.assertEqual(totals["malformed_date_pairs"], 6)
        self.assertEqual(totals["raw_shape.other"], 1)
        self.assertEqual(totals["both_date_flags"], 6)
        self.assertEqual(totals["conflict_flags"], 6)
        self.assertEqual(totals["without_physical_locator"], 0)
        self.assertEqual(totals["rows_in_repeated_groups"], 2)
        self.assertEqual(totals["repeated_groups"], 1)
        self.assertEqual(totals["repeat_eligible"], 4)
        self.assertEqual([p["metrics"]["rows"] for p in parsers], [5, 1])
        self.assertNotIn("SYNTHETIC", json.dumps([totals, parsers]))
        self.assertNotIn("001", json.dumps([totals, parsers]))
        records[0]["record_locator"] = records[1]["record_locator"]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            _audit_archive({"records": records, "meta": meta}, selected)
