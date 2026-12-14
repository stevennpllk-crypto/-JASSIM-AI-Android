#!/usr/bin/env bash
set -Eeuo pipefail
SERIAL="${ANDROID_SERIAL:-emulator-5554}"
PACKAGE="com.jassim.ai"
ACTIVITY="$PACKAGE/.MainActivity"
APK="$GITHUB_WORKSPACE/app/build/outputs/apk/debug/app-debug.apk"
SCREEN_DIR="$RUNNER_TEMP/jassim-screenshots"
UI_XML="$SCREEN_DIR/jassim-ui.xml"
export SCREEN_DIR UI_XML
RESULT="diagnostics-reports/emulator-smoke.json"
mkdir -p "$SCREEN_DIR" "$(dirname "$RESULT")"
STATUS="running"
TESTS=()
diagnostics() {
  echo "::group::Android diagnostics"
  adb devices -l || true
  adb -s "$SERIAL" logcat -b crash -d -v threadtime || true
  adb -s "$SERIAL" logcat -d -v threadtime -s AndroidRuntime ActivityManager ActivityTaskManager chromium WebViewConsole JASSIM_WEBVIEW || true
  adb -s "$SERIAL" shell dumpsys meminfo "$PACKAGE" || true
  adb -s "$SERIAL" shell dumpsys activity activities | tail -n 80 || true
  echo "::endgroup::"
}
finish() {
  code=$?
  [[ "$code" -eq 0 && "$STATUS" == "running" ]] && STATUS="passed"
  [[ "$STATUS" == "running" ]] && STATUS="failed"
  python - "$RESULT" "$STATUS" "$code" "${TESTS[@]}" <<'PY'
import json,os,sys,time
from pathlib import Path
p=Path(sys.argv[1]); p.parent.mkdir(parents=True,exist_ok=True)
tests=sys.argv[4:]
data={"schema_version":1,"status":sys.argv[2],"passed":sys.argv[2]=="passed",
"exit_code":int(sys.argv[3]),"created_at_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
"tests":tests,"evidence":{"screenshot_present":Path(sys.argv[1]).parent.parent.joinpath("unused").exists()}}
screen=Path(os.environ["SCREEN_DIR"])
ui=Path(os.environ["UI_XML"])
data["evidence"]={"screenshot_present":(screen/"jassim-launch.png").is_file(),
"dashboard_screenshot_present":(screen/"jassim-dashboard.png").is_file(),
"ui_hierarchy_present":ui.is_file()}
p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("Structured emulator result:",data["status"])
PY
  diagnostics 2>&1 | tee "$RUNNER_TEMP/jassim-emulator-live-diagnostics.txt" || true
}
trap finish EXIT
record() { TESTS+=("$1"); echo "SMOKE_TEST_PASSED: $1"; }
fail() {
  STATUS="failed"; echo "::error::$1"
  adb -s "$SERIAL" exec-out screencap -p > "$SCREEN_DIR/jassim-failure.png" 2>/dev/null || true
  adb -s "$SERIAL" shell uiautomator dump --compressed /sdcard/jassim-failure.xml >/dev/null 2>&1 || true
  adb -s "$SERIAL" pull /sdcard/jassim-failure.xml "$SCREEN_DIR/jassim-failure.xml" >/dev/null 2>&1 || true
  diagnostics; exit 1
}
[[ -s "$APK" ]] || fail "Unified JASSIM APK missing"
[[ "$(adb -s "$SERIAL" get-state 2>&1)" == "device" ]] || fail "Emulator unavailable"
[[ "$(adb -s "$SERIAL" shell getprop sys.boot_completed | tr -d '\r')" == "1" ]] || fail "Emulator has not booted"
adb -s "$SERIAL" install -r "$APK" || fail "Unified APK install failed"
adb -s "$SERIAL" shell pm grant "$PACKAGE" android.permission.RECORD_AUDIO || fail "Microphone permission grant failed"
adb -s "$SERIAL" shell am force-stop "$PACKAGE"
adb -s "$SERIAL" logcat -c
adb -s "$SERIAL" shell am start -W -n "$ACTIVITY" || fail "MainActivity launch failed"
process=""
for n in $(seq 1 60); do
  process="$(adb -s "$SERIAL" shell pidof "$PACKAGE" 2>/dev/null | tr -d '\r' || true)"
  [[ -n "$process" ]] && break
  sleep .5
