"""Make a copy of the packaged app replace itself with a signed update and restart."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    built = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp).resolve() / "My apps é"
        folder.mkdir()
        app, new, marker = folder / built.name, Path(tmp, "new"), Path(tmp, "restarted")
        shutil.copy(built, app)
        # Extra bytes at the end make a different file that still runs.
        new.write_bytes(built.read_bytes() + b"\0" * 64)
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", APPIMAGE_EXTRACT_AND_RUN="1")
        subprocess.run([app, "--test-update", new, marker], check=True, env=env, timeout=180)
        if digest(app) != digest(new):
            sys.exit("The app was not replaced.")
        deadline = time.monotonic() + 90
        while not marker.exists():
            if time.monotonic() > deadline:
                sys.exit("The updated app did not restart.")
            time.sleep(.25)
        subprocess.run([app, "--self-test"], check=True, env=env, timeout=180)
    print("The packaged app rejected changed updates, installed a signed one and restarted.")


if __name__ == "__main__":
    main()
