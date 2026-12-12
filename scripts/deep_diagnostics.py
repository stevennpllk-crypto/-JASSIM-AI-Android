#!/usr/bin/env python3
"""Deep, non-destructive JASSIM AI diagnostics for build and runtime stages.

Usage:
  python scripts/deep_diagnostics.py --phase prebuild
  python scripts/deep_diagnostics.py --phase postbuild
  python scripts/deep_diagnostics.py --phase postrun

The tool records findings; it never prints secret values, changes production
configuration, restarts services, or attempts destructive repairs.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT_DIR = Path(os.environ.get("JASSIM_DIAGNOSTICS_DIR", ROOT / "diagnostics-reports"))
REPORT_DIR.mkdir(parents=True, exist_ok=True)

@dataclass
class Finding:
    severity: str
    code: str
    area: str
    message: str
    evidence: str = ""
    recommendation: str = ""

FINDINGS: list[Finding] = []
CHECKS = 0

def add(severity: str, code: str, area: str, message: str,
        evidence: str = "", recommendation: str = "") -> None:
    global CHECKS
    CHECKS += 1
    FINDINGS.append(Finding(severity, code, area, message, evidence, recommendation))

def run(command: list[str], timeout: int = 60) -> tuple[int, str]:
    try:
        p = subprocess.run(command, cwd=ROOT, text=True, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout, check=False)
        return p.returncode, p.stdout[-12000:]
    except FileNotFoundError:
        return 127, f"Required executable not found: {command[0]}"
    except subprocess.TimeoutExpired as exc:
        return 124, (exc.stdout or b"").decode(errors="replace")[-4000:] + "\nTimed out"

def exists(path: str, severity: str = "ERROR") -> bool:
    ok = (ROOT / path).exists()
    add("OK" if ok else severity, "FILE_PRESENT" if ok else "FILE_MISSING",
        "repository", f"{path} {'exists' if ok else 'is missing'}",
        recommendation="" if ok else f"Restore or create {path} and check the commit.")
    return ok

def check_python_sources() -> None:
    files = list((ROOT / "backend").glob("*.py")) if (ROOT / "backend").exists() else []
    bad = []
    for path in files:
        try:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (SyntaxError, UnicodeError) as exc:
            bad.append(f"{path.relative_to(ROOT)}: {exc}")
    add("ERROR" if bad else "OK", "PYTHON_SYNTAX", "backend",
        f"{len(bad)} Python syntax issue(s) across {len(files)} backend files",
        "\n".join(bad[:30]), "Fix the reported syntax/encoding errors before running tests.")

def check_dashboard() -> None:
    html_path, js_path = ROOT / "dashboard/index.html", ROOT / "dashboard/app.js"
    if not html_path.exists() or not js_path.exists():
        add("ERROR", "DASHBOARD_FILES", "dashboard", "Dashboard HTML or JavaScript is missing")
        return
    html, js = html_path.read_text(encoding="utf-8"), js_path.read_text(encoding="utf-8")
    ids = set(re.findall(r'\bid=["\']([^"\']+)["\']', html))
    refs = set(re.findall(r'\$\(["\']([^"\']+)["\']\)', js))
    missing = sorted(refs - ids)
    add("ERROR" if missing else "OK", "DASHBOARD_DOM_IDS", "dashboard",
        f"{len(missing)} JavaScript DOM reference(s) do not exist in HTML",
        ", ".join(missing), "Align DOM IDs or guard optional elements.")
    for rel in re.findall(r'''(?:src|href)=["']([^"']+)["']''', html):
        if rel.startswith(("https://", "http://", "data:", "#", "mailto:", "javascript:")):
            continue
        target = (ROOT / "dashboard" / rel.split("?", 1)[0].split("#", 1)[0]).resolve()
        if not target.exists():
            add("ERROR", "DASHBOARD_ASSET_MISSING", "dashboard",
                f"Referenced local asset is missing: {rel}",
                recommendation="Restore the asset or correct its relative path.")

def check_android() -> None:
    manifest = ROOT / "app/src/main/AndroidManifest.xml"
    if not manifest.exists():
        add("ERROR", "ANDROID_MANIFEST_MISSING", "android", "Android manifest is missing")
        return
    try:
        root = ET.parse(manifest).getroot()
        ns = "{http://schemas.android.com/apk/res/android}"
        activities = [node for node in root.iter() if node.tag.endswith("activity")]
        launcher = any(
            any(child.tag.endswith("intent-filter") and
                any(grand.get(ns + "name") == "android.intent.action.MAIN"
                    for grand in child.iter())
                for child in node)
            for node in activities
        )
        add("OK" if launcher else "ERROR", "ANDROID_LAUNCHER", "android",
            "Launcher activity is declared" if launcher else "No launcher activity found",
            recommendation="Declare an exported launcher activity with MAIN/LAUNCHER intent filters.")
    except ET.ParseError as exc:
        add("ERROR", "ANDROID_MANIFEST_XML", "android", "Manifest XML is invalid", str(exc))

def check_secrets() -> None:
    # Detect likely hard-coded credentials without ever echoing their values.
    patterns = [
        re.compile(r'(?i)(?:api[_-]?key|secret|password|access[_-]?token)\s*[:=]\s*["\']([^"\']{12,})["\']'),
        re.compile(r'gh[pousr]_[A-Za-z0-9]{30,}'),
        re.compile(r'(?i)-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
    ]
    scan_roots = [ROOT / "backend", ROOT / "dashboard", ROOT / "app", ROOT / ".github"]
    hits = []
    for base in scan_roots:
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix.lower() in {".png", ".jpg", ".jpeg", ".apk", ".jar", ".class"}:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeError, OSError):
                continue
            if any(p.search(text) for p in patterns):
                hits.append(str(path.relative_to(ROOT)))
    add("ERROR" if hits else "OK", "POSSIBLE_SECRET", "security",
        f"Possible hard-coded credential pattern in {len(hits)} file(s)",
        ", ".join(sorted(set(hits))),
        "Move credentials to the deployment secret store and rotate any exposed credential. Values are intentionally never printed.")

def check_connection() -> None:
    registry = ROOT / "dashboard/connection.json"
    if not registry.exists():
        add("WARN", "CONNECTION_REGISTRY", "runtime", "Connection registry is absent")
        return
    try:
        data = json.loads(registry.read_text(encoding="utf-8"))
        url = str(data.get("url", "")).strip().rstrip("/")
        registry_status = str(data.get("status", "")).strip().lower()
        if registry_status == "unavailable" and not url:
            add("WARN", "PRIVATE_RUNTIME_NOT_PROVISIONED", "runtime",
                "Private runtime is intentionally marked unavailable; no unverified endpoint will be contacted",
                recommendation="Configure a verified free HTTPS host and private Ollama runtime, then set the registry to configured only after /health and /ready pass.")
            return
        if not url.startswith("https://"):
            add("ERROR", "CONNECTION_HTTPS", "runtime",
                "Configured service URL is absent or is not HTTPS",
                recommendation="Configure a verified HTTPS endpoint; do not disable Android transport security.")
            return
        if os.environ.get("JASSIM_SKIP_LIVE_CHECKS") == "1":
            add("WARN", "LIVE_CHECK_SKIPPED", "runtime", "Live endpoint checks were explicitly skipped")
            return
        for endpoint in ("/health", "/ready"):
            try:
                req = urllib.request.Request(url + endpoint, headers={"User-Agent": "JASSIM-Deep-Diagnostics/1.0"})
                with urllib.request.urlopen(req, timeout=8) as response:
                    body = response.read(65536).decode("utf-8", errors="replace")
                    status = response.status
                payload: Any = json.loads(body) if body.lstrip().startswith("{") else {}
                if endpoint == "/health":
                    good = 200 <= status < 300
                else:
                    good = 200 <= status < 300 and payload.get("ready") is True and payload.get("engine") == "private-ollama"
                add("OK" if good else "ERROR", "ENDPOINT_" + endpoint[1:].upper(), "runtime",
                    f"{endpoint} returned HTTP {status}; readiness={'ready' if good else 'not confirmed'}",
                    json.dumps({k: payload.get(k) for k in ("ready", "engine", "ollama_reachable", "model_ready") if k in payload}),
                    "Check service process, reverse proxy, Ollama reachability, and configured model.")
            except urllib.error.HTTPError as exc:
                # Live service failures are reported as warnings here because the
                # dedicated CI readiness gate below performs the authoritative,
                # retrying check. Diagnostics must not prevent APK/emulator tests
                # from running merely because a deployment is temporarily busy.
                add("WARN", "ENDPOINT_HTTP_STATUS", "runtime",
                    f"{endpoint} returned HTTP {exc.code}; dedicated readiness gate will verify service availability",
                    recommendation="Inspect the service response and Railway logs if the readiness gate also fails.")
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                add("WARN", "ENDPOINT_UNREACHABLE", "runtime",
                    f"{endpoint} could not be verified ({type(exc).__name__}); dedicated readiness gate will verify service availability",
                    recommendation="Inspect host availability, HTTPS certificate, tunnel, and server logs if the readiness gate also fails.")
    except (json.JSONDecodeError, OSError) as exc:
        add("ERROR", "CONNECTION_JSON", "runtime", "Connection registry is invalid", str(exc))

def check_build_artifact() -> None:
    apk = ROOT / "app/build/outputs/apk/debug/app-debug.apk"
    if not apk.exists():
        # The Gradle build step is the authoritative gate. This diagnostic
        # also runs with always(), including when an earlier gate skipped Gradle.
        add("WARN", "APK_MISSING", "build", "Debug APK was not produced; inspect the Gradle build step outcome",
            recommendation="If Gradle ran, inspect assembleDebug output; if an earlier gate failed, resolve that gate first.")
        return
    import zipfile
    try:
        with zipfile.ZipFile(apk) as archive:
            bad = archive.testzip()
            names = set(archive.namelist())
            missing = {"AndroidManifest.xml", "classes.dex"} - names
        good = bad is None and not missing and apk.stat().st_size > 10240
        add("OK" if good else "ERROR", "APK_INTEGRITY", "build",
            f"APK integrity {'passed' if good else 'failed'}; size={apk.stat().st_size} bytes",
            f"bad_entry={bad}; missing={sorted(missing)}",
            "Rebuild APK and inspect Gradle/package task errors.")
    except (OSError, zipfile.BadZipFile) as exc:
        add("ERROR", "APK_CORRUPT", "build", "APK could not be read as a valid ZIP", str(exc))

def check_runtime_tools() -> None:
    for tool in ("python", "git", "java", "gradle", "adb", "node", "docker"):
        path = shutil.which(tool)
        severity = "WARN" if tool in ("adb", "docker", "node") else "ERROR"
        add("OK" if path else severity, "TOOL_" + tool.upper(), "environment",
            f"{tool}: {path}" if path else f"{tool} is not installed on this runner",
            recommendation=f"Install or configure {tool} if required by this stage.")

def analyze_log_file(path: Path) -> None:
    """Extract actionable build/runtime failures from a captured text log."""
    if not path.exists():
        add("ERROR", "LOG_FILE_MISSING", "diagnostics", "Requested log file does not exist",
            str(path), "Pass an existing Gradle, logcat, server, or emulator log.")
        return
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        add("ERROR", "LOG_READ_FAILED", "diagnostics", "Could not read diagnostic log", str(exc))
        return
    rules = [
        ("FATAL", re.compile(r"FATAL EXCEPTION|Fatal signal|SIGSEGV|ANR in ", re.I), "Runtime crash or ANR"),
        ("ERROR", re.compile(r"\b(FAILURE: Build failed|BUILD FAILED|Execution failed for task|Could not resolve|Could not find|AAPT: error|Manifest merger failed)\b", re.I), "Build or dependency failure"),
        ("ERROR", re.compile(r"\b(Traceback \(most recent call last\)|Unhandled exception|uncaught exception|SyntaxError|ModuleNotFoundError)\b", re.I), "Unhandled application exception"),
        ("ERROR", re.compile(r"\b(HTTP 5\d\d|connection refused|ECONNREFUSED|timed out|UnknownHostException|SSLHandshakeException)\b", re.I), "Service/network failure"),
        ("WARN", re.compile(r"\b(Warning:|DeprecationWarning|W/ActivityManager|StrictMode)\b", re.I), "Runtime or toolchain warning"),
    ]
    matches = []
    for idx, line in enumerate(lines):
        for severity, pattern, label in rules:
            if pattern.search(line):
                # Keep a short context window, never dump entire logs into reports.
                context = " | ".join(x.strip() for x in lines[max(0, idx-1):min(len(lines), idx+3)])
                context = re.sub(r"(?i)(authorization: bearer|api[_-]?key|password|secret)(\s*[:=]\s*)\S+", r"\1\2[REDACTED]", context)
                matches.append((severity, label, idx + 1, context[:1200]))
                break
    if not matches:
        add("OK", "LOG_SCAN_CLEAN", "diagnostics",
            f"No recognized fatal/build/network patterns in {len(lines)} log lines",
            str(path))
        return
    # Deduplicate adjacent repeated Android system warnings and cap report volume.
    compact = []
    seen = set()
    for item in matches:
        key = (item[0], item[1], item[3][:180])
        if key not in seen:
            seen.add(key)
            compact.append(item)
    for severity, label, line_no, context in compact[:60]:
        add(severity, "LOG_PATTERN_" + re.sub(r"[^A-Z0-9]+", "_", label.upper()).strip("_"),
            "log-analysis", f"{label} at line {line_no}", context,
            "Inspect the first causal error and its stack trace; later errors may be cascading symptoms.")

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("prebuild", "postbuild", "postrun"), required=True)
    parser.add_argument("--log-file", help="Optional captured build, server, or emulator log to analyze")
    args = parser.parse_args()
    if args.log_file:
        analyze_log_file(Path(args.log_file))
    started = time.time()
    exists("backend/server.py")
    exists("dashboard/index.html")
    exists("dashboard/app.js")
    exists("app/src/main/AndroidManifest.xml")
    check_python_sources()
    check_dashboard()
    check_android()
    check_secrets()
    if args.phase == "prebuild":
        check_runtime_tools()
        check_connection()
    elif args.phase == "postbuild":
        check_build_artifact()
    else:
        check_build_artifact()
        check_connection()
        # CI runner has no authenticated end-user session by default. We only
        # report emulator evidence when the smoke test exported an explicit marker.
        marker = Path(os.environ.get("JASSIM_SMOKE_RESULT", REPORT_DIR / "emulator-smoke.json"))
        if marker.exists():
            try:
                evidence = json.loads(marker.read_text(encoding="utf-8"))
                passed = evidence.get("passed") is True
                add("OK" if passed else "ERROR", "EMULATOR_SMOKE_EVIDENCE", "android",
                    "Emulator smoke marker reports pass" if passed else "Emulator smoke marker reports failure",
                    json.dumps(evidence)[:2000])
            except (OSError, json.JSONDecodeError) as exc:
                add("ERROR", "EMULATOR_MARKER_INVALID", "android", "Emulator evidence marker is invalid", str(exc))
        else:
            add("WARN", "EMULATOR_EVIDENCE_MISSING", "android",
                "No structured emulator result marker was found",
                recommendation="Have the smoke script write emulator-smoke.json with tested controls and outcomes.")
    errors = sum(x.severity == "ERROR" for x in FINDINGS)
    warnings = sum(x.severity == "WARN" for x in FINDINGS)
    report = {
        "tool": "JASSIM Deep Diagnostics", "version": "1.0.0", "phase": args.phase,
        "created_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "duration_seconds": round(time.time() - started, 2),
        "summary": {"checks": CHECKS, "errors": errors, "warnings": warnings,
                    "status": "FAIL" if errors else ("WARN" if warnings else "PASS")},
        "findings": [asdict(x) for x in FINDINGS],
    }
    stamp = f"{int(time.time())}-{args.phase}"
    json_path = REPORT_DIR / f"deep-diagnostics-{stamp}.json"
    md_path = REPORT_DIR / f"deep-diagnostics-{stamp}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    rows = [
        "# JASSIM AI — Deep Diagnostics",
        "",
        f"- Phase: **{args.phase}**",
        f"- Status: **{report['summary']['status']}**",
        f"- Checks: {CHECKS}; errors: {errors}; warnings: {warnings}",
        "",
        "| Severity | Code | Area | Finding |",
        "|---|---|---|---|",
    ]
    for f in FINDINGS:
        rows.append("| " + " | ".join(str(v).replace("|", "\\|").replace("\n", " ") for v in
                    (f.severity, f.code, f.area, f.message)) + " |")
        if f.evidence or f.recommendation:
            rows.extend(["", f"**Evidence:** {f.evidence or 'None'}",
                         f"**Recommendation:** {f.recommendation or 'None'}", ""])
    md_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False))
    print(f"JSON report: {json_path.relative_to(ROOT)}")
    print(f"Markdown report: {md_path.relative_to(ROOT)}")
    return 1 if errors else 0

if __name__ == "__main__":
    raise SystemExit(main())
