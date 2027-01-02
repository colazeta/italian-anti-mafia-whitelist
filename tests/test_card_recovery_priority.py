import json
import unittest
from hashlib import sha256

from pathlib import Path
import runpy

module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/card_recovery_priority.py"))
SNAPSHOT = module["SNAPSHOT"]
priorities = module["priorities"]
series_queue = module["series_queue"]


class RecoveryTest(unittest.TestCase):
    def test_selected(self):
        snapshot = json.loads(SNAPSHOT.read_bytes())
        order = priorities(snapshot)
        self.assertEqual(-sum(r[1] for r in order), snapshot["minimal"])
        if snapshot["minime_sha256"] == "ebe71e16884862ac684444798d49230ed39292aa2db022ce9cc382de6a784976":
            self.assertEqual(len(order), 22)
            self.assertEqual([k for p, _, k in order if not p], [
                "terni", "rieti", "novara", "la-spezia", "verbano-cusio-ossola",
                "isernia", "trieste", "siena"])
            self.assertEqual(-sum(n for p, n, _ in order if not p), 1160)

    def test_private_partition(self):
        national = json.dumps({"series": [
            dict(source_key=k, authority_key=k, presences=5) for k in "ab"
        ]}).encode()
        minimal = b'{"series":{"a":{"cells":{"withheld":4,"other":3}},"b":{"cells":{"x":5}}}}'
        snapshot = dict(national_series=2, national_authorities=2, national_total=10,
                        minimal=9, presenze_sha256=sha256(national).hexdigest(),
                        minime_sha256=sha256(minimal).hexdigest(), authorities={
                            "a": dict(presences=5, consultable=1, minimized=4),
                            "b": dict(presences=5, consultable=0, minimized=5)})
        self.assertEqual(series_queue(snapshot, national, minimal), [("b", "b", 5), ("a", "a", 4)])
        with self.assertRaises(ValueError):
            series_queue(snapshot, national, minimal + b" ")
        rows = snapshot["authorities"]
        rows["a"], rows["b"] = rows["b"], rows["a"]
        with self.assertRaises(ValueError):
            series_queue(snapshot, national, minimal)
