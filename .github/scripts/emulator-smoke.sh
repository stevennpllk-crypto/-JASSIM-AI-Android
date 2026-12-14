#!/usr/bin/env bash
set -Eeuo pipefail

SERIAL="${ANDROID_SERIAL:-emulator-5554}"
PACKAGE="com.jassim.ai"
ACTIVITY="$PACKAGE/.MainActivity"
APK="$GITHUB_WORKSPACE/app/build/outputs/apk/debug/app-debug.apk"
PREVIEW_REMOTE="/sdcard/jassim-emulator-preview.mp4"
PREVIEW_LOCAL="${RUNNER_TEMP:-/tmp}/jassim-emulator-preview.mp4"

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

# Capture a short on-device screen recording while JASSIM is in the foreground.
adb -s "$SERIAL" shell rm -f "$PREVIEW_REMOTE"
adb -s "$SERIAL" shell screenrecord --time-limit 15 "$PREVIEW_REMOTE" || fail "Emulator screen recording failed"
mkdir -p "$(dirname "$PREVIEW_LOCAL")"
adb -s "$SERIAL" pull "$PREVIEW_REMOTE" "$PREVIEW_LOCAL" || fail "Could not retrieve emulator preview video"
adb -s "$SERIAL" shell rm -f "$PREVIEW_REMOTE"
[[ -s "$PREVIEW_LOCAL" ]] || fail "Emulator preview video is missing or empty"
echo "ANDROID_EMULATOR_PREVIEW: $PREVIEW_LOCAL ($(stat -c%s "$PREVIEW_LOCAL") bytes)"
echo "ANDROID_EMULATOR_SMOKE_OK: APK installed, MainActivity foregrounded, process alive ($process), and preview video captured"
