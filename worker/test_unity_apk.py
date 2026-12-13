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

    def write_apk(self, path, *, unity_runtime=True, unity_data=True):
        entries = {
            "AndroidManifest.xml": b"manifest",
            "classes.dex": b"dex",
        }
        if unity_runtime:
            entries["lib/arm64-v8a/libunity.so"] = b"unity-runtime"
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

    def test_rejects_android_shell_without_unity_runtime(self):
        apk = self.root / "editor-shell.apk"
        self.write_apk(apk, unity_runtime=False)
        with self.assertRaisesRegex(UnityApkValidationError, "libunity.so"):
            validate_unity_android_apk(apk)

    def test_rejects_package_without_unity_player_data(self):
        apk = self.root / "incomplete-player.apk"
        self.write_apk(apk, unity_data=False)
        with self.assertRaisesRegex(UnityApkValidationError, "player data"):
            validate_unity_android_apk(apk)

    def test_rejects_non_zip_file(self):
        apk = self.root / "not-an-apk.apk"
        apk.write_bytes(b"x" * 12000)
        with self.assertRaisesRegex(UnityApkValidationError, "readable ZIP"):
            validate_unity_android_apk(apk)


if __name__ == "__main__":
    unittest.main()
