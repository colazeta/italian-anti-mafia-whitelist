"""Synthetic workbooks only. A measurement is never a production approval."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import openpyxl

from white_list_archive.parsers import brescia_openxml as reader


class BresciaDateCandidateTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "fixture.xlsx"
        self.cfg = {
            "source_key": "brescia-listed",
            "authority_key": "brescia",
            "register_key": "brescia-ordinary",
            "parser": "brescia_listed",
            "reference_date": "2026-12-22",
            "population_scope": "listed",
            "authority_name": "Synthetic",
            "register_name": "Synthetic",
            "source_page_url": "https://example.invalid/",
            "resource_url": "https://example.invalid/fixture.xlsx",
        }

    def workbook(self, expiry="01/01/2027", update=""):
        book = openpyxl.Workbook()
        book.active.title = "Foglio1"
        book.create_sheet("Foglio3")
        book.create_sheet("Foglio2")
        for section, activity in reader._EXPECTED_SECTIONS.items():
            book.active.append(["Sezione " + section])
            book.active.append([activity])
            book.active.append(
                [
                    "Ragione sociale",
                    "Sede legale",
                    "Codice fiscale",
                    "Data iscrizione",
                    "Data scadenza",
                    "Aggiornamento",
                ]
            )
            listing = "private fixture" if section == "I" else "01/01/2026"
            book.active.append(
                ["Example", "Test", "00000000000", listing, expiry, update]
            )
        book.save(self.path)
        self.cfg["sha256"] = hashlib.sha256(self.path.read_bytes()).hexdigest()
        return ("brescia-listed", "2026-12-22", self.cfg["sha256"])

    def test_reviewed_pin_alone_never_grants_production_access(self):
        pin = reader._LISTED_DATE_CANDIDATE
        self.assertEqual(
            pin,
            (
                "brescia-listed",
                "2026-12-22",
                "77e3f9df6c455caf06aee43555124efc2ddb8c75ebfabdf282446c2f2c73f8ad",
            ),
        )
        cfg = dict(self.cfg, sha256=pin[2])
        self.workbook()
        with self.assertRaisesRegex(ValueError, "Unbound workbook"):
            reader.parse_brescia_listed(self.path, cfg)
        with self.assertRaisesRegex(RuntimeError, "no reviewed workbook"):
            reader.parse_brescia_listed(self.path, self.cfg)
        with self.assertRaisesRegex(ValueError, "Unbound workbook"):
            reader.measure(self.path, cfg)
        with self.assertRaisesRegex(RuntimeError, "unreviewed date typography"):
            reader.measure(self.path, self.cfg)

    def test_private_measurement_is_exact_and_never_uses_peer_dates_for_opaque_cells(
        self,
    ):
        with patch.object(reader, "_LISTED_DATE_CANDIDATE", self.workbook()):
            batch = reader.measure(self.path, self.cfg)
            self.assertEqual(
                batch.diagnostics["opaque_date_cells"], {"without_digits": 1}
            )
            self.assertEqual(batch.diagnostics["rows_with_unusable_cells"], 1)
            self.assertEqual(batch.diagnostics["sector_rows"], 10)
            self.assertEqual(batch.diagnostics["peer_resolved_date_rows"], 0)
            self.assertEqual(len(batch.records), 2)
            self.assertEqual(batch.records[0]["observed_listing_date"], "")
            self.assertEqual(
                batch.records[0]["source_fields"]["listing_date_raw_variants"],
                ["private fixture"],
            )
            self.assertNotIn("private fixture", json.dumps(batch.diagnostics))
            with self.assertRaisesRegex(RuntimeError, "unreviewed date typography"):
                reader.measure(self.path, dict(self.cfg, reference_date="2026-12-23"))
            with self.assertRaisesRegex(ValueError, "Unbound workbook"):
                reader.measure(self.path, dict(self.cfg, population_scope="applicant"))
            with self.assertRaisesRegex(RuntimeError, "unreviewed date typography"):
                reader._listed_rows(self.path, cfg=self.cfg)

    def test_single_measured_blank_expiry_stays_unknown(self):
        self.workbook()
        book = openpyxl.load_workbook(self.path)
        book.active['E8'].value = None
        book.save(self.path)
        self.cfg["sha256"] = hashlib.sha256(self.path.read_bytes()).hexdigest()
        pin = ("brescia-listed", "2026-12-22", self.cfg["sha256"])
        with patch.object(reader, "_LISTED_DATE_CANDIDATE", pin):
            with self.assertRaisesRegex(RuntimeError, "profile drift"):
                reader.measure(self.path, self.cfg)
            with patch.object(reader, "_CANDIDATE_BLANK_PROFILE", (10, 0, 0, 1)):
                batch = reader.measure(self.path, self.cfg)
                self.assertEqual(batch.diagnostics["blank_expiry_dates"], 1)
                self.assertEqual(batch.diagnostics["peer_resolved_date_rows"], 0)
                self.assertEqual(batch.diagnostics["sector_rows"], 10)
                self.assertEqual(len(batch.records), 3)
                self.assertEqual(batch.records[1]["observed_expiry_date"], "")
                with self.assertRaisesRegex(RuntimeError, "no reviewed workbook"):
                    reader.parse_brescia_listed(self.path, self.cfg)

    def test_candidate_cannot_inherit_blank_dates_or_status_exceptions(self):
        with (
            patch.object(reader, "_LISTED_DATE_CANDIDATE", self.workbook(expiry="")),
            self.assertRaisesRegex(RuntimeError, "incomplete listed row"),
        ):
            reader.measure(self.path, self.cfg)
        with (
            patch.object(
                reader,
                "_LISTED_DATE_CANDIDATE",
                self.workbook(update=reader._STANDARD_UPDATE + "."),
            ),
            self.assertRaisesRegex(RuntimeError, "unreviewed update status"),
        ):
            reader.measure(self.path, self.cfg)
