"""No archive or network access. All page and occurrence evidence is synthetic."""

import hashlib
from collections import Counter
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

spec = spec_from_file_location(
    "comparison", Path(__file__).parents[1] / "scripts/brindisi_version_comparison.py"
)
comparison = module_from_spec(spec)
spec.loader.exec_module(comparison)


class BrindisiComparisonTests(TestCase):
    def setUp(self):
        self.raw = b"synthetic pdf"
        self.pin = len(self.raw), hashlib.sha256(self.raw).hexdigest()
        self.source = dict(
            authority_key="brindisi",
            register_key="brindisi-ordinary",
            source_key="brindisi-applicants",
            population_scope="applicant",
            parser="brindisi_applicants",
            reference_date="2026-12-18",
            sha256=self.pin[1],
            resource_url="https://example.invalid/new",
        )

    def test_exact_identity_before_any_archive_lookup(self):
        comparison._check(self.source, self.raw, self.pin)
        self.assertNotEqual(comparison.NEW, comparison.OLD)
        forbidden = Mock(side_effect=AssertionError("unexpected lookup"))
        with patch.object(comparison, "NEW", self.pin):
            for change in (
                dict(reference_date="2026-12-19"),
                dict(population_scope="listed"),
                dict(sha256="a" * 64),
                dict(source_key="brindisi-listed"),
                dict(approval_mode="other"),
                dict(resources={"x": "y"}),
            ):
                with self.assertRaises(ValueError):
                    comparison.compare_applicants(
                        dict(self.source, **change),
                        self.raw,
                        None,
                        forbidden,
                        forbidden,
                        forbidden,
                        forbidden,
                    )
            with self.assertRaises(ValueError):
                comparison._check(self.source, b"changed bytes", self.pin)
        forbidden.assert_not_called()

    def test_old_revision_and_receipt_are_required(self):
        original = dict(
            self.source,
            sha256=comparison.OLD[1],
            resource_url="https://example.invalid/old",
        )
        trial = dict(
            robot_revision=comparison.OLD_REVISION, config=dict(sources=[original])
        )
        frozen = Mock(return_value={"robots": {"brindisi": {"checked_at": "old"}}})
        indexed = Mock(return_value={"receipt": "old"})
        verified = Mock(return_value=({"http_status": 403}, {}, b""))
        digest = Mock(return_value=comparison.TRIAL)
        with (
            patch.object(comparison, "NEW", self.pin),
            patch.object(Path, "read_bytes", return_value=b"{}"),
            patch.object(comparison.json, "loads", return_value=trial),
        ):
            with self.assertRaisesRegex(ValueError, "earlier receipt"):
                comparison.compare_applicants(
                    self.source, self.raw, None, frozen, indexed, verified, digest
                )
            frozen.assert_called_once_with(comparison.OLD_REVISION)
            indexed.assert_called_once_with(
                {"checked_at": "old"}, comparison.SERIES, original, comparison.DAY
            )
            digest.return_value = "changed"
            with self.assertRaisesRegex(ValueError, "Trial changed"):
                comparison.compare_applicants(
                    self.source, self.raw, None, frozen, indexed, verified, digest
                )
            self.assertEqual(verified.call_count, 1)

    def test_only_counters_leave_the_comparison(self):
        a, b = ("private", "one"), ("private", "two")
        old = ([b"private", b"page"], [1, 2], {0: (1, a), 1: (1, a)}, Counter([a, a]))
        new = (
            [b"private", b"changed"],
            [1, 2],
            {0: (2, b), 2: (1, b)},
            Counter([a, b]),
        )
        result = comparison._counts(old, new, Counter([a, a]))
        self.assertTrue(all(type(v) is int and v >= 0 for v in result.values()))
        self.assertNotIn("private", str(result))
        self.assertEqual(result["changed_text_pages"], 1)
        self.assertEqual(result["changed_raster_pages"], 0)
        self.assertEqual(result["matched_in_original"], 2)
        self.assertEqual(result["matched_in_replacement"], 1)
        for key in (
            "changed_cell_values",
            "changed_cell_geometry",
            "added_cell_positions",
            "removed_cell_positions",
            "added_band_occurrences",
            "removed_band_occurrences",
        ):
            self.assertEqual(result[key], 1)
        with self.assertRaises(ValueError):
            comparison._counts(old, ([], *new[1:]), Counter([a]))
