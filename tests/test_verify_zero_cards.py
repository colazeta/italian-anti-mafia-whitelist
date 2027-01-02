from pathlib import Path
import runpy
import unittest

groups = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                            "scripts/verify_zero_cards.py"))["safe_groups"]


class ProjectionTest(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(name=f"synthetic {i}") for i in range(20)]

    def test_complement_and_prior(self):
        targets = {"a": dict(presences=20)}
        for n in (0, 1, 9, 11, 19):
            self.assertFalse(groups(targets, {"a": self.rows[:n]}, [], str.lower))
        for n in (10, 20):
            self.assertEqual(groups(targets, {"a": self.rows[:n]}, [], str.lower)["a"], self.rows[:n])
        self.assertFalse(groups(targets, {"a": self.rows}, [{"name": "SYNTHETIC 0"}], str.lower))

    def test_ambiguous_names(self):
        targets = {"a": dict(presences=10), "b": dict(presences=10)}
        self.assertFalse(groups(targets, dict(a=self.rows[:10], b=self.rows[9:19]), [], str.lower))
        with self.assertRaises(ValueError):
            groups(targets, {"a": self.rows}, [], str.lower)
