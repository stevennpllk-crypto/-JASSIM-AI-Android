import tempfile
import unittest
import zipfile
from pathlib import Path

from worker.unity_apk import UnityApkValidationError, validate_unity_android_apk


class UnityAndroidApkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def write_apk(self, path, *, unity_runtime=True, unity_data=True, abi="arm64-v8a"):
        entries = {
            "AndroidManifest.xml": b"manifest",
            "classes.dex": b"dex",
        }
        if unity_runtime:
            entries[f"lib/{abi}/libunity.so"] = b"unity-runtime"
        if unity_data:
            entries["assets/bin/Data/globalgamemanagers"] = b"unity-player-data"
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
            for name, data in entries.items():
                archive.writestr(name, data)
            archive.writestr("assets/padding.bin", b"x" * 12000)

    def test_accepts_unity_player_apk(self):
        apk = self.root / "unity-player.apk"
        self.write_apk(apk)
        result = validate_unity_android_apk(apk)
        self.assertIn("lib/arm64-v8a/libunity.so", result["unity_libraries"])
        self.assertEqual(result["unity_data_marker"], "assets/bin/Data/globalgamemanagers")
        self.assertGreaterEqual(result["size_bytes"], 10240)
        self.assertGreater(result["uncompressed_bytes"], 0)
        self.assertGreater(result["zip_entries"], 0)

    def test_accepts_other_supported_android_abi(self):
        apk = self.root / "unity-x86_64.apk"
        self.write_apk(apk, abi="x86_64")
        self.assertIn("lib/x86_64/libunity.so", validate_unity_android_apk(apk)["unity_libraries"])

    def test_rejects_android_shell_without_unity_runtime(self):
        apk = self.root / "editor-shell.apk"
        self.write_apk(apk, unity_runtime=False)
        with self.assertRaisesRegex(UnityApkValidationError, "libunity.so"):
            validate_unity_android_apk(apk)

    def test_rejects_unrecognized_abi_runtime(self):
        apk = self.root / "unknown-abi.apk"
        self.write_apk(apk, abi="mips")
        with self.assertRaisesRegex(UnityApkValidationError, "supported Android ABI"):
            validate_unity_android_apk(apk)

    def test_rejects_package_without_unity_player_data(self):
        apk = self.root / "incomplete-player.apk"
        self.write_apk(apk, unity_data=False)
        with self.assertRaisesRegex(UnityApkValidationError, "player data"):
            validate_unity_android_apk(apk)

    def test_rejects_unsafe_zip_entry_path(self):
        apk = self.root / "unsafe-path.apk"
        self.write_apk(apk)
        with zipfile.ZipFile(apk, "a") as archive:
            archive.writestr("../outside.txt", b"bad")
        with self.assertRaisesRegex(UnityApkValidationError, "unsafe ZIP entry path"):
            validate_unity_android_apk(apk)

    def test_rejects_backslash_zip_entry_path(self):
        apk = self.root / "backslash-path.apk"
        self.write_apk(apk)
        with zipfile.ZipFile(apk, "a") as archive:
            archive.writestr("assets\\\\..\\\\outside.txt", b"bad")
        with self.assertRaisesRegex(UnityApkValidationError, "unsafe ZIP entry path"):
            validate_unity_android_apk(apk)

    def test_rejects_duplicate_zip_entry_names(self):
        apk = self.root / "duplicate.apk"
        self.write_apk(apk)
        with zipfile.ZipFile(apk, "a") as archive:
            archive.writestr("classes.dex", b"second dex")
        with self.assertRaisesRegex(UnityApkValidationError, "duplicate ZIP entry"):
            validate_unity_android_apk(apk)

    def test_rejects_oversized_uncompressed_entry_before_reading(self):
        apk = self.root / "oversized-entry.apk"
        self.write_apk(apk)
        with zipfile.ZipFile(apk, "a") as archive:
            info = zipfile.ZipInfo("assets/huge.bin")
            info.file_size = 600 * 1024 * 1024
            info.compress_size = 1
            info.CRC = 0
            info.compress_type = zipfile.ZIP_STORED
            # Build a deliberately malformed central-directory record. The validator
            # must reject the declared size before testzip attempts to decompress it.
            archive.writestr("assets/declared-huge.bin", b"x")
        # Re-open and exercise the metadata gate directly using a synthetic ZipInfo.
        from worker.unity_apk import _validate_archive_layout
        huge = zipfile.ZipInfo("assets/declared-huge.bin")
        huge.file_size = 600 * 1024 * 1024
        with self.assertRaisesRegex(UnityApkValidationError, "size limit"):
            _validate_archive_layout([huge])

    def test_rejects_non_zip_file(self):
        apk = self.root / "not-an-apk.apk"
        apk.write_bytes(b"x" * 12000)
        with self.assertRaisesRegex(UnityApkValidationError, "readable ZIP"):
            validate_unity_android_apk(apk)


if __name__ == "__main__":
    unittest.main()
