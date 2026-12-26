import unittest

from white_list_archive.semantic.page_profiles import _PROFILES, page_pointer


def fixture(key, n):
    profile = _PROFILES[key]
    authority, role = key.split("-")
    return {
        "source_key": key,
        "authority_key": authority,
        "register_key": authority + "-ordinary",
        "population_scope": "listed" if role == "listed" else "applicant",
        "source_row_ordinal": n,
        "reference_date": profile.day,
        "capture_sha256": profile.sha,
        "parser_name": profile.parser,
        "parser_version": profile.version,
        "record_locator": f"{key}:{profile.day}:{n}",
    }


class PageProfileTest(unittest.TestCase):
    def test_denominators_and_edges(self):
        # Independent first-page cut, page count, last-page size and total.
        expected = {
            "agrigento-applicants": (0, 16, 16, 306),
            "bari-listed": (41, 29, 19, 1065),
            "bari-applicants": (40, 14, 23, 605),
            "udine-listed": (20, 64, 22, 1431),
            "udine-applicants": (17, 2, 2, 19),
            "messina-listed": (88, 9, 80, 880),
            "messina-applicants": (44, 3, 41, 154),
            "lucca-listed": (5, 26, 1, 331),
            "lucca-applicants": (1, 6, 3, 71),
            "viterbo-listed": (1, 237, 1, 237),
            "viterbo-applicants": (1, 23, 1, 23),
        }
        self.assertEqual(set(_PROFILES), set(expected))
        for key, (first, pages, last, count) in expected.items():
            with self.subTest(key=key):
                profile = _PROFILES[key]
                self.assertEqual(
                    (len(profile.entries), sum(profile.entries)), (pages, count)
                )
                self.assertTrue(all(size > 0 for size in profile.entries[1:]))
                self.assertEqual(profile.entries[0], first)
                values = [page_pointer(fixture(key, n)) for n in range(1, count + 1)]
                self.assertEqual(len(set(values)), count)
                self.assertNotIn(None, values)
                if key.startswith("viterbo-"):
                    self.assertEqual(values, [f"p{p}" for p in range(1, pages + 1)])
                else:
                    if first:
                        self.assertEqual(values[first - 1], f"p1:company{first}")
                    self.assertEqual(values[first], "p2:company1")
                    self.assertEqual(values[-1], f"p{pages}:company{last}")
                for n in (False, True, 0, -1, count + 1):
                    self.assertIsNone(page_pointer(fixture(key, n)))

    def test_unverified_lineage_is_unavailable(self):
        self.assertIsNone(page_pointer({}))
        for key in _PROFILES:
            row = fixture(key, 1)
            for field in row:
                with self.subTest(key=key, field=field):
                    self.assertIsNone(page_pointer({**row, field: "changed"}))
                    self.assertIsNone(
                        page_pointer({k: v for k, v in row.items() if k != field})
                    )
        self.assertIsNone(
            page_pointer({**fixture("bari-listed", 1), "parser_version": "3"})
        )

    def test_messina_public_revision_not_module_revision(self):
        for key in ("messina-listed", "messina-applicants"):
            item = fixture(key, 1)
            self.assertEqual(item["parser_version"], "1")
            self.assertIsNone(page_pointer({**item, "parser_version": "2"}))
