"""Validate that an Android package is a Unity Player, not just an Android shell."""
from pathlib import Path
import zipfile


class UnityApkValidationError(ValueError):
    """Raised when an APK does not contain the expected Unity Android Player."""


def validate_unity_android_apk(apk_path):
    """Validate ZIP integrity and the minimum Unity Android Player signatures.

    A normal Android/WebView APK can contain AndroidManifest.xml and classes.dex.
    A Unity Player must additionally bundle libunity.so and Unity player data.
    """
    apk = Path(apk_path)
    if not apk.is_file():
        raise UnityApkValidationError("APK file is missing")
    size = apk.stat().st_size
    if size < 10240 or size > 200 * 1024 * 1024:
        raise UnityApkValidationError("APK size is outside the accepted range")

    try:
        with zipfile.ZipFile(apk, "r") as archive:
            bad_entry = archive.testzip()
            if bad_entry:
                raise UnityApkValidationError("APK ZIP entry is corrupt: " + bad_entry)
            names = set(archive.namelist())
            if "AndroidManifest.xml" not in names:
                raise UnityApkValidationError("AndroidManifest.xml is missing")
            if "classes.dex" not in names:
                raise UnityApkValidationError("classes.dex is missing")

            unity_libraries = [
                name for name in names
                if name.startswith("lib/") and name.endswith("/libunity.so")
            ]
            if not unity_libraries:
                raise UnityApkValidationError("Unity runtime library libunity.so is missing")

            unity_data_markers = {
                "assets/bin/Data/globalgamemanagers",
                "assets/bin/Data/boot.config",
            }
            if not (names & unity_data_markers):
                raise UnityApkValidationError(
                    "Unity player data is missing (globalgamemanagers/boot.config)"
                )

            for required in ("AndroidManifest.xml", "classes.dex"):
                if archive.getinfo(required).file_size == 0:
                    raise UnityApkValidationError(required + " is empty")
            for library in unity_libraries:
                if archive.getinfo(library).file_size == 0:
                    raise UnityApkValidationError("Unity runtime library is empty")
            data_marker = next(iter(names & unity_data_markers))
            if archive.getinfo(data_marker).file_size == 0:
                raise UnityApkValidationError("Unity player data marker is empty")

            return {
                "size_bytes": size,
                "unity_libraries": sorted(unity_libraries),
                "unity_data_marker": data_marker,
            }
    except UnityApkValidationError:
        raise
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        raise UnityApkValidationError("APK is not a readable ZIP package") from exc
