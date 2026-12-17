#!/bin/sh
# Run the signing tool in its own environment. See packaging/sign.py for the commands.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
venv="${XDG_CACHE_HOME:-$HOME/.cache}/neogeo-rom-extractor/sign"
if [ ! -x "$venv/bin/python" ]; then
  python3.13 -m venv "$venv"
fi
"$venv/bin/python" -m pip install --quiet --disable-pip-version-check --only-binary=:all: \
  "$(grep '^cryptography==' "$here/../requirements-desktop.txt")"
exec "$venv/bin/python" -B "$here/sign.py" "$@"
