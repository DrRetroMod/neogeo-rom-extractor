#!/bin/sh
set -eu
cd "$(dirname "$0")"
app="Neo Geo Extractor.app"
sips -Z 256 NG-Extract.png --out "$app/Contents/Resources/HeaderLogo.png" >/dev/null
cp NG-Extract.icns "$app/Contents/Resources/NG-Extract.icns"
# ng_version.py holds the version and update key for every platform.
setting() { sed -n "s/^$1 = \"\(.*\)\"\$/\1/p" ng_version.py; }
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $(setting VERSION)" "$app/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Delete :NGUpdateKey" "$app/Contents/Info.plist" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Add :NGUpdateKey string $(setting UPDATE_KEY)" "$app/Contents/Info.plist"
swiftc -target arm64-apple-macos14.0 -module-cache-path "${TMPDIR:-/tmp}/neo-modules" -parse-as-library Desktop.swift Update.swift -o "$app/Contents/MacOS/Extractor"
codesign --force --sign - "$app"
