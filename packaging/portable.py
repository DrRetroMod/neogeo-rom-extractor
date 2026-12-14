"""Assemble offline desktop archives using uv runtimes and platform dependencies."""
import hashlib
from pathlib import Path
import shutil
import sys
import subprocess
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
NAME = "Neo Geo Extractor"
PYTHON = "3.13.18"


def copy_sources(stage):
    for name in ("ng_ui.py", "ng_widgets.py", "desktop.py", "neogeo_extractor.py",
                 "NG-Extract.png", "NG-Extract.icns", "LICENSE", "requirements-desktop.txt", "README.md"):
        shutil.copyfile(ROOT / name, stage / name)
    for folder in ("game_modules", "bios", "neogeo"):
        base = Path("project_files") / folder
        for source in (ROOT / base).rglob("*"):
            if source.suffix in (".py", ".json") and source.is_file():
                dest = stage / source.relative_to(ROOT)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, dest)
    for name in ("test_desktop.py", "test_ui.py"):
        (stage / "tests").mkdir(exist_ok=True)
        shutil.copyfile(ROOT / "tests" / name, stage / "tests" / name)
    shutil.copytree(ROOT / "packaging", stage / "packaging", ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
    shutil.copytree(ROOT / "docs/screenshots", stage / "docs/screenshots")


def assemble_mac(work):
    archive = DIST / "Neo-Geo-Extractor-macOS-arm64.zip"
    runtime = work / "py" / f"cpython-{PYTHON}-macos-aarch64-none"
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        stage = Path(tmp) / NAME
        stage.mkdir()
        copy_sources(stage)
        for name in ("build.sh", "Desktop.swift"):
            shutil.copyfile(ROOT / name, stage / name)
        app = NAME + ".app"
        shutil.copytree(ROOT / app, stage / app, ignore=shutil.ignore_patterns(".DS_Store"))
        shutil.copytree(runtime, stage / "runtime", symlinks=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "pip", "pip-*", "pip3*", "share"))
        (stage / "START HERE.txt").write_text(
            "Apple silicon, macOS 14 or later. Extract the complete ZIP to a writable folder.\n"
            "Keep the app beside its runtime, scripts and project_files. Open Neo Geo Extractor.app.\n"
            "This build is ad-hoc signed and has not been notarized by Apple.\n"
            "Choose your Games and Save folders. The scan is read-only. Review before extracting.\n"
            f"Includes CPython {PYTHON}. See runtime/lib/python3.13/LICENSE.txt and\n"
            "https://github.com/astral-sh/python-build-standalone/releases/tag/20261211\n",
            encoding="utf-8")
        subprocess.run(["codesign", "--verify", "--strict", stage / app], check=True)
        subprocess.run(["ditto", "-c", "-k", "--keepParent", "--norsrc", "--noextattr",
                        "--noacl", stage, archive], check=True)
    print(digest(archive), archive.name, flush=True)


def digest(archive):
    with archive.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def public_metadata(info):
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    return info


def assemble(work, windows):
    os_name = "Windows" if windows else "Linux"
    target = "windows-x86_64-none" if windows else "linux-x86_64-gnu"
    platform = "win_amd64" if windows else "manylinux_2_28_x86_64"
    launcher = NAME + (".exe" if windows else "")
    archive = DIST / f"Neo-Geo-Extractor-{os_name}-x64.{'zip' if windows else 'tar.gz'}"
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        stage = Path(tmp) / NAME
        stage.mkdir()
        copy_sources(stage)
        shutil.copy(work / launcher, stage / launcher)
        (stage / launcher).chmod(0o755)
        (stage / "START HERE.txt").write_text(
            f'Extract the entire archive to a writable folder outside your games.\n'
            f'Open "{launcher}" to start. Keep all files together.\n'
            'Select a games folder and a separate save folder. Scanning is read-only.\n'
            'Choose Extract all to review before writing. See README.md for details.\n\n'
            f'Includes CPython {PYTHON} (python-build-standalone), Qt, PySide6 Essentials and '
            'Shiboken 6.8.3. Runtime libraries are dynamically loaded and replaceable.\n'
            'See LICENSE, packaging/LGPL-3.0.txt, the Python license in runtime, and wheel metadata in site-packages.\n'
            'Sources and component information:\n'
            'https://github.com/astral-sh/python-build-standalone/releases/tag/20261211\n'
            'https://download.qt.io/archive/qt/6.8/6.8.3/\n'
            'https://code.qt.io/cgit/pyside/pyside-setup.git/tag/?h=v6.8.3\n', encoding="utf-8")
        runtime = stage / "runtime"
        shutil.copytree(work / "py" / f"cpython-{PYTHON}-{target}", runtime, symlinks=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "pip", "pip-*", "Scripts",
                                                     "python" if windows else "share"))
        site = runtime / ("Lib" if windows else "lib/python3.13") / "site-packages"
        for package in ("PySide6_Essentials", "shiboken6"):
            wheel, = (work / "wheels").glob(f"{package}-6.8.3-*-{platform}.whl")
            with zipfile.ZipFile(wheel) as z:
                z.extractall(site)
        if windows:
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
                for path in sorted(stage.rglob("*")):
                    if path.is_file():
                        z.write(path, path.relative_to(tmp))
        else:
            with tarfile.open(archive, "w:gz", compresslevel=5) as tar:
                tar.add(stage, arcname=NAME, filter=public_metadata)
    print(digest(archive), archive.name, flush=True)


if __name__ == "__main__":
    DIST.mkdir(exist_ok=True)
    work = Path(sys.argv[1]).resolve()
    if "--mac" in sys.argv:
        assemble_mac(work)
    else:
        assemble(work, windows=True)
        assemble(work, windows=False)
