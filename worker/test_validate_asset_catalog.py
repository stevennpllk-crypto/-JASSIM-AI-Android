import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path

from validate_asset_catalog import validate


class AssetCatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.models = self.root / "Models"
        self.models.mkdir()
        self.catalog = self.root / "catalog.json"

    def tearDown(self):
        self.temp.cleanup()

    def write_catalog(self, assets):
        self.catalog.write_text(json.dumps({"schemaVersion": 1, "assets": assets}), encoding="utf-8")

    def write_glb(self, name="sample.glb"):
        data = struct.pack("<III", 0x46546C67, 2, 20) + b"12345678"
        (self.models / name).write_bytes(data)

    def test_empty_catalog_is_valid(self):
        self.write_catalog([])
        self.assertEqual(validate(self.catalog, self.models), 0)

    def test_valid_glb_catalog(self):
        self.write_glb()
        self.write_catalog([{
            "id": "planet-earth",
            "category": "planet",
            "file": "sample.glb",
            "license": "CC-BY-4.0",
            "attribution": "Test asset author",
            "sha256": hashlib.sha256((self.models / "sample.glb").read_bytes()).hexdigest()
        }])
        self.assertEqual(validate(self.catalog, self.models), 1)

    def test_path_traversal_is_rejected(self):
        self.write_catalog([{
            "id": "bad", "category": "model", "file": "../secret.glb",
            "license": "CC0", "attribution": "Author"
        }])
        with self.assertRaises(ValueError):
            validate(self.catalog, self.models)

    def test_bad_glb_header_is_rejected(self):
        (self.models / "bad.glb").write_bytes(b"x" * 24)
        self.write_catalog([{
            "id": "bad", "category": "model", "file": "bad.glb",
            "license": "CC0", "attribution": "Author"
        }])
        with self.assertRaises(ValueError):
            validate(self.catalog, self.models)

    def test_duplicate_asset_ids_are_rejected(self):
        self.write_glb()
        base = {
            "category": "planet", "file": "sample.glb",
            "license": "CC0-1.0", "attribution": "Test author"
        }
        self.write_catalog([
            dict(base, id="earth"),
            dict(base, id="EARTH")
        ])
        with self.assertRaises(ValueError):
            validate(self.catalog, self.models)

    def test_sha256_mismatch_is_rejected(self):
        self.write_glb()
        self.write_catalog([{
            "id": "earth", "category": "planet", "file": "sample.glb",
            "license": "CC0-1.0", "attribution": "Test author",
            "sha256": "0" * 64
        }])
        with self.assertRaises(ValueError):
            validate(self.catalog, self.models)

    def test_missing_sha256_is_rejected(self):
        self.write_glb()
        self.write_catalog([{
            "id": "earth", "category": "planet", "file": "sample.glb",
            "license": "CC0-1.0", "attribution": "Test author"
        }])
        with self.assertRaises(ValueError):
            validate(self.catalog, self.models)

    def test_missing_license_is_rejected(self):
        self.write_glb()
        self.write_catalog([{
            "id": "earth", "category": "planet", "file": "sample.glb",
            "license": "", "attribution": "Test author"
        }])
        with self.assertRaises(ValueError):
            validate(self.catalog, self.models)


if __name__ == "__main__":
    unittest.main()
