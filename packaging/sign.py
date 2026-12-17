"""Sign the list of release downloads, so installed apps accept them as updates.

sign FOLDER    Write update.json for the three downloads in FOLDER.
verify FOLDER  Check FOLDER against the public key built into the apps.
key            Make the signing key if there isn't one yet.

The key is ~/.config/neogeo-rom-extractor/update.key. Keep that file safe and never commit
it: without it, installed copies can't be sent updates.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[1]
KEY = Path(os.environ.get("NEOGEO_SIGNING_KEY", Path.home() / ".config/neogeo-rom-extractor/update.key"))
VERSION_FILE = ROOT / "ng_version.py"


def setting(name):
    return re.search(rf'^{name} = "(.*)"$', VERSION_FILE.read_text(encoding="utf-8"), re.M)[1]


def downloads(version):
    return {"macos-arm64": "Neo-Geo-Extractor-macOS-arm64.dmg",
            "windows-x86_64": "Neo-Geo-Extractor-Windows-x64.exe",
            "linux-x86_64": f"Neo_Geo_ROM_Extractor-{version}-x86_64.AppImage"}


def describe(folder, version):
    files = {}
    for platform, name in downloads(version).items():
        path = folder / name
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        files[platform] = {"name": name, "size": path.stat().st_size, "sha256": digest}
    return {"app": "neogeo-rom-extractor", "version": version, "files": files}


def public_text(key):
    return base64.b64encode(key.public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)).decode()


def signing_key():
    """Load the private key. Make it the first time and give the apps its public half."""
    public = setting("UPDATE_KEY")
    if KEY.exists():
        key = Ed25519PrivateKey.from_private_bytes(KEY.read_bytes())
    elif public:
        sys.exit(f"{KEY} is missing, but the apps already trust that key. Restore your copy of the file.")
    else:
        key = Ed25519PrivateKey.generate()
        KEY.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with open(os.open(KEY, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
            stream.write(key.private_bytes(ser.Encoding.Raw, ser.PrivateFormat.Raw, ser.NoEncryption()))
        print(f"Made a new signing key at {KEY}")
    if not public:
        public = public_text(key.public_key())
        text = VERSION_FILE.read_text(encoding="utf-8")
        VERSION_FILE.write_text(text.replace('UPDATE_KEY = ""', f'UPDATE_KEY = "{public}"'), encoding="utf-8")
        print("Added the public key to ng_version.py. Build the downloads again before signing them.")
    if public_text(key.public_key()) != public:
        sys.exit("This signing key doesn't match the public key in ng_version.py.")
    return key


def sign(folder):
    if not setting("UPDATE_KEY"):
        signing_key()
        sys.exit("These downloads were built without the key, so they weren't signed.")
    payload = json.dumps(describe(folder, setting("VERSION")), indent=1)
    signature = base64.b64encode(signing_key().sign(payload.encode())).decode()
    (folder / "update.json").write_text(json.dumps({"payload": payload, "signature": signature}) + "\n",
                                        encoding="utf-8")
    verify(folder)


def verify(folder):
    version = setting("VERSION")
    envelope = json.loads((folder / "update.json").read_bytes())
    Ed25519PublicKey.from_public_bytes(base64.b64decode(setting("UPDATE_KEY"))).verify(
        base64.b64decode(envelope["signature"]), envelope["payload"].encode())
    if json.loads(envelope["payload"]) != describe(folder, version):
        sys.exit("update.json doesn't match the files in this folder.")
    print(f"update.json is signed and matches all three downloads for v{version}.")


if __name__ == "__main__":
    if sys.argv[1:] == ["key"]:
        signing_key()
    elif len(sys.argv) == 3 and sys.argv[1] in ("sign", "verify"):
        {"sign": sign, "verify": verify}[sys.argv[1]](Path(sys.argv[2]).resolve())
    else:
        sys.exit(__doc__)
