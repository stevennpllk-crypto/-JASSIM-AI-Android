"""Validate that an Android package is a Unity Player, not just an Android shell."""
from pathlib import Path, PurePosixPath
import zipfile


class UnityApkValidationError(ValueError):
    """Raised when an APK does not contain the expected Unity Android Player."""


MAX_APK_BYTES = 200 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 1024 * 1024 * 1024
MAX_ENTRY_BYTES = 512 * 1024 * 1024
MAX_ZIP_ENTRIES = 100_000
SUPPORTED_ANDROID_ABIS = {"arm64-v8a", "armeabi-v7a", "x86", "x86_64"}


def _validate_archive_layout(infos):
    """Reject ambiguous or dangerous ZIP layouts before decompressing any entry."""
    if len(infos) > MAX_ZIP_ENTRIES:
        raise UnityApkValidationError("APK contains too many ZIP entries")

    names = set()
    total_uncompressed = 0
    for info in infos:
        name = info.filename
        path = PurePosixPath(name)
        if (
            not name
            or name.startswith("/")
            or "\\\\" in name
            or any(part in ("", ".", "..") for part in name.split("/"))
            or path.is_absolute()
        ):
            raise UnityApkValidationError("APK contains an unsafe ZIP entry path")
        if name in names:
            raise UnityApkValidationError("APK contains duplicate ZIP entry names")
        names.add(name)
        if info.flag_bits & 0x1:
            raise UnityApkValidationError("APK contains an encrypted ZIP entry")
        if info.file_size < 0 or info.file_size > MAX_ENTRY_BYTES:
            raise UnityApkValidationError("APK ZIP entry exceeds the accepted size limit")
        total_uncompressed += info.file_size
        if total_uncompressed > MAX_UNCOMPRESSED_BYTES:
            raise UnityApkValidationError("APK expanded size exceeds the accepted limit")
    return names


def validate_unity_android_apk(apk_path):
    """Validate ZIP integrity and the minimum Unity Android Player signatures.

    A normal Android/WebView APK can contain AndroidManifest.xml and classes.dex.
    A Unity Player must additionally bundle an Android ABI runtime and player data.
    """
    apk = Path(apk_path)
    if not apk.is_file():
        raise UnityApkValidationError("APK file is missing")
    size = apk.stat().st_size
    if size < 10240 or size > MAX_APK_BYTES:
        raise UnityApkValidationError("APK size is outside the accepted range")

    try:
        with zipfile.ZipFile(apk, "r") as archive:
            infos = archive.infolist()
            names = _validate_archive_layout(infos)
            bad_entry = archive.testzip()
            if bad_entry:
                raise UnityApkValidationError("APK ZIP entry is corrupt: " + bad_entry)
            if "AndroidManifest.xml" not in names:
                raise UnityApkValidationError("AndroidManifest.xml is missing")
            if "classes.dex" not in names:
                raise UnityApkValidationError("classes.dex is missing")

            unity_libraries = []
            for name in names:
                parts = name.split("/")
                if len(parts) == 3 and parts[0] == "lib" and parts[2] == "libunity.so":
                    if parts[1] in SUPPORTED_ANDROID_ABIS:
                        unity_libraries.append(name)
            if not unity_libraries:
                raise UnityApkValidationError(
                    "Unity runtime library libunity.so is missing for a supported Android ABI"
                )

            unity_data_markers = {
                "assets/bin/Data/globalgamemanagers",
                "assets/bin/Data/boot.config",
            }
            if not (names & unity_data_markers):
                raise UnityApkValidationError(
                    "Unity player data is missing (globalgamemanagers/boot.config)"
                )

            info_by_name = {info.filename: info for info in infos}
            for required in ("AndroidManifest.xml", "classes.dex"):
                if info_by_name[required].file_size == 0:
                    raise UnityApkValidationError(required + " is empty")
            for library in unity_libraries:
                if info_by_name[library].file_size == 0:
                    raise UnityApkValidationError("Unity runtime library is empty")
            data_marker = next(iter(names & unity_data_markers))
            if info_by_name[data_marker].file_size == 0:
                raise UnityApkValidationError("Unity player data marker is empty")

            return {
                "size_bytes": size,
                "unity_libraries": sorted(unity_libraries),
                "unity_data_marker": data_marker,
                "zip_entries": len(infos),
                "uncompressed_bytes": sum(info.file_size for info in infos),
            }
    except UnityApkValidationError:
        raise
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        raise UnityApkValidationError("APK is not a readable ZIP package") from exc
