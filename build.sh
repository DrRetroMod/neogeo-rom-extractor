#!/bin/sh
set -eu
cd "$(dirname "$0")"
app="Neo Geo Extractor.app"
sips -Z 256 NG-Extract.png --out "$app/Contents/Resources/HeaderLogo.png" >/dev/null
cp NG-Extract.icns "$app/Contents/Resources/NG-Extract.icns"
swiftc -target arm64-apple-macos14.0 -module-cache-path "${TMPDIR:-/tmp}/neo-modules" -parse-as-library Desktop.swift -o "$app/Contents/MacOS/Extractor"
codesign --force --sign - "$app"
