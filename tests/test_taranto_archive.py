import hashlib
import unittest
from unittest.mock import Mock

from white_list_archive.semantic.taranto_archive import bind, read_original, select


def fixture():
    digest = hashlib.sha256(b"source").hexdigest()
    return [
        {
            "source_key": "taranto-applicants",
            "authority_key": "taranto",
            "register_key": "taranto-ordinary",
            "reference_date": "2026-09-07",
            "population_scope": "applicant",
            "source_status": "pending",
            "application_date": "2026-09-08" if i == 1 else "2026-01-01",
            "source_row_ordinal": i,
            "capture_sha256": digest,
            "record_locator": f"taranto-applicants:2026-09-07:{i}",
        }
        for i in range(1, 213)
    ]


class RetrievalTest(unittest.TestCase):
    def test_exact_verified_read_only(self):
        rows = fixture()
        store = Mock(spec=["read_digest_verified"])
        store.read_digest_verified.return_value = b"source"
        self.assertEqual(read_original(store, rows), b"source")
        store.read_digest_verified.assert_called_once_with(bind(rows))
        store.read_digest_verified.return_value = b"replacement"
        with self.assertRaises(ValueError):
            read_original(store, rows)

    def test_no_read_on_drift(self):
        store = Mock(spec=["read_digest_verified"])
        for field in (
            "authority_key",
            "record_locator",
            "capture_sha256",
            "reference_date",
            "source_key",
        ):
            rows = fixture()
            rows[1][field] = "changed"
            with self.assertRaises(ValueError):
                read_original(store, rows)
        store.read_digest_verified.assert_not_called()
        with self.assertRaises(ValueError):
            select(b"other registry")
