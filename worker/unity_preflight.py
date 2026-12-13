"""Preflight checks for Unity Android build capability."""
from pathlib import Path


def android_support_candidates(editor_executable):
    editor_dir = Path(editor_executable).expanduser().resolve().parent
    return (
        editor_dir / "Data" / "PlaybackEngines" / "AndroidPlayer",
        editor_dir / "PlaybackEngines" / "AndroidPlayer",
        editor_dir.parent / "PlaybackEngines" / "AndroidPlayer",
    )


def validate_android_support(editor_executable):
    candidates = android_support_candidates(editor_executable)
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    expected = " or ".join(str(path) for path in candidates[:2])
    raise RuntimeError(
        "Unity Android Build Support is missing. Install the Android Build Support "
        "module (including SDK/NDK and OpenJDK) for this Unity 6 Editor. Expected: "
        + expected
    )
