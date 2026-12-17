"""Create the release signing key and sign the list of release downloads.

keygen         Make the key pair. Run this once.
sign FOLDER    Write update.json for the three downloads in FOLDER.
verify FOLDER  Check FOLDER against the public key built into the apps.
"""
import base64
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[1]
KEY = Path(os.environ.get("NEOGEO_SIGNING_KEY", Path.home() / ".config/neogeo-rom-extractor/release-key.pem"))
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


def keygen():
    if KEY.exists():
        sys.exit(f"A signing key already exists at {KEY}. Apps that trust it would reject a new one.")
    if setting("UPDATE_KEY"):
        sys.exit("The apps already have a public key. Restore your backup of the private key instead.")
    phrase = getpass.getpass("Choose a passphrase for the signing key: ")
    if len(phrase) < 12:
        sys.exit("Use at least 12 characters.")
    if getpass.getpass("Type it again: ") != phrase:
        sys.exit("The passphrases don't match.")
    key = Ed25519PrivateKey.generate()
    KEY.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(os.open(KEY, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
        stream.write(key.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8,
                                       ser.BestAvailableEncryption(phrase.encode())))
    text = VERSION_FILE.read_text(encoding="utf-8")
    VERSION_FILE.write_text(text.replace('UPDATE_KEY = ""', f'UPDATE_KEY = "{public_text(key.public_key())}"'),
                            encoding="utf-8")
    print(f"\nPrivate key: {KEY}\nBack it up offline with its passphrase. Never commit or share it.\n"
          "The public key was added to ng_version.py. Commit that file.")


def sign(folder):
    version, public = setting("VERSION"), setting("UPDATE_KEY")
    payload = json.dumps(describe(folder, version), indent=1)
    phrase = getpass.getpass("Signing key passphrase: ").encode()
    try:
        key = ser.load_pem_private_key(KEY.read_bytes(), phrase)
    except ValueError:
        sys.exit("Wrong passphrase, or the key file is damaged.")
    if public_text(key.public_key()) != public:
        sys.exit("This private key doesn't match the public key in ng_version.py.")
    signature = base64.b64encode(key.sign(payload.encode())).decode()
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
    if sys.argv[1:] == ["keygen"]:
        keygen()
    elif len(sys.argv) == 3 and sys.argv[1] in ("sign", "verify"):
        {"sign": sign, "verify": verify}[sys.argv[1]](Path(sys.argv[2]).resolve())
    else:
        sys.exit(__doc__)
