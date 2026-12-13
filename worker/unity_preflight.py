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


def expected_project_editor_version(project_root):
    import re

    version_file = Path(project_root) / "ProjectSettings" / "ProjectVersion.txt"
    if not version_file.is_file():
        raise RuntimeError("Unity project version file is missing: " + str(version_file))
    match = re.search(r"^m_EditorVersion:\\s*([^\\s]+)", version_file.read_text(encoding="utf-8"), re.MULTILINE)
    if not match:
        raise RuntimeError("Unity project editor version is not declared")
    return match.group(1)


def validate_editor_version(editor_executable, project_root, runner=None):
    """Verify the installed Editor exactly matches the project's pinned Unity version."""
    import re
    import subprocess

    execute = runner or subprocess.run
    try:
        result = execute(
            [str(Path(editor_executable).expanduser().resolve()), "-version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("Could not query the installed Unity Editor version: " + str(exc)) from exc

    output = result.stdout or ""
    match = re.search(r"\\b\\d{4}\\.\\d+\\.\\d+[abfp]\\d+\\b", output)
    if result.returncode != 0 or not match:
        raise RuntimeError("Unity Editor version probe failed; verify the Editor installation and license.")
    expected = expected_project_editor_version(project_root)
    actual = match.group(0)
    if actual != expected:
        raise RuntimeError(
            "Unity Editor version mismatch: project requires " + expected + ", installed Editor is " + actual
        )
    return actual


def validate_unity_android_installation(editor_executable, project_root, runner=None):
    """Fail closed before polling if the pinned Editor or Android module is unavailable."""
    version = validate_editor_version(editor_executable, project_root, runner=runner)
    android_module = validate_android_support(editor_executable)
    return {"unity_version": version, "android_module": str(android_module)}
