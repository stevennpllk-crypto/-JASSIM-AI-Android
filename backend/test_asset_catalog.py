import hashlib
import unittest

from asset_catalog import (
    AssetValidationError,
    validate_asset,
    validate_https_url,
    validate_manifest,
    verify_sha256,
    register_asset,
    list_assets,
)


def sample_asset(**overrides):
    record = {
        "asset_id": "earth-v1",
        "name": "Earth",
        "kind": "planet",
        "format": "glb",
        "url": "https://assets.example.org/earth.glb",
        "sha256": "a" * 64,
        "license": "CC-BY-4.0",
        "attribution": "Example creator",
        "size_bytes": 1024,
    }
    record.update(overrides)
    return record


class AssetCatalogTests(unittest.TestCase):
    def test_valid_asset_is_normalized(self):
        asset = validate_asset(sample_asset(format="GLB"))
        self.assertEqual(asset["format"], "glb")
        self.assertEqual(asset["asset_id"], "earth-v1")

    def test_rejects_http_and_local_hosts(self):
        for url in ("http://assets.example.org/a.glb",
                    "https://localhost/a.glb",
                    "https://127.0.0.1/a.glb",
                    "https://192.168.1.10/a.glb"):
            with self.subTest(url=url), self.assertRaises(AssetValidationError):
                validate_https_url(url)

    def test_rejects_credentials_and_nonstandard_ports(self):
        for url in ("https://user:pass@assets.example.org/a.glb",
                    "https://assets.example.org:8443/a.glb"):
            with self.subTest(url=url), self.assertRaises(AssetValidationError):
                validate_https_url(url)

    def test_requires_license_and_attribution(self):
        record = sample_asset()
        del record["license"]
        with self.assertRaises(AssetValidationError):
            validate_asset(record)

    def test_rejects_duplicate_ids(self):
        with self.assertRaises(AssetValidationError):
            validate_manifest([sample_asset(), sample_asset()])

    def test_rejects_oversized_assets(self):
        with self.assertRaises(AssetValidationError):
            validate_asset(sample_asset(size_bytes=100 * 1024 * 1024 + 1))

    def test_rejects_unknown_format(self):
        with self.assertRaises(AssetValidationError):
            validate_asset(sample_asset(format="obj"))

    def test_verifies_content_digest(self):
        data = b"jassim-glb-test"
        digest = hashlib.sha256(data).hexdigest()
        self.assertTrue(verify_sha256(data, digest))
        self.assertFalse(verify_sha256(data, "0" * 64))


if __name__ == "__main__":
    unittest.main()

    def test_catalog_persists_assets_per_account_and_project(self):
        import sqlite3
        db = sqlite3.connect(":memory:")
        asset = sample_asset()
        register_asset(db, "user-a", "project-a", asset)
        register_asset(db, "user-b", "project-a", sample_asset(asset_id="mars-v1", name="Mars"))
        self.assertEqual(len(list_assets(db, "user-a", "project-a")), 1)
        self.assertEqual(list_assets(db, "user-a", "project-a")[0]["asset_id"], "earth-v1")
        self.assertEqual(list_assets(db, "user-b", "project-a")[0]["asset_id"], "mars-v1")
        self.assertEqual(list_assets(db, "user-a", "project-b"), [])
        db.close()

    def test_catalog_rejects_duplicate_asset_for_same_account(self):
        import sqlite3
        db = sqlite3.connect(":memory:")
        register_asset(db, "user-a", "project-a", sample_asset())
        with self.assertRaises(sqlite3.IntegrityError):
            register_asset(db, "user-a", "project-a", sample_asset())
        db.close()
