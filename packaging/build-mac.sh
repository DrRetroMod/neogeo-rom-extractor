#!/bin/sh
# Run on an Apple silicon Mac with Swift and Python 3.13.
set -eu
cd "$(dirname "$0")/.."
sh build.sh
work=$(mktemp -d "${TMPDIR:-/tmp}/ng-mac.XXXXXX")
echo "Temporary build files: $work"
python3.13 -m venv "$work/venv"
"$work/venv/bin/python" -m pip install --only-binary=:all: uv==0.13.15
UV_PYTHON_INSTALL_DIR="$work/py" "$work/venv/bin/uv" python install --no-bin --no-config \
  cpython-3.13.18-macos-aarch64-none
"$work/venv/bin/python" packaging/portable.py "$work/py/cpython-3.13.18-macos-aarch64-none"
