"""Capture resolution must preserve provenance without per-document queries."""
from unittest import TestCase
from unittest.mock import Mock
from uuid import UUID

from white_list_archive.persistence.parse_snapshot import _resolve_capture_inputs


class BundleLookup(TestCase):
    def resolve(self, rows):
        cursor = Mock()
        cursor.fetchall.return_value = rows
        inputs = [{"label": label, "capture_id": str(UUID(int=index))}
                  for index, label in enumerate(("listed", "applicants"), 1)]
        result = _resolve_capture_inputs(cursor, capture_id=None, capture_inputs=inputs)
        cursor.execute.assert_called_once()
        self.assertEqual(cursor.execute.call_args.args[1], ([item["capture_id"] for item in inputs],))
        return result

    def test_preserve_labels_and_equal_bytes(self):
        for other in ("a", "b"):
            rows = [(UUID(int=1), 1, "a" * 64, "durable"),
                    (UUID(int=2), 1 if other == "a" else 2, other * 64, "durable")]
            result = self.resolve(rows)
            self.assertEqual([x["label"] for x in result], ["applicants", "listed"])
            self.assertEqual([x["content_sha256"] for x in result], [other * 64, "a" * 64])
            self.assertEqual(result[0]["capture_id"], str(UUID(int=2)))

    def test_incomplete_or_invalid_bundle_fails_closed(self):
        first = (UUID(int=1), 1, "a" * 64, "durable")
        for tail in ([], [first], [(None, None, None, None)],
                     [(UUID(int=2), None, None, None)],
                     [(UUID(int=2), 2, "b" * 64, "pending")],
                     [(UUID(int=2), 2, "bad", "durable")]):
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                self.resolve([first, *tail])
