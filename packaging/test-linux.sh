#!/usr/bin/env bash
# Run inside a network namespace on an isolated X11 display.
set -euo pipefail
image=$1
cd "$(mktemp -d)"
test "$(id -u)" != 0
test "$(ip -o link show | cut -d: -f2 | xargs)" = "lo"
"$image" --appimage-extract >/dev/null
desktop-file-validate squashfs-root/ng-extract.desktop
grep -Fx 'Name=Neo Geo ROM Extractor' squashfs-root/ng-extract.desktop
[[ ${image##*/} =~ ^Neo_Geo_ROM_Extractor-[0-9.]+-x86_64\.AppImage$ ]]
[[ $("$image" --appimage-updateinformation) == 'gh-releases-zsync|DrRetroMod|neogeo-rom-extractor|latest|Neo_Geo_ROM_Extractor-*x86_64.AppImage.zsync' ]]
grep -aFx "URL: ${image##*/}" "$image.zsync"
grep -aFx "SHA-1: $(sha1sum "$image" | cut -d' ' -f1)" "$image.zsync"
"$image" --appimage-extract-and-run --self-test

# The catalog checks the ordinary launch, which must keep showing a real window.
"$image" --appimage-extract-and-run &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
window=$(timeout 30s xdotool search --sync --onlyvisible --name '^Neo Geo ROM Extractor$' | head -n 1)
sleep 15
kill -0 "$pid"
xdotool search --onlyvisible --name '^Neo Geo ROM Extractor$' | grep -Fx "$window"
echo "The main window stayed visible for 15 seconds offline."
