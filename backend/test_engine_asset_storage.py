import hashlib
import json
import sqlite3
import struct
import unittest

from engine_asset_storage import AssetStorageError, get_asset, put_asset


def glb_with_document(value):
    document = json.dumps(value, separators=(",", ":")).encode()
    document += b" " * ((4 - len(document) % 4) % 4)
    chunk = struct.pack("<II", len(document), 0x4E4F534A) + document
    total_length = 12 + len(chunk)
    return struct.pack("<III", 0x46546C67, 2, total_length) + chunk


def valid_glb():
    return glb_with_document({"asset": {"version": "2.0"}})


class EngineAssetStorageTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.content = valid_glb()
        self.digest = hashlib.sha256(self.content).hexdigest()

    def tearDown(self):
        self.db.close()

    def test_round_trip_is_scoped_to_account_and_project(self):
        put_asset(self.db, "user-a", "project-a", "earth-v1", self.content, self.digest)
        stored = get_asset(self.db, "user-a", "project-a", "earth-v1")
        self.assertEqual(stored["content"], self.content)
        self.assertIsNone(get_asset(self.db, "user-b", "project-a", "earth-v1"))
        self.assertIsNone(get_asset(self.db, "user-a", "project-b", "earth-v1"))

    def test_rejects_digest_mismatch_without_writing(self):
        with self.assertRaisesRegex(AssetStorageError, "sha256_mismatch"):
            put_asset(self.db, "user-a", "project-a", "earth-v1", self.content, "0" * 64)
        self.assertIsNone(get_asset(self.db, "user-a", "project-a", "earth-v1"))

    def test_rejects_invalid_glb_even_when_digest_matches(self):
        invalid = b"this is not a glb file"
        with self.assertRaisesRegex(AssetStorageError, "invalid_glb"):
            put_asset(self.db, "user-a", "project-a", "earth-v1",
                      invalid, hashlib.sha256(invalid).hexdigest())
        self.assertIsNone(get_asset(self.db, "user-a", "project-a", "earth-v1"))

    def test_rejects_non_object_glb_asset_header(self):
        invalid = glb_with_document({"asset": ["not", "an", "object"]})
        with self.assertRaisesRegex(AssetStorageError, "invalid_glb_json"):
            put_asset(self.db, "user-a", "project-a", "earth-v1",
                      invalid, hashlib.sha256(invalid).hexdigest())

    def test_rejects_malformed_glb_chunk_length(self):
        invalid = bytearray(self.content)
        struct.pack_into("<I", invalid, 12, 0xFFFFFFFC)
        invalid = bytes(invalid)
        with self.assertRaises(AssetStorageError):
            put_asset(self.db, "user-a", "project-a", "earth-v1",
                      invalid, hashlib.sha256(invalid).hexdigest())

    def test_rejects_invalid_scope_and_content(self):
        for args in (
            ("../user", "project-a", "earth-v1", self.content, self.digest),
            ("user-a", "../project", "earth-v1", self.content, self.digest),
            ("user-a", "project-a", "../earth", self.content, self.digest),
            ("user-a", "project-a", "earth-v1", "not-bytes", self.digest),
            ("user-a", "project-a", "earth-v1", b"", hashlib.sha256(b"").hexdigest()),
        ):
            with self.subTest(args=args), self.assertRaises(AssetStorageError):
                put_asset(self.db, *args)

    def test_duplicate_object_is_not_silently_overwritten(self):
        put_asset(self.db, "user-a", "project-a", "earth-v1", self.content, self.digest)
        with self.assertRaises(sqlite3.IntegrityError):
            put_asset(self.db, "user-a", "project-a", "earth-v1", self.content, self.digest)


if __name__ == "__main__":
    unittest.main()
