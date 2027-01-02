import hashlib
import json

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import runpy

module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts" / "export_reviewed_offices.py"))
FIELDS, export = module["FIELDS"], module["export"]


class ExportTests(unittest.TestCase):
    def test_private_projection(self):
        tmp_path = Path(self.enterContext(TemporaryDirectory()))
        source, target = tmp_path / "source", tmp_path / "private"
        row = dict.fromkeys(FIELDS, "example")
        raw = json.dumps({"records": [dict(row, private="omit"), dict(row, record_locator="other")]}).encode()
        source.write_bytes(raw)
        meta = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
        selector = {"files": {"registry.json": meta}, "release_tag": "fixture"}
        for scope in (set(), {"missing"}):
            with self.assertRaises(ValueError):
                export(source, selector, scope, target)
        export(source, selector, {"example"}, target)
        assert json.loads(target.read_bytes())["offices"] == [row]
        assert target.stat().st_mode & 0o077 == 0
        with self.assertRaises(FileExistsError):
            export(source, selector, {"example"}, target)
        source.write_bytes(raw + b" ")
        with self.assertRaises(ValueError):
            export(source, selector, {"example"}, target)
