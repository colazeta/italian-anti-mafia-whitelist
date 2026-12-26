import unittest

from white_list_archive.semantic.ferrara_sections import (
    KEY,
    REFERENCE,
    SHA,
    heading,
    section_link,
    separate_heading,
    verify_links,
)


class FerraraTests(unittest.TestCase):
    def row(self, *locators):
        return {
            "source_key": KEY,
            "authority_key": "ferrara",
            "register_key": "ferrara-ordinary",
            "reference_date": REFERENCE,
            "capture_sha256": SHA,
            "population_scope": "listed",
            "record_locator": "synthetic",
            "source_fields": {"physical_locators": list(locators)},
        }

    def test_header_continuity_and_transitions(self):
        self.assertEqual(heading("p11:r3"), ("I", "p1:r2"))
        self.assertEqual(heading("p12:r3"), ("II", "p12:r1"))
        self.assertEqual(heading("p74:r2"), ("IX", "p73:r1"))
        self.assertEqual(heading("p75:r10"), ("IX", "p73:r1"))
        self.assertEqual(heading("p76:r2"), ("X", "p75:heading"))
        self.assertEqual(heading("p87:r2"), ("X", "p75:heading"))
        row = self.row("p12:r4", "p13:r1")
        self.assertEqual(section_link(row)["section"], "II")
        self.assertNotIn("sections", row["source_fields"])
        self.assertIsNone(section_link(dict(row, capture_sha256="changed")))
        self.assertIsNone(section_link(dict(row, reference_date="2027-01-01")))

    def test_incomplete_or_contradictory_evidence(self):
        for points in [
            (),
            ("p1:r1",),
            ("p12:r1",),
            ("p88:r2",),
            ("p2:r2", "p2:r2"),
            ("p11:r2", "p12:r2"),
            ("p12:r3", "p12:r2"),
        ]:
            with self.assertRaises(ValueError):
                section_link(self.row(*points))
        with self.assertRaises(ValueError):
            verify_links([section_link(self.row("p12:r4"))])
        self.assertIsNone(verify_links([]))
        edge = section_link(self.row("p75:r10", "p76:r1"))
        self.assertEqual(edge["section"], "IX")
        self.assertEqual(edge["data_positions"], ("p75:r10",))
        self.assertEqual(edge["detached_heading"], "p76:r1")
        row = self.row("p75:r10", "p76:r1")
        row["name"] = "ESEMPIO SRL SERVIZI AMBIENTALI"
        self.assertEqual(
            separate_heading(row, "SERVIZI AMBIENTALI")["name"], "ESEMPIO SRL"
        )
        self.assertTrue(row["name"].endswith("AMBIENTALI"))
        with self.assertRaises(ValueError):
            separate_heading(row, "ALTRI SERVIZI AMBIENTALI")
