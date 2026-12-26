import unittest

from test_reviewed_publication_isolation import script

diagnose = script("company_index").diagnose


class TestResidual(unittest.TestCase):
    def test_skip_replacements_and_aggregate_without_names(self):
        rows = [dict(source_key=k, name="PRIVATE", identifiers=[]) for k in "ab"]
        base = dict(series=[dict(key=k, date="2026-01-01", rows=[]) for k in "ab"])
        merged = dict(series=[base["series"][0], dict(key="b", date="2026-02-01", rows=[])])
        national = dict(series=[dict(source_key=k, presences=1) for k in "ab"])
        report = diagnose(dict(records=rows), base, merged, national)
        self.assertEqual(report, dict(total=2, first_failure={
            "missing_id": 1, "replacement_requires_replay": 1, "combined_conflicts": 0}))
        national["series"][0]["presences"] = 2
        self.assertRaises(ValueError, diagnose, dict(records=rows), base, merged, national)
