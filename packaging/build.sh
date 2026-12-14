#!/bin/sh
# Build from the repository root with Python 3.13 and a fresh staging directory.
set -eu
cd "$(dirname "$0")/.."
work=$(mktemp -d "${TMPDIR:-/tmp}/ng-cross.XXXXXX")
echo "Temporary build files: $work"
python3.13 -m venv "$work/venv"
python="$work/venv/bin/python"
"$python" -m pip install --only-binary=:all: uv==0.13.15 ziglang==0.13.0
UV_PYTHON_INSTALL_DIR="$work/py" "$work/venv/bin/uv" python install --no-bin --no-config \
  cpython-3.13.18-linux-x86_64-gnu cpython-3.13.18-windows-x86_64-none
for platform in win_amd64 manylinux_2_28_x86_64; do
  "$python" -m pip download --dest "$work/wheels" --platform "$platform" \
      --only-binary=:all: --python-version 3.13 -r requirements-desktop.txt
done
"$python" packaging/make_launcher.py "$work"
"$python" packaging/portable.py "$work"
