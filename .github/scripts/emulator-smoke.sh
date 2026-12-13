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
  adb -s "$SERIAL" logcat -d -v threadtime -s AndroidRuntime ActivityManager ActivityTaskManager System.err chromium WebViewConsole || true
  echo "=== Last Android ANR report (best effort) ==="
  adb -s "$SERIAL" shell dumpsys activity lastanr || true
  echo "=== App CPU and memory snapshot ==="
  adb -s "$SERIAL" shell dumpsys cpuinfo | head -n 80 || true
  adb -s "$SERIAL" shell dumpsys meminfo "$PACKAGE" || true
  adb -s "$SERIAL" shell dumpsys package "$PACKAGE" || true
  adb -s "$SERIAL" shell dumpsys activity activities | tail -n 120 || true
  echo "::endgroup::"
}

SMOKE_RESULT="diagnostics-reports/emulator-smoke.json"
SMOKE_TESTS=()
SMOKE_STATUS="running"
mkdir -p "$(dirname "$SMOKE_RESULT")"

write_smoke_result() {
  local code=$?
  if [[ "$code" -eq 0 && "$SMOKE_STATUS" == "running" ]]; then
    SMOKE_STATUS="passed"
  elif [[ "$SMOKE_STATUS" == "running" ]]; then
    SMOKE_STATUS="failed"
  fi
  export SMOKE_EXIT_CODE="$code" SMOKE_STATUS
  export SMOKE_TESTS_JSON
  SMOKE_TESTS_JSON="$(printf '%s\n' "${SMOKE_TESTS[@]}" | python -c 'import json,sys; print(json.dumps([x.strip() for x in sys.stdin if x.strip()]))')"
  export SMOKE_SCREENSHOT="$RUNNER_TEMP/jassim-screenshots/jassim-launch.png"
  export SMOKE_DASHBOARD_SCREENSHOT="$RUNNER_TEMP/jassim-screenshots/jassim-dashboard.png"
  export SMOKE_UI="$RUNNER_TEMP/jassim-screenshots/jassim-ui.xml"
  python - "$SMOKE_RESULT" <<'PY'
import json, os, sys, time
from pathlib import Path
p=Path(sys.argv[1]); p.parent.mkdir(parents=True, exist_ok=True)
def present(name):
    return Path(os.environ[name]).is_file() if os.environ.get(name) else False
data={
  "schema_version": 1,
  "status": os.environ.get("SMOKE_STATUS","failed"),
  "passed": os.environ.get("SMOKE_STATUS") == "passed",
  "exit_code": int(os.environ.get("SMOKE_EXIT_CODE","1")),
  "created_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
  "tests": json.loads(os.environ.get("SMOKE_TESTS_JSON","[]")),
  "evidence": {"screenshot_present": present("SMOKE_SCREENSHOT"),
               "dashboard_screenshot_present": present("SMOKE_DASHBOARD_SCREENSHOT"),
               "ui_hierarchy_present": present("SMOKE_UI")}
}
p.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print(f"Structured emulator result written: {p} ({data['status']})")
PY
}
trap 'write_smoke_result; { echo "Collected inside emulator-smoke.sh before emulator teardown."; dump_diagnostics; } 2>&1 | tee "$RUNNER_TEMP/jassim-emulator-live-diagnostics.txt" || true' EXIT

record_test() {
  SMOKE_TESTS+=("$1")
  echo "SMOKE_TEST_PASSED: $1"
}

