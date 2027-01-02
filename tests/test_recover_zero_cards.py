import runpy
import unittest
from pathlib import Path

select_sources = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                                    "scripts/recover_zero_cards.py"))["select_sources"]


class Recovery(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(source_key=k, authority_key=k[0], coverage="documentary_only",
                          presences=2) for k in ("a1", "a2", "b1", "b2")]
        self.remaining = dict(a1=2, a2=2, b1=2, b2=1)
        self.snapshot = dict(authorities=dict(
            a=dict(presences=4, minimized=4, consultable=0),
            b=dict(presences=4, minimized=3, consultable=1)))

    def test_whole_authority(self):
        self.assertEqual(select_sources(self.rows, self.remaining, self.snapshot), self.rows[:2])

    def test_invalid_partitions(self):
        for changed in (dict(a1=1), dict(extra=2), dict(b1=3, b2=0), dict(b2=True)):
            with self.assertRaises(ValueError):
                select_sources(self.rows, self.remaining | changed, self.snapshot)
        with self.assertRaises(ValueError):
            select_sources(self.rows * 2, self.remaining, self.snapshot)
