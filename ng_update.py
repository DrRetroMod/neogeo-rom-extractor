"""Signed updates for the Windows and Linux apps.

Each release carries update.json, which holds a signed list of the version and the size
and SHA-256 of every download. Nothing from the network is trusted until that signature
matches the public key built into this app.
"""
import base64
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from ng_version import UPDATE_KEY, VERSION

RELEASES = "https://github.com/DrRetroMod/neogeo-rom-extractor/releases"
PLATFORM = "windows-x86_64" if sys.platform == "win32" else "linux-x86_64"
MAX_MANIFEST = 64 * 1024
MAX_DOWNLOAD = 1024 ** 3
TIMEOUT = 30000  # Milliseconds without any progress


class UpdateError(Exception):
    """A problem that can be shown to the user."""


@dataclass(frozen=True)
class Release:
    version: str
    name: str
    size: int
    sha256: str


def version_key(text):
    if not isinstance(text, str) or not re.fullmatch(r"\d{1,5}\.\d{1,5}\.\d{1,5}", text, re.ASCII):
        raise ValueError("bad version")
    return tuple(map(int, text.split(".")))


def read_manifest(raw, key=UPDATE_KEY, platform=PLATFORM):
    """Check the signature first, then return the download for this platform."""
    try:
        envelope = json.loads(raw)
        payload = envelope["payload"].encode("utf-8")
        signature = base64.b64decode(envelope["signature"], validate=True)
        Ed25519PublicKey.from_public_bytes(base64.b64decode(key, validate=True)).verify(signature, payload)
    except InvalidSignature:
        raise UpdateError("The update isn’t signed with the key for this app.") from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise UpdateError("The update information couldn’t be read.") from None
    try:
        data = json.loads(payload)
        if data["app"] != "neogeo-rom-extractor":
            raise ValueError("wrong app")
        version_key(data["version"])
        item = data["files"][platform]
        release = Release(data["version"], item["name"], item["size"], item["sha256"])
        if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,150}", release.name)
                or type(release.size) is not int or not 0 < release.size <= MAX_DOWNLOAD
                or not re.fullmatch(r"[0-9a-f]{64}", release.sha256)):
            raise ValueError("bad file")
    except (ValueError, KeyError, TypeError):
        raise UpdateError("This update has no valid download for your system.") from None
    return release


def app_file():
    """The single file that this packaged app was started from, or None for source builds."""
    if not getattr(sys, "frozen", False):
        return None
    path = sys.executable if sys.platform == "win32" else os.environ.get("APPIMAGE")
    return Path(path).resolve() if path and Path(path).is_file() else None


