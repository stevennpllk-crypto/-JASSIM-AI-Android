import tempfile
import unittest
from pathlib import Path

from knowledge import KnowledgeStore


class KnowledgeStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = KnowledgeStore(Path(self.temp.name) / "knowledge.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def document(self, owner="user-a", content="A star is a luminous sphere of plasma."):
        return {
            "owner_id": owner,
            "source_key": "astro/star",
            "title": "Star",
            "content": content,
            "language": "en",
            "source_url": "https://example.org/star",
            "license_name": "CC BY 4.0",
            "metadata": {"topic": "astronomy"},
        }

    def test_ingest_is_idempotent_and_updates_by_source_key(self):
        first = self.store.ingest([self.document()])
        second = self.store.ingest([self.document()])
        third = self.store.ingest([self.document(content="A star emits light.")])
        self.assertEqual(first, {"added": 1, "changed": 0, "unchanged": 0})
        self.assertEqual(second, {"added": 0, "changed": 0, "unchanged": 1})
        self.assertEqual(third, {"added": 0, "changed": 1, "unchanged": 0})
        self.assertEqual(self.store.stats("user-a")["documents"], 1)

    def test_search_returns_source_and_respects_owner_scope(self):
        self.store.upsert(self.document())
        self.store.upsert(self.document(owner="user-b", content="A star is a hot plasma body."))
        results = self.store.search("user-a", "luminous sphere")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["source_url"], "https://example.org/star")
        self.assertEqual(results[0]["license_name"], "CC BY 4.0")
        self.assertEqual(self.store.search("user-c", "luminous sphere"), [])

    def test_search_supports_unicode_terms(self):
        self.store.upsert({
            "owner_id": "user-ar",
            "source_key": "arabic/tawhid",
            "title": "التوحيد",
            "content": "التوحيد هو إفراد الله بالعبادة.",
            "language": "ar",
            "metadata": {},
        })
        self.assertEqual(len(self.store.search("user-ar", "إفراد الله")), 1)

    def test_delete_is_owner_scoped(self):
        self.store.upsert(self.document())
        self.assertFalse(self.store.delete("user-b", "astro/star"))
        self.assertTrue(self.store.delete("user-a", "astro/star"))
        self.assertEqual(self.store.stats("user-a")["documents"], 0)

    def test_invalid_or_oversized_documents_are_rejected(self):
        with self.assertRaises(ValueError):
            self.store.upsert({"owner_id": "user-a", "source_key": "x", "title": "x", "content": ""})
        with self.assertRaises(ValueError):
            self.store.upsert(self.document(content="x" * 30001))
        with self.assertRaises(ValueError):
            self.store.upsert({**self.document(), "metadata": "not-an-object"})

    def test_batch_ingestion_is_streamed_and_counts_actions(self):
        documents = [
            self.document(content="A star is a luminous sphere of plasma."),
            self.document(content="A star is a luminous sphere of plasma."),
            self.document(content="A star emits light."),
        ]
        result = self.store.ingest(iter(documents), batch_size=2)
        self.assertEqual(result, {"added": 1, "changed": 1, "unchanged": 1})
        self.assertEqual(self.store.stats("user-a")["documents"], 1)

    def test_query_limit_is_bounded(self):
        self.store.upsert(self.document())
        self.assertLessEqual(len(self.store.search("user-a", "star", limit=999)), 20)
        with self.assertRaises(ValueError):
            self.store.search("user-a", "x" * 501)

    def test_like_fallback_is_available(self):
        self.store.upsert(self.document())
        self.store.fts_available = False
        self.assertEqual(len(self.store.search("user-a", "luminous sphere")), 1)


if __name__ == "__main__":
    unittest.main()
