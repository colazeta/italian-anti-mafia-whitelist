"""Only the integration step using the ephemeral CI service supplies CENSUS_TEST_DSN."""

import os
import unittest

from white_list_archive.semantic.internal_census import _link_counts, audit


class InternalCensusTests(unittest.TestCase):
    def test_denominators(self):
        self.assertEqual(
            _link_counts(12, 8, 3, 7),
            {
                "complete": 8,
                "all_null": 3,
                "partial_null": 1,
                "matched": 7,
                "unmatched": 1,
            },
        )
        self.assertIsNone(_link_counts(12, 8, 3, None)["unmatched"])
        self.assertEqual(_link_counts(0, 0, 0, 0)["unmatched"], 0)
        for args in [(10, 8, 3, 7), (10, 8, 2, 9)]:
            with self.assertRaises(ValueError):
                _link_counts(*args)

    @unittest.skipUnless(
        os.getenv("CENSUS_TEST_DSN"), "Requires PostgreSQL 18 CI fixture"
    )
    def test_postgres_fixture(self):
        import psycopg

        with psycopg.connect(os.environ["CENSUS_TEST_DSN"]) as conn:
            report = audit(conn)
            self.assertEqual(conn.info.transaction_status, 0)
            with conn.transaction(), self.assertRaises(ValueError):
                audit(conn)
        tables = {item["table"]: item for item in report["objects"]}
        self.assertEqual(len(tables), 40)
        self.assertTrue(all(item["rows"] is not None for item in tables.values()))
        for item in tables.values():
            for field in item["attributes"].values():
                self.assertEqual(field["non_null"] + field["null"], item["rows"])
            for link in item["foreign_keys"]:
                if link["target"] in tables:
                    self.assertEqual(link["unmatched"], 0)
                else:
                    self.assertIsNone(link["unmatched"])
        rows = tables["source.parsed_record"]
        self.assertGreaterEqual(rows["attributes"]["raw_record_text"]["non_null"], 5)
        values = tables["source.source_field_value"]
        relation = next(
            link
            for link in values["foreign_keys"]
            if link["constraint"] == "source_field_value_record_schema_fk"
        )
        self.assertEqual(relation["columns"], ["parsed_record_id", "schema_version_id"])
        self.assertEqual(relation["matched"], values["rows"])
        self.assertGreaterEqual(relation["matched"], 10)
        print(
            "Synthetic PostgreSQL audit",
            {
                "objects": len(tables),
                "attributes": sum(len(t["attributes"]) for t in tables.values()),
                "declared_fks": sum(len(t["foreign_keys"]) for t in tables.values()),
                "in_scope_fks": sum(
                    k["target"] in tables
                    for t in tables.values()
                    for k in t["foreign_keys"]
                ),
                "populated_objects": sum(t["rows"] > 0 for t in tables.values()),
            },
        )