def check_file(path, release):
    with open(path, "rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != release.sha256:
        raise UpdateError("The download doesn’t match the signed release, so it wasn’t installed.")


def replace_app(new, target):
    """Swap in the new file. The old app stays in place if anything fails."""
    if sys.platform != "win32":
        os.chmod(new, target.stat().st_mode & 0o777 | 0o100)
        os.replace(new, target)
        return
    # Windows can rename a running program but can't overwrite it.
    old = sidecar(target, ".old")
    old.unlink(missing_ok=True)
    os.rename(target, old)
    try:
        os.rename(new, target)
    except OSError:
        os.rename(old, target)
        raise


def sidecar(target, suffix):
    return target.with_name(target.name + suffix)


def restart_environment():
    """Remove the settings that this running copy inherited from its own launcher."""
    env = QProcessEnvironment.systemEnvironment()
    env.insert("PYINSTALLER_RESET_ENVIRONMENT", "1")
    if sys.platform != "win32":
        if "appimage_extracted_" in env.value("APPDIR"):
            env.insert("APPIMAGE_EXTRACT_AND_RUN", "1")  # This system has no FUSE.
        for name in ("APPDIR", "APPIMAGE", "ARGV0", "OWD"):
            env.remove(name)
        original = env.value("LD_LIBRARY_PATH_ORIG")
        env.remove("LD_LIBRARY_PATH_ORIG")
        env.remove("LD_LIBRARY_PATH")
        if original:
            env.insert("LD_LIBRARY_PATH", original)
    return env


class Updater(QObject):
    checked = Signal(object)   # A newer Release, or None when this version is current.
    progress = Signal(int)
    ready = Signal()
    failed = Signal(str)

    def __init__(self, parent=None, base=RELEASES, key=UPDATE_KEY, target=None, version=VERSION):
        super().__init__(parent)
        self.base = base
        self.key = key
        self.version = version
        self.target = target or app_file()
        self.network = QNetworkAccessManager(self)
        self.reply = self.file = self.release = None
        self.problem = ""

    @property
    def new_file(self):
        return sidecar(self.target, ".new")

    def clean(self):
        """Remove what an earlier update left behind. Windows may still hold the old file briefly."""
        if self.target and not self.reply:
            for suffix in (".new", ".old"):
                try:
                    sidecar(self.target, suffix).unlink(missing_ok=True)
                except OSError:
                    pass

    def get(self, url):
        request = QNetworkRequest(QUrl(url))
        request.setRawHeader(b"User-Agent", b"NeoGeoROMExtractor")
        request.setAttribute(QNetworkRequest.CacheLoadControlAttribute, QNetworkRequest.AlwaysNetwork)
        request.setTransferTimeout(TIMEOUT)
        self.problem = ""
        self.reply = self.network.get(request)
        return self.reply

    def finish(self):
        """Return the finished request's error text, if any. The network manager frees the reply."""
        reply, self.reply = self.reply, None
        if self.problem:
            return self.problem
        if reply.error() != QNetworkReply.NoError:
            return "Couldn’t reach GitHub. Check your connection and try again."
        return ""

    def check(self):
        if self.reply or not self.key:
            return
        reply = self.get(self.base + "/latest/download/update.json")
        reply.downloadProgress.connect(lambda got, total: self.limit(got, MAX_MANIFEST))
        reply.finished.connect(self.check_finished)

    def limit(self, got, most):
        if got > most and not self.problem:
            self.problem = "The update was larger than expected, so it was stopped."
            self.reply.abort()

    def check_finished(self):
        reply = self.reply
        missing = reply.error() == QNetworkReply.ContentNotFoundError
        error = self.finish()
        if missing:  # Releases before signed updates have no update.json.
            self.checked.emit(None)
            return
        if error:
            self.failed.emit(error)
            return
        try:
            release = read_manifest(bytes(reply.readAll()), self.key)
        except UpdateError as problem:
            self.failed.emit(str(problem))
            return
        # Never go back: an old signed release must not replace a newer app.
        newer = version_key(release.version) > version_key(self.version)
        self.release = release if newer else None
        self.checked.emit(self.release)

    def download(self):
        if self.reply or not self.release or not self.target:
            return
        try:
            self.new_file.unlink(missing_ok=True)
            self.file = open(self.new_file, "xb")
        except OSError:
            self.failed.emit(f"Can’t write to {self.target.parent}. Move the app to a folder you can change, "
                             "or download the update yourself.")
            return
        reply = self.get(f"{self.base}/download/v{self.release.version}/{self.release.name}")
        reply.downloadProgress.connect(self.received)
        reply.readyRead.connect(self.save)
        reply.finished.connect(self.download_finished)

    def received(self, got, total):
        self.limit(got, self.release.size)
        self.progress.emit(min(100, got * 100 // self.release.size))

    def save(self):
        if self.problem or self.reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) != 200:
            return
        try:
            self.file.write(bytes(self.reply.readAll()))
        except OSError as error:
            self.problem = f"Couldn’t save the update: {error.strerror}"
            self.reply.abort()

    def download_finished(self):
        self.save()
        error = self.finish()
        try:
            self.file.flush()
            os.fsync(self.file.fileno())
            self.file.close()
            if not error:
                check_file(self.new_file, self.release)
        except UpdateError as problem:
            error = str(problem)
        except OSError as problem:
            error = f"Couldn’t save the update: {problem.strerror}"
        finally:
            self.file.close()
            self.file = None
        if error:
            self.clean()
            self.failed.emit(error)
        else:
            self.ready.emit()

    def install(self):
        """Check the saved file once more, then replace this app with it."""
        try:
            check_file(self.new_file, self.release)
            replace_app(self.new_file, self.target)
        except OSError as problem:
            raise UpdateError(f"Couldn’t replace the app: {problem.strerror}. "
                              "Your current version is unchanged.") from None

    def restart(self, arguments=()):
        process = QProcess()
        process.setProgram(str(self.target))
        process.setArguments(list(arguments))
        process.setWorkingDirectory(str(self.target.parent))
        process.setProcessEnvironment(restart_environment())
        started = process.startDetached()
        return started[0] if isinstance(started, tuple) else started
