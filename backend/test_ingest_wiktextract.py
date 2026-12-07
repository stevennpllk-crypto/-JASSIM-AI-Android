import gzip
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from ingest_wiktextract import create_store, iter_documents, record_to_document
from knowledge import SHARED_KNOWLEDGE_OWNER


class WiktextractImporterTests(unittest.TestCase):
    def record(self):
        return {
            "word": "نجم",
            "lang": "Arabic",
            "lang_code": "ar",
            "pos": "noun",
            "senses": [{
                "glosses": ["A luminous astronomical object."],
                "examples": [{"text": "The star is visible tonight."}],
            }],
            "translations": [{"word": "star", "lang": "English"}],
            "synonyms": ["جرم سماوي"],
            "antonyms": [],
            "forms": [{"form": "نجوم"}],
            "sounds": [{"ipa": "/nad͡ʒm/"}],
        }

    def test_explicit_database_path_overrides_database_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "explicit.sqlite3"
            with patch.dict("os.environ", {"DATABASE_URL": "postgresql://invalid.invalid/jassim"}):
                store = create_store(path)
            self.assertEqual(store.backend, "sqlite")
            self.assertEqual(store.stats("isolated-test")["documents"], 0)

    def test_record_conversion_keeps_metadata_and_attribution(self):
        document = record_to_document(self.record(), edition="en")
        self.assertIsNotNone(document)
        self.assertEqual(document["owner_id"], SHARED_KNOWLEDGE_OWNER)
        self.assertEqual(document["language"], "ar")
        self.assertIn("A luminous astronomical object.", document["content"])
        self.assertIn("Gloss language: English", document["content"])
        self.assertIn("star (English)", document["content"])
        self.assertIn("The star is visible tonight.", document["content"])
        self.assertEqual(document["license_name"], "CC BY-SA 4.0 / GFDL (Wiktionary-derived)")
        self.assertIn("wiktionary.org/wiki/", document["source_url"])
        self.assertEqual(document["metadata"]["attribution"], "Wiktionary contributors; Kaikki / Wiktextract")

    def test_language_filter_and_missing_glosses_are_applied(self):
        german = dict(self.record(), lang="German", lang_code="de")
        self.assertIsNone(record_to_document(german, languages=("ar", "en", "fr")))
        no_gloss = dict(self.record(), senses=[])
        self.assertIsNone(record_to_document(no_gloss))

    def test_iter_documents_streams_compressed_jsonl(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.jsonl.gz"
            records = [self.record(), dict(self.record(), word="كوكب")]
            with gzip.open(path, "wt", encoding="utf-8") as handle:
                for record in records:
                    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            docs = list(iter_documents(
                path, edition="en", languages=("ar",), owner_id="admin-import-test"))
        self.assertEqual(len(docs), 2)
        self.assertEqual(docs[0]["owner_id"], "admin-import-test")
        self.assertEqual(docs[1]["owner_id"], "admin-import-test")
        self.assertEqual(docs[0]["language"], "ar")
        self.assertNotEqual(docs[0]["source_key"], docs[1]["source_key"])


if __name__ == "__main__":
    unittest.main()
