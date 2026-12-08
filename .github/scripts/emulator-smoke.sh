#!/usr/bin/env bash
set -Eeuo pipefail

SERIAL="${ANDROID_SERIAL:-emulator-5554}"
PACKAGE="com.jassim.ai"
ACTIVITY="$PACKAGE/.MainActivity"
APK="$GITHUB_WORKSPACE/app/build/outputs/apk/debug/app-debug.apk"

dump_diagnostics() {
  echo "::group::Android emulator diagnostics"
  adb devices -l || true
  adb -s "$SERIAL" shell getprop sys.boot_completed || true
  adb -s "$SERIAL" logcat -b crash -d -v threadtime || true
  adb -s "$SERIAL" logcat -d -v threadtime -s AndroidRuntime ActivityManager ActivityTaskManager System.err || true
  adb -s "$SERIAL" shell dumpsys package "$PACKAGE" || true
  adb -s "$SERIAL" shell dumpsys activity activities | tail -n 120 || true
  echo "::endgroup::"
}

fail() {
  echo "::error::$1"
  dump_diagnostics
  exit 1
}

echo "Workspace: $GITHUB_WORKSPACE"
echo "Working directory: $PWD"
echo "APK path: $APK"

[[ -s "$APK" ]] || fail "Debug APK is missing or empty: $APK"
adb devices -l
state="$(adb -s "$SERIAL" get-state 2>&1)" || fail "Emulator is not available: $state"
[[ "$state" == "device" ]] || fail "Unexpected ADB state: $state"

booted="$(adb -s "$SERIAL" shell getprop sys.boot_completed | tr -d '\r')"
[[ "$booted" == "1" ]] || fail "Emulator has not completed boot (sys.boot_completed=$booted)"

adb -s "$SERIAL" install -r "$APK" || fail "APK installation failed"
adb -s "$SERIAL" shell am force-stop "$PACKAGE"
adb -s "$SERIAL" logcat -c

# am start -W may time out on a slow headless emulator. Capture its result,
# then independently require both a live process and the expected foreground activity.
set +e
start_output="$(adb -s "$SERIAL" shell am start -W -n "$ACTIVITY" 2>&1)"
start_status=$?
set -e
printf '%s\n' "$start_output"
echo "am start exit status: $start_status"

process=""
for attempt in $(seq 1 30); do
  process="$(adb -s "$SERIAL" shell pidof "$PACKAGE" 2>/dev/null | tr -d '\r' || true)"
  [[ -n "$process" ]] && break
  sleep 1
done
[[ -n "$process" ]] || fail "JASSIM process did not stay alive after MainActivity launch"

resumed=""
for attempt in $(seq 1 15); do
  resumed="$(adb -s "$SERIAL" shell dumpsys activity activities | grep -E 'mResumedActivity|topResumedActivity' | tail -n 1 | tr -d '\r' || true)"
  if printf '%s' "$resumed" | grep -Fq "$ACTIVITY"; then
    break
  fi
  sleep 1
done
printf 'Resumed activity: %s\n' "$resumed"
printf '%s' "$resumed" | grep -Fq "$ACTIVITY" || fail "MainActivity is not the resumed foreground activity"

# Wait for the actual Supercomputer web dashboard to render inside the Android WebView.
mkdir -p "$RUNNER_TEMP/jassim-screenshots"
dashboard_rendered=false
for attempt in $(seq 1 30); do
  adb -s "$SERIAL" shell uiautomator dump /sdcard/jassim-ui.xml >/dev/null 2>&1 || true
  adb -s "$SERIAL" pull /sdcard/jassim-ui.xml "$RUNNER_TEMP/jassim-screenshots/jassim-ui.xml" >/dev/null 2>&1 || true
  if [[ -s "$RUNNER_TEMP/jassim-screenshots/jassim-ui.xml" ]] && grep -Eqi 'SUPERCOMPUTER|أدوات سريعة|الدردشة الذكية' "$RUNNER_TEMP/jassim-screenshots/jassim-ui.xml"; then
    dashboard_rendered=true
    break
  fi
  sleep 2
done
adb -s "$SERIAL" shell screencap -p /sdcard/jassim-screen.png || fail "Could not capture emulator screen"
adb -s "$SERIAL" pull /sdcard/jassim-screen.png "$RUNNER_TEMP/jassim-screenshots/jassim-launch.png" || fail "Could not retrieve emulator screenshot"
if [[ "$dashboard_rendered" != "true" ]]; then
  fail "Android app launched but the reference Supercomputer dashboard was not detected in the rendered WebView"
fi

# Capture visual evidence while the emulator-runner still owns a live ADB device.
adb -s "$SERIAL" shell screencap -p /sdcard/jassim-screen.png || fail "Could not capture emulator screen"
adb -s "$SERIAL" pull /sdcard/jassim-screen.png "$RUNNER_TEMP/jassim-screenshots/jassim-launch.png" || fail "Could not retrieve emulator screenshot"
[[ -s "$RUNNER_TEMP/jassim-screenshots/jassim-launch.png" ]] || fail "Screenshot artifact is empty"

echo "ANDROID_EMULATOR_SMOKE_OK: APK installed, MainActivity foregrounded, dashboard rendered, and screenshot captured ($process)"
