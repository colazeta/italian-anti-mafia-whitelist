"""Synthetic anchors only. No extraction libraries or network required."""

import unittest
from unittest.mock import Mock, patch

from white_list_archive.semantic import date_coordinates as coordinates


def fixture(key):
    parser, day, count, _, digest = coordinates._PROFILES[key]
    digest = (
        digest
        or {
            "bari-applicants": "9164ec87debb629291415f0eaf125ee35fd191775466b3582e9e34dea78cf36d",
            "bergamo-applicants": "65f3db950b3c75f073edc2eaba47cebee9771b706b6c6dcbae21ef881a523ce6",
        }[key]
    )
    authority, role = key.split("-")
    shared = {
        "source_key": key,
        "reference_date": day,
        "authority_key": authority,
        "register_key": authority + "-ordinary",
        "population_scope": "listed" if role == "listed" else "applicant",
    }
    cfg = dict(shared, sha256=digest, parser=parser, expected_source_rows=count)
    rows = [
        dict(
            shared,
            source_row_ordinal=n,
            capture_sha256=digest,
            record_locator=f"{key}:{day}:{n}",
            source_fields={},
        )
        for n in range(1, count + 1)
    ]
    return cfg, rows


def replay(cfg, rows):
    with patch.object(coordinates.hashlib, "sha256") as digest:
        digest.return_value.hexdigest.return_value = cfg["sha256"]
        return coordinates.source_positions(Mock(), cfg, rows)


class DateCoordinatesTest(unittest.TestCase):
    def test_pinned_boundaries(self):
        for key, first, last in [
            ("bari-applicants", 40, 14),
            ("bergamo-applicants", 10, 56),
        ]:
            cfg, rows = fixture(key)
            pages = list(replay(cfg, rows).values())
            self.assertEqual(pages[first - 1 : first + 1], [1, 2])
            self.assertEqual(pages[-1], last)
            self.assertNotIn("parser_name", rows[0])
            rows[0], rows[1] = rows[1], rows[0]
            with self.assertRaises(ValueError):
                replay(cfg, rows)

    def test_roma_page_order(self):
        cfg, rows = fixture("roma-applicants")
        for i, row in enumerate(rows):
            row["source_fields"] = {
                "source_page": 1 + i // 16,
                "source_row_on_page": 1 + i % 16,
            }
        self.assertEqual(max(replay(cfg, rows).values()), 142)
        rows[0]["source_fields"]["source_page"] = True
        with self.assertRaises(ValueError):
            replay(cfg, rows)

    def test_caserta_alignment(self):
        cfg, rows = fixture("caserta-listed")
        physical = []
        for i, row in enumerate(rows):
            token = "01/01/2026"
            row["source_fields"] = {"expiry_date_raw_variants": [token]}
            physical.append(
                {
                    "page": 1 + i * 89 // 950,
                    "index": i + 1,
                    "table": 1,
                    "row": i + 1,
                    "cells": [""] * 6 + [token, "", ""],
                }
            )
        with patch.object(coordinates, "_caserta_rows", return_value=physical):
            self.assertEqual(max(replay(cfg, rows).values()), 89)
            physical[0]["cells"][6] = "01/01/2027"
            with self.assertRaisesRegex(ValueError, "anchor"):
                replay(cfg, rows)

    def test_wrong_bytes(self):
        cfg, rows = fixture("bari-applicants")
        path = Mock()
        path.read_bytes.return_value = b"different edition"
        with self.assertRaisesRegex(ValueError, "edition"):
            coordinates.source_positions(path, cfg, rows)