fail() {
  SMOKE_STATUS="failed"
  echo "::error::$1"
  mkdir -p "$RUNNER_TEMP/jassim-screenshots"
  # Preserve the actual failure screen before any recovery tap or emulator teardown.
  adb -s "$SERIAL" exec-out screencap -p > "$RUNNER_TEMP/jassim-screenshots/jassim-failure.png" 2>/dev/null || true
  adb -s "$SERIAL" shell uiautomator dump --compressed /sdcard/jassim-failure-ui.xml >/dev/null 2>&1 || true
  adb -s "$SERIAL" pull /sdcard/jassim-failure-ui.xml "$RUNNER_TEMP/jassim-screenshots/jassim-failure-ui.xml" >/dev/null 2>&1 || true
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
# Grant Android runtime microphone permission before WebView requests audio capture.
adb -s "$SERIAL" shell pm grant "$PACKAGE" android.permission.RECORD_AUDIO || fail "Could not grant Android RECORD_AUDIO permission"
adb -s "$SERIAL" shell appops set "$PACKAGE" RECORD_AUDIO allow || fail "Could not allow microphone AppOp"
permission_state="$(adb -s "$SERIAL" shell dumpsys package "$PACKAGE" | grep -F -A 2 'android.permission.RECORD_AUDIO' | tr -d '\r' || true)"
printf 'Microphone permission state:\n%s\n' "$permission_state"
printf '%s' "$permission_state" | grep -Fq 'granted=true' || fail "Android RECORD_AUDIO permission is not granted"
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
for attempt in $(seq 1 60); do
  process="$(adb -s "$SERIAL" shell pidof "$PACKAGE" 2>/dev/null | tr -d '\r' || true)"
  [[ -n "$process" ]] && break
  sleep 0.5
done
[[ -n "$process" ]] || fail "JASSIM process did not stay alive after MainActivity launch"

resumed=""
for attempt in $(seq 1 30); do
  resumed="$(adb -s "$SERIAL" shell dumpsys activity activities | grep -E 'mResumedActivity|topResumedActivity' | tail -n 1 | tr -d '\r' || true)"
  if printf '%s' "$resumed" | grep -Fq "$ACTIVITY"; then
    break
  fi
  sleep 0.5
done
printf 'Resumed activity: %s\n' "$resumed"
printf '%s' "$resumed" | grep -Fq "$ACTIVITY" || fail "MainActivity is not the resumed foreground activity"

# Wait for the actual Supercomputer web dashboard to render inside the Android WebView.
mkdir -p "$RUNNER_TEMP/jassim-screenshots"
UI_XML="$RUNNER_TEMP/jassim-screenshots/jassim-ui.xml"

# A cold Pixel 2 AVD can temporarily show a system-level Pixel Launcher ANR
# dialog over the app. Recover only that launcher dialog; never dismiss JASSIM
# errors or silently accept a failed dashboard render.
recover_launcher_anr() {
  # Reuse the hierarchy captured by the caller's current poll. A second
  # UIAutomator dump here duplicates the dashboard poll and adds ADB latency.
  [[ -s "$UI_XML" ]] || return 0
  if ! grep -Fq "Pixel Launcher isn't responding" "$UI_XML"; then
    return 0
  fi
  local point
  point="$(python - "$UI_XML" <<'PY'
import sys, xml.etree.ElementTree as ET
root = ET.parse(sys.argv[1]).getroot()
for node in root.iter("node"):
    if node.get("text") == "Wait" and node.get("clickable") == "true":
        try:
            left, top, right, bottom = map(int, node.get("bounds", "").replace("][", ",").strip("[]").split(","))
        except Exception:
            continue
        if right > left and bottom > top:
            print((left + right) // 2, (top + bottom) // 2)
            break
PY
)"
  if [[ -n "$point" ]]; then
    echo "Recovering transient Pixel Launcher ANR dialog by selecting Wait."
    adb -s "$SERIAL" shell input tap $point || true
    sleep 4
  fi
}

dashboard_rendered=false
for attempt in $(seq 1 60); do
  # Capture one hierarchy per poll, then reuse it for both launcher recovery
  # and dashboard detection instead of issuing duplicate ADB dump/pull calls.
  adb -s "$SERIAL" shell uiautomator dump --compressed /sdcard/jassim-ui.xml >/dev/null 2>&1 || true
  adb -s "$SERIAL" pull /sdcard/jassim-ui.xml "$UI_XML" >/dev/null 2>&1 || true
  if (( attempt == 1 || attempt % 5 == 0 )); then
    recover_launcher_anr
  fi
  if [[ -s "$UI_XML" ]] && grep -Eqi 'SUPERCOMPUTER|أدوات سريعة|الدردشة الذكية' "$UI_XML"; then
    dashboard_rendered=true
    break
  fi
  sleep 0.5
done
if [[ "$dashboard_rendered" != "true" ]]; then
  fail "Android app launched but the reference Supercomputer dashboard was not detected in the rendered WebView"
fi

# Exercise the visible navigation and account-settings entry point on the live emulator.
# This is a real tap test, not only a DOM/ID or process-start check.
UI_XML="$RUNNER_TEMP/jassim-screenshots/jassim-ui.xml"
dump_ui() {
  # The initial dashboard-render loop already handles the known Pixel Launcher
  # ANR. Do not perform a second full UIAutomator dump before every interaction:
  # the dashboard has been verified and each caller refreshes the hierarchy.
  adb -s "$SERIAL" shell uiautomator dump --compressed /sdcard/jassim-ui.xml >/dev/null 2>&1 || return 1
  adb -s "$SERIAL" pull /sdcard/jassim-ui.xml "$UI_XML" >/dev/null 2>&1 || return 1
  [[ -s "$UI_XML" ]]
}
find_clickable_point() {
  python - "$UI_XML" "$1" <<'PY'
import sys, xml.etree.ElementTree as ET
root=ET.parse(sys.argv[1]).getroot()
needle=sys.argv[2]
for node in root.iter("node"):
    if node.get("clickable") != "true" or node.get("enabled") != "true":
        continue
    if needle not in (node.get("text") or ""):
        continue
    bounds=node.get("bounds", "")
    try:
        left,top,right,bottom=map(int,bounds.replace("][",",").strip("[]").split(","))
    except Exception:
        continue
    if right>left and bottom>top:
        print((left+right)//2, (top+bottom)//2)
        break
PY
}
scroll_to_page_top() {
  # Restore vertical WebView position first.
  for attempt in 1 2 3; do
    adb -s "$SERIAL" shell input swipe 500 180 500 1350 300 || true
    sleep 0.3
  done
}
scroll_sidebar_to_control() {
  # The navigation rail is RTL. Depending on WebView scroll-origin behavior,
  # the next destination may be revealed by either physical swipe direction.
  # Try each direction to its limit and inspect live accessibility bounds after
  # every gesture; never assume that a swipe changed the scroll position.
  for gesture in "120 92 930 92" "930 92 120 92"; do
    for attempt in 1 2 3 4; do
      read -r start_x start_y end_x end_y <<< "$gesture"
      adb -s "$SERIAL" shell input swipe "$start_x" "$start_y" "$end_x" "$end_y" 350 || true
      sleep 0.4
      dump_ui || true
      [[ -n "$(find_clickable_point "$1")" ]] && return 0
    done
  done
  return 1
}
tap_visible_text() {
  local needle="$1" point
  dump_ui || fail "Could not refresh Android UI hierarchy before tapping: $needle"
  point="$(find_clickable_point "$needle")"
  if [[ -z "$point" ]]; then
    echo "Control not in current viewport; returning WebView to page top: $needle"
    scroll_to_page_top
    for attempt in 1 2 3; do
      dump_ui || true
      point="$(find_clickable_point "$needle")"
      [[ -n "$point" ]] && break
      sleep 0.5
    done
    if [[ -z "$point" ]]; then
      echo "Control may be clipped by the horizontal navigation rail; scrolling the rail: $needle"
      scroll_sidebar_to_control "$needle" || true
      dump_ui || true
      point="$(find_clickable_point "$needle")"
    fi
  fi
  if [[ -z "$point" ]]; then
    echo "Current UI hierarchy (first 120 lines):"
    sed -n '1,120p' "$UI_XML" || true
    fail "Visible clickable control not found after scrolling to page top: $needle"
  fi
  adb -s "$SERIAL" shell input tap $point || fail "Tap failed: $needle"
  # The next assertion or tap obtains a fresh hierarchy. Avoid an immediate
  # duplicate dump here; it adds an adb round-trip without validating a state.
}
assert_ui_text() {
  local needle="$1"
  # WebView accessibility updates can lag behind a successful tap on a cold emulator.
  # Poll the live hierarchy instead of treating a one-second stale dump as a UI failure.
  for attempt in $(seq 1 12); do
    dump_ui || true
    if [[ -s "$UI_XML" ]] && grep -Fq "$needle" "$UI_XML"; then
      echo "Verified UI state after interaction: $needle"
      return 0
    fi
    sleep 0.5
  done
  fail "Expected UI text did not appear after interaction (after 12 refresh attempts): $needle"
}

# A fresh install may show the account/server setup dialog before chat.
# Dismiss that explicit onboarding gate for the UI smoke test, then verify the
# underlying dashboard is accessible. This does not bypass authentication or
# submit credentials; the later send test must still observe the account gate.
if grep -Fq "مرحباً بعودتك" "$UI_XML"; then
  echo "Fresh install onboarding dialog detected; dismissing it for dashboard UI checks."
  tap_visible_text "×"
  for attempt in $(seq 1 5); do
    dump_ui || true
    if ! grep -Fq "مرحباً بعودتك" "$UI_XML"; then
      echo "Verified onboarding dialog closed; dashboard is accessible."
      break
    fi
    sleep 1
  done
  # Some WebView builds expose the header X but only the explicit footer
  # action reliably closes the setup dialog. Use that visible action as fallback.
  if grep -Fq "مرحباً بعودتك" "$UI_XML"; then
    echo "Header close did not dismiss setup; trying the explicit إغلاق action."
    tap_visible_text "إغلاق"
    for attempt in $(seq 1 10); do
      dump_ui || true
      ! grep -Fq "مرحباً بعودتك" "$UI_XML" && break
      sleep 1
    done
  fi
  grep -Fq "مرحباً بعودتك" "$UI_XML" && fail "Account/server onboarding dialog could not be dismissed"
  record_test "first-run account/server dialog dismissal"
fi

# Exercise the approved full-screen chat UI using its current accessible labels.
# First verify navigation and the plus-menu destinations without relying on hidden
# off-screen quick-rail items.
tap_visible_text "فتح القائمة"
assert_ui_text "مساحات JASSIM AI"
tap_visible_text "قاعدة المعرفة والملفات"
assert_ui_text "ذاكرة الحساب وقاعدة المعرفة"
tap_visible_text "فتح القائمة"
tap_visible_text "الدردشة"
assert_ui_text "كيف يمكنني مساعدتك؟"

# Open the composer menu and activate its actual image-studio destination.
tap_visible_text "إضافة مرفق أو أداة"
assert_ui_text "إرفاق ملف"
assert_ui_text "استوديو الصور"
assert_ui_text "حفظ الطلب في المفضلة"

# Exercise the real hidden file input through its visible attachment action.
# The Android system picker must appear; this test deliberately does not
# select a user file or upload anything from the emulator.
tap_visible_text "إرفاق ملف"
sleep 2
dump_ui || fail "Could not inspect Android file picker after tapping attachment"
if grep -Eiq "Recent|Browse|Downloads|Files|الحديثة|التنزيلات|الملفات" "$UI_XML"; then
  record_test "attachment button opens Android system file picker"
else
  echo "Android file picker hierarchy:"
  sed -n '1,200p' "$UI_XML" || true
  fail "Attachment button did not expose the Android system file picker"
fi
adb -s "$SERIAL" shell input keyevent 4 || fail "Could not close Android file picker"
sleep 1
dump_ui || fail "Could not inspect dashboard after closing file picker"
assert_ui_text "كيف يمكنني مساعدتك؟"

# Reopen the plus menu and verify the image-studio destination.
tap_visible_text "إضافة مرفق أو أداة"
tap_visible_text "استوديو الصور"
assert_ui_text "استوديو الصور الذكي"

# Return to chat from the workspace menu before testing the composer controls.
tap_visible_text "فتح القائمة"
tap_visible_text "الدردشة"
assert_ui_text "كيف يمكنني مساعدتك؟"

# Capture the actual chat workspace before the unauthenticated send test opens the account gate.
adb -s "$SERIAL" exec-out screencap -p > "$RUNNER_TEMP/jassim-screenshots/jassim-dashboard.png" || fail "Could not capture dashboard screenshot"
[[ -s "$RUNNER_TEMP/jassim-screenshots/jassim-dashboard.png" ]] || fail "Dashboard screenshot artifact is empty"

# The voice control is tested as a live tap. Speech recognition availability
# varies by Android WebView; the chat must remain responsive either way.
tap_visible_text "الكتابة بالصوت"
assert_ui_text "كيف يمكنني مساعدتك؟"

# Submit a harmless ASCII test prompt. Resolve the textarea from the live
# accessibility hierarchy instead of assuming a fixed screen coordinate: AVD
# density, navigation insets, and WebView layout can move the composer.
dismiss_account_dialog_if_present() {
  dump_ui || fail "Could not inspect UI before checking account dialog"
  if grep -Fq "مرحباً بعودتك" "$UI_XML"; then
    echo "Account/server dialog is covering the dashboard; closing it before composer testing."
    tap_visible_text "إغلاق"
    for attempt in $(seq 1 10); do
      dump_ui || true
      if ! grep -Fq "مرحباً بعودتك" "$UI_XML"; then
        record_test "account/server dialog closed before chat input"
        return 0
      fi
      sleep 1
    done
    fail "Account/server dialog remained open and blocked chat composer"
  fi
}
find_composer_point() {
  # Only accept the actual chat textarea's accessible label/placeholder.
  # Never fall back to an arbitrary EditText: that can type into login fields.
  python - "$UI_XML" <<'PY'
import sys, xml.etree.ElementTree as ET
root=ET.parse(sys.argv[1]).getroot()
nodes=list(root.iter("node"))
def center(node):
    try:
        left,top,right,bottom=map(int,node.get("bounds","").replace("][",",").strip("[]").split(","))
    except Exception:
        return None
    return ((left+right)//2,(top+bottom)//2) if right>left and bottom>top else None
# Prefer an explicit accessible label whenever WebView provides one.
for node in nodes:
    if node.get("class") != "android.widget.EditText":
        continue
    if node.get("enabled") != "true" or node.get("focusable") != "true":
        continue
    hint=(node.get("text", "")+" "+node.get("content-desc", "")).strip()
    if "اكتب رسالتك" in hint:
        point=center(node)
        if point:
            print(*point)
            raise SystemExit(0)
# Some Android WebView versions expose an empty textarea as NAF=true with
# no text/description. Accept only a UNIQUE EditText inside the observed
# bottom composer band; never select email/password or other form fields.
candidates=[]
for node in nodes:
    if node.get("class") != "android.widget.EditText":
        continue
    if node.get("enabled") != "true" or node.get("focusable") != "true":
        continue
    point=center(node)
    if not point:
        continue
    x,y=point
    if 1450 <= y <= 1800 and 180 <= x <= 960:
        candidates.append(point)
if len(candidates)==1:
    print(*candidates[0])
PY
}

dismiss_account_dialog_if_present

dump_ui || fail "Could not inspect chat composer before typing"
composer_point="$(find_composer_point)"
if [[ -z "$composer_point" ]]; then
  # Preserve the exact live UI state so the next CI run can identify how this
  # WebView exposes its textarea. Never type into an arbitrary focusable field.
  mkdir -p diagnostics-reports "$RUNNER_TEMP/jassim-screenshots"
  cp "$UI_XML" diagnostics-reports/chat-composer-failure.xml
  adb -s "$SERIAL" exec-out screencap -p > diagnostics-reports/chat-composer-failure.png || true
  cp diagnostics-reports/chat-composer-failure.xml "$RUNNER_TEMP/jassim-screenshots/chat-composer-failure.xml" || true
  cp diagnostics-reports/chat-composer-failure.png "$RUNNER_TEMP/jassim-screenshots/chat-composer-failure.png" || true
  echo "::group::Chat composer accessibility hierarchy"
  sed -n '1,240p' "$UI_XML" || true
  echo "::endgroup::"
  fail "Chat composer input was not exposed in the Android accessibility hierarchy; saved XML and screenshot to diagnostics-reports/"
fi
echo "Chat composer center: $composer_point"
adb -s "$SERIAL" shell input tap $composer_point || fail "Could not focus chat composer"
adb -s "$SERIAL" shell input text "CI_smoke_test" || fail "Could not type smoke-test prompt"
sleep 1
dump_ui || fail "Could not inspect chat composer after typing"
grep -Fq "CI_smoke_test" "$UI_XML" || fail "Smoke-test prompt was not entered into the chat composer"
# Hide the soft keyboard so the send button's real bounds are tappable.
adb -s "$SERIAL" shell input keyevent 4 || true
sleep 1
dump_ui || fail "Could not inspect chat after dismissing the keyboard"
grep -Fq "CI_smoke_test" "$UI_XML" || fail "Prompt disappeared before the send action"
tap_visible_text "إرسال الرسالة"
# A real submit clears the composer and creates a separate user-message node.
assert_unauthenticated_send_is_gated() {
  # The CI emulator intentionally has no user credentials. Verify the real
  # submit handler accepts the message, clears the composer, and opens the
  # account gate instead of pretending an assistant response was generated.
  for attempt in $(seq 1 12); do
    dump_ui || true
    if [[ -s "$UI_XML" ]] && python - "$UI_XML" <<'PY'
import sys, xml.etree.ElementTree as ET
root=ET.parse(sys.argv[1]).getroot()
nodes=list(root.iter("node"))
texts=[(node.get("text","")+" "+node.get("content-desc","")).strip() for node in nodes]
joined=" ".join(texts)
has_auth_gate=any(token in joined for token in ("يلزم تسجيل الدخول","سجّل الدخول","تسجيل الدخول","إنشاء حساب"))
# Android WebView exposes dialog buttons by visible text, not HTML IDs.
# The open account dialog is the expected unauthenticated submit gate; the
# user bubble may be hidden behind the native dialog in the accessibility tree.
has_login_controls=any(
    node.get("class") == "android.widget.Button"
    and node.get("clickable") == "true"
    and node.get("enabled") == "true"
    and (node.get("text","").strip() in ("تسجيل الدخول","إنشاء حساب جديد"))
    for node in nodes
)
if has_auth_gate and has_login_controls:
    raise SystemExit(0)
raise SystemExit(1)
PY
    then
      echo "Verified unauthenticated submit reaches the account gate; no model reply is claimed."
      return 0
    fi
    sleep 1
  done
  echo "Final UI hierarchy:"
  sed -n '1,180p' "$UI_XML" || true
  fail "Submit did not expose the expected sign-in gate for an unauthenticated CI session"
}
assert_unauthenticated_send_is_gated

# Capture visual evidence while the emulator-runner still owns a live ADB device.
adb -s "$SERIAL" shell screencap -p /sdcard/jassim-screen.png || fail "Could not capture emulator screen"
adb -s "$SERIAL" pull /sdcard/jassim-screen.png "$RUNNER_TEMP/jassim-screenshots/jassim-launch.png" || fail "Could not retrieve emulator screenshot"
[[ -s "$RUNNER_TEMP/jassim-screenshots/jassim-launch.png" ]] || fail "Screenshot artifact is empty"

record_test "APK install and MainActivity foreground"
record_test "dashboard WebView rendered"
record_test "navigation, workspace, and return-to-chat controls"
record_test "voice control tap without UI regression"
record_test "chat composer input and unauthenticated account gate"
echo "ANDROID_EMULATOR_SMOKE_OK: APK installed, MainActivity foregrounded, dashboard rendered, and screenshot captured ($process)"

echo "Starting standalone JASSIM UNITY SUPER ENGINE verification."
ENGINE_PACKAGE="com.jassim.unityengine"
ENGINE_ACTIVITY="$ENGINE_PACKAGE/.EngineActivity"
ENGINE_APK="$GITHUB_WORKSPACE/engine-app/build/outputs/apk/debug/engine-app-debug.apk"
[[ -s "$ENGINE_APK" ]] || fail "Standalone Unity Super Engine APK is missing: $ENGINE_APK"
adb -s "$SERIAL" install -r "$ENGINE_APK" || fail "Unity Super Engine APK installation failed"
adb -s "$SERIAL" shell am force-stop "$ENGINE_PACKAGE"
adb -s "$SERIAL" shell am start -W -n "$ENGINE_ACTIVITY" || fail "Unity Super Engine activity launch failed"
engine_process=""
for attempt in $(seq 1 40); do
  engine_process="$(adb -s "$SERIAL" shell pidof "$ENGINE_PACKAGE" 2>/dev/null | tr -d '\\r' || true)"
  [[ -n "$engine_process" ]] && break
  sleep 0.5
done
[[ -n "$engine_process" ]] || fail "Unity Super Engine process did not stay alive"
ENGINE_UI="$RUNNER_TEMP/jassim-screenshots/jassim-engine-ui.xml"
engine_ready=false
for attempt in $(seq 1 60); do
  adb -s "$SERIAL" shell uiautomator dump --compressed /sdcard/jassim-engine-ui.xml >/dev/null 2>&1 || true
  adb -s "$SERIAL" pull /sdcard/jassim-engine-ui.xml "$ENGINE_UI" >/dev/null 2>&1 || true
  if [[ -s "$ENGINE_UI" ]] && grep -Fq "3D renderer ready" "$ENGINE_UI" && grep -Fq "Untitled Space Scene" "$ENGINE_UI"; then
    engine_ready=true
    break
  fi
  sleep 1
done
if [[ "$engine_ready" != "true" ]]; then
  echo "Unity Super Engine UI hierarchy:"
  sed -n '1,180p' "$ENGINE_UI" 2>/dev/null || true
  fail "Unity Super Engine launched but its embedded 3D renderer did not report ready"
fi
adb -s "$SERIAL" exec-out screencap -p > "$RUNNER_TEMP/jassim-screenshots/jassim-engine-launch.png" || fail "Could not capture Unity Super Engine screenshot"
[[ -s "$RUNNER_TEMP/jassim-screenshots/jassim-engine-launch.png" ]] || fail "Unity Super Engine screenshot is empty"
record_test "standalone Unity Super Engine APK installation and launch"
record_test "Unity Super Engine embedded 3D renderer ready state"
echo "JASSIM_UNITY_SUPER_ENGINE_SMOKE_OK: standalone app launched and embedded 3D renderer reported ready ($engine_process)"

