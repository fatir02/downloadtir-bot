#!/usr/bin/env bash
set -euo pipefail
adb install app/build/outputs/apk/debug/app-debug.apk
adb install app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb shell am start -W -n id.downloadtir.app/.MainActivity
adb shell am instrument -w -r id.downloadtir.app.test/androidx.test.runner.AndroidJUnitRunner | tee /tmp/downloadtir-instrumentation.txt
grep -q 'OK (' /tmp/downloadtir-instrumentation.txt
