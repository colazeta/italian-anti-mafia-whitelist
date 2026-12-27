"""Synthetic history only. No production, network or company inputs."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from white_list_archive.publishing import public_history, public_snapshot

try:
    import edition_history as offline
except ModuleNotFoundError as e:
    if e.name != "duckdb":
        raise
    raise unittest.SkipTest("Optional DuckDB analytics environment required") from e


class OfflineHistoryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.history = self.root / "history.json"
        self.manifest = self.root / "selector.json"
        self.dest = self.root / "output"
        self.data = public_history.empty_history()

    def add(self, day="2026-09-07", fingerprint="a"*64, count=10):
        entry = dict(
            source_key="taranto-listed", authority_key="taranto", authority_name="Taranto",
            register_key="taranto-ordinary", register_name="White List", population_scope="listed",
            parser_signature="taranto_html_listed@1", reference_date=day, reference_date_raw=day or "",
            document_sha256=f"{len(self.data['editions']):064x}", total=count, status_counts={"listed": count},
            data_fingerprint=fingerprint, source_page_url="https://example.test/unused",
            resource_url="https://example.test/unused", evidence=["not-for-export"],
        )
        entry["id"] = public_history.edition_id(entry)
        self.data["editions"].append(entry)
        for day_of_month in (1, 2):
            self.data["checks"].append(dict(edition_id=entry["id"], kind="approved_document_verification",
                                             checked_at=f"2026-12-0{day_of_month}T00:00:00+00:00"))

    def pin(self):
        raw = json.dumps(self.data).encode()
        self.history.write_bytes(raw)
        spec = dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        self.manifest.write_text(json.dumps(dict(
            schema_version=1, repository=public_snapshot.REPOSITORY, release_tag="public-data-test",
            files={name: spec for name in public_snapshot.FILES},
        )))

    def export(self):
        return offline.export(self.history, self.manifest, self.dest)

    def test_repeated_checks_and_wrappers_are_separate_from_versions(self):
        self.add()
        self.add()
        self.add(fingerprint="b"*64, count=12)
        self.add(day="2026-11-06")
        self.pin()
        path = self.export()
        self.assertEqual(self.export(), path)
        with offline.connect() as db:
            relation = db.read_parquet(str(path))
            self.assertEqual(relation.count("*").fetchone()[0], 4)
            self.assertFalse({"source_page_url", "evidence", "name", "identifiers"} & set(relation.columns))
        columns, rows = offline.versions(path, "taranto")
        totals = [(row[columns.index("presences")], row[-2], row[-1]) for row in rows]
        self.assertEqual(totals, [(10, 2, 4), (12, 1, 2), (10, 1, 2)])
        self.assertEqual(offline.versions(path, "unknown")[1], [])

    def test_unknown_dates_or_fingerprints_are_not_collapsed(self):
        for _ in range(2):
            self.add(day=None)
            self.add(fingerprint=None)
        self.pin()
        rows = offline.versions(self.export(), "taranto")[1]
        self.assertEqual(len(rows), 4)
        self.assertEqual(sum(row[4] is None for row in rows), 2)
        self.assertTrue(all(row[-2] == 1 for row in rows))

    def test_checksum_schema_and_conflict_rejected_before_output(self):
        self.add()
        self.pin()
        self.history.write_bytes(self.history.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            self.export()
        self.data["editions"][0]["unexpected"] = "private field"
        self.pin()
        with self.assertRaises(ValueError):
            self.export()
        del self.data["editions"][0]["unexpected"]
        self.add(count=9)
        self.pin()
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse(self.dest.exists())

    def test_previous_export_is_never_overwritten(self):
        self.add()
        self.pin()
        old = self.export()
        old.write_bytes(b"damaged")
        with self.assertRaises(offline.duckdb.Error):
            self.export()
        self.add(day="2026-11-06")
        self.pin()
        self.assertNotEqual(old, self.export())
        self.assertEqual(old.read_bytes(), b"damaged")


if __name__ == "__main__":
    unittest.main()