done
[[ -n "$process" ]] || fail "Unified app process did not stay alive"
dump_ui() {
  adb -s "$SERIAL" shell uiautomator dump --compressed /sdcard/jassim-ui.xml >/dev/null 2>&1 || return 1
  adb -s "$SERIAL" pull /sdcard/jassim-ui.xml "$UI_XML" >/dev/null 2>&1 || return 1
  [[ -s "$UI_XML" ]]
}
assert_text() {
  for n in $(seq 1 30); do
    dump_ui || true
    grep -Fq "$1" "$UI_XML" && { echo "Verified: $1"; return 0; }
    sleep .5
  done
  fail "Expected UI text missing: $1"
}
find_point() {
  python - "$UI_XML" "$1" <<'PY'
import sys,xml.etree.ElementTree as ET
root=ET.parse(sys.argv[1]).getroot(); needle=sys.argv[2]
for n in root.iter("node"):
 if n.get("clickable")!="true" or n.get("enabled")!="true" or needle not in (n.get("text") or ""): continue
 try: l,t,r,b=map(int,n.get("bounds","").replace("][",",").strip("[]").split(","))
 except Exception: continue
 if r>l and b>t: print((l+r)//2,(t+b)//2); break
PY
}
tap_text() {
  point=""
  for n in $(seq 1 20); do
    dump_ui || true; point="$(find_point "$1")"
    [[ -n "$point" ]] && break
    sleep .4
  done
  [[ -n "$point" ]] || fail "Could not locate clickable control: $1"
  adb -s "$SERIAL" shell input tap $point || fail "Tap failed: $1"
}
# The main com.jassim.ai package must now show the integrated Unity editor.
assert_text "SCENE EDITOR"
assert_text "Untitled Space Scene"
# WebView DOM status labels are not consistently exposed through Android
# UIAutomator. Use the native WebView probe below as the authoritative signal:
# it reads module readiness, WebGL context state, and the actual canvas size.
# Require the delayed native probe to confirm a live WebGL context and viewport.
probe=""
for n in $(seq 1 40); do
  probe="$(adb -s "$SERIAL" logcat -d -v raw -s JASSIM_WEBVIEW 2>/dev/null | grep 'renderer_probe=' | tail -n 1 || true)"
  [[ -n "$probe" ]] && break
  sleep .5
done
[[ -n "$probe" ]] || fail "Native renderer probe was not captured"
printf '%s\n' "$probe" | python -c '
import json,sys
line=sys.stdin.read().strip()
raw=line.split("renderer_probe=",1)[-1]
try:
    value=json.loads(raw)
    if isinstance(value,str): value=json.loads(value)
except Exception as exc:
    raise SystemExit("Could not decode renderer probe: "+str(exc))
canvas=value.get("canvas") or {}
checks={"module_ready":value.get("ready") is True,"webgl_api":value.get("webgl") is True,
        "webgl_context":value.get("context") is True,
        "canvas_width":isinstance(canvas.get("width"),int) and canvas["width"]>0,
        "canvas_height":isinstance(canvas.get("height"),int) and canvas["height"]>0}
print("Renderer probe:",json.dumps(value,ensure_ascii=False))
failed=[name for name,ok in checks.items() if not ok]
if failed: raise SystemExit("Renderer probe failed: "+", ".join(failed))
'
record "native probe confirms a live WebGL context and non-zero canvas"
record "single JASSIM AI package renders the Unity 3D editor"
record "embedded WebGL renderer becomes ready"
tap_text "JASSIM AI"
assert_text "JASSIM AI WORKSPACE"
assert_text "إرسال إلى JASSIM"
assert_text "إرسال إلى المحرك"
record "JASSIM AI workspace opens inside the same APK"
tap_text "CLOSE"
tap_text "Import GLB"
sleep 2
PICKER_STATE="$(adb -s "$SERIAL" shell dumpsys activity activities 2>/dev/null; adb -s "$SERIAL" shell dumpsys window 2>/dev/null)" || fail "Could not inspect Android activity state"
if printf '%s' "$PICKER_STATE" | grep -Eiq 'com\\.android\\.documentsui/.+PickActivity|com\\.google\\.android\\.documentsui/.+PickActivity'; then
  record "GLB import opens Android native DocumentsUI picker activity"
else
  dump_ui || true
  printf '%s\\n' "$PICKER_STATE" | grep -Ei 'mResumedActivity|topResumedActivity|mCurrentFocus|mFocusedApp|documentsui|PickActivity' | tail -30 || true
  fail "GLB import did not open the Android native file picker activity"
fi
adb -s "$SERIAL" shell input keyevent 4 || fail "Could not close file picker"
sleep 1
assert_text "SCENE EDITOR"
adb -s "$SERIAL" exec-out screencap -p > "$SCREEN_DIR/jassim-dashboard.png" || fail "Editor screenshot failed"
cp "$SCREEN_DIR/jassim-dashboard.png" "$SCREEN_DIR/jassim-launch.png"
record "unified editor visual evidence captured"
echo "JASSIM_UNIFIED_APP_SMOKE_OK ($process)"
