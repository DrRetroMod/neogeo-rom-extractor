"""Build a single desktop download on each target system."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ng_version import UPDATE_KEY, VERSION

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
NAME = "Neo Geo Extractor"
# Lets AppImageUpdate find the .zsync file attached to the latest release.
UPDATE_INFO = ("gh-releases-zsync|DrRetroMod|neogeo-rom-extractor|latest|"
               "Neo_Geo_ROM_Extractor-*x86_64.AppImage.zsync")
RUNTIME = "https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64"
RUNTIME_HASH = "2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d"


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def stage_data(stage):
    shutil.copyfile(ROOT / "LICENSE", stage / "LICENSE")
    for folder in ("game_modules", "bios", "neogeo"):
        base = Path("project_files") / folder
        for source in (ROOT / base).rglob("*"):
            if source.suffix in (".py", ".json") and source.is_file():
                dest = stage / source.relative_to(ROOT)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, dest)


def macos(work, runtime):
    volume = work / "volume"
    app = volume / f"{NAME}.app"
    shutil.copytree(ROOT / app.name, app, ignore=shutil.ignore_patterns(".DS_Store"))
    worker = app / "Contents/Resources/Worker"
    worker.mkdir()
    stage_data(worker)
    for script in ("desktop.py", "neogeo_extractor.py"):
        shutil.copyfile(ROOT / script, worker / script)
    python = worker / "runtime/bin/python3.13"
    python.parent.mkdir(parents=True)
    shutil.copy(runtime / "bin/python3.13", python)
    lib = worker / "runtime/lib"
    lib.mkdir()
    shutil.copy(runtime / "lib/libpython3.13.dylib", lib)
    shutil.copytree(runtime / "lib/python3.13", lib / "python3.13", symlinks=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "site-packages", "ensurepip",
                                                  "idlelib", "tkinter", "_tkinter.*", "test", "tests"))
    run("codesign", "--force", "--sign", "-", app)
    run("codesign", "--verify", "--strict", "--deep", app)
    (volume / "Applications").symlink_to("/Applications")
    dmg = DIST / "Neo-Geo-Extractor-macOS-arm64.dmg"
    run("hdiutil", "create", "-ov", "-fs", "HFS+", "-format", "UDZO", "-volname", NAME,
        "-srcfolder", volume, dmg)
    run("hdiutil", "verify", dmg)
    return dmg


def check_glibc(appdir):
    """Reject hosts or wheels that raise the minimum above Ubuntu 22.04."""
    highest = (0, 0)
    for path in appdir.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as stream:
            if stream.read(4) != b"\x7fELF":
                continue
        versions = subprocess.check_output(["readelf", "--version-info", "--wide", path])
        for match in re.findall(rb"GLIBC_(\d+)\.(\d+)", versions):
            version = tuple(map(int, match))
            if version > (2, 35):
                raise RuntimeError(f"{path.name} needs GLIBC_{version[0]}.{version[1]}. "
                                   "Build on Ubuntu 22.04 with a compatible Python runtime.")
            highest = max(highest, version)
    print(f"Highest required glibc version in AppDir: {highest[0]}.{highest[1]}")


def embed_update_info(runtime):
    """Fill the space that the AppImage runtime reserves in its .upd_info section."""
    sections = subprocess.check_output(["readelf", "--section-headers", "--wide", runtime], text=True)
    found = re.search(r"\.upd_info\s+\S+\s+[0-9a-f]+\s+([0-9a-f]+)\s+([0-9a-f]+)", sections)
    if not found:
        raise ValueError("The AppImage runtime has no .upd_info section")
    offset, size = (int(value, 16) for value in found.groups())
    info = UPDATE_INFO.encode("ascii")
    if len(info) >= size:
        raise ValueError("The update information does not fit in the AppImage runtime")
    with runtime.open("r+b") as stream:
        stream.seek(offset)
        stream.write(info.ljust(size, b"\0"))


def appimage(work, appdir):
    # Type 2 AppImage = a runtime followed by a SquashFS filesystem.
    check_glibc(appdir)
    runtime = work / "runtime"
    run("curl", "--fail", "--location", "--retry", "3", "-o", runtime, RUNTIME)
    if hashlib.sha256(runtime.read_bytes()).hexdigest() != RUNTIME_HASH:
        raise ValueError("Unexpected AppImage runtime checksum")
    embed_update_info(runtime)
    (appdir / "AppRun").symlink_to("ng-extract")
    shutil.copy(ROOT / "NG-Extract.png", appdir / "ng-extract.png")
    (appdir / ".DirIcon").symlink_to("ng-extract.png")
    (appdir / "ng-extract.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Neo Geo ROM Extractor\nExec=ng-extract\n"
        "Icon=ng-extract\nTerminal=false\nCategories=Utility;\n", encoding="utf-8")
    fs = work / "app.squashfs"
    run("mksquashfs", appdir, fs, "-noappend", "-all-root", "-comp", "zstd", "-no-progress")
    image = DIST / f"Neo_Geo_ROM_Extractor-{VERSION}-x86_64.AppImage"
    with image.open("wb") as out:
        for path in (runtime, fs):
            with path.open("rb") as part:
                shutil.copyfileobj(part, out)
    image.chmod(0o755)
    run("zsyncmake", "-u", image.name, "-o", f"{image}.zsync", image)
    return image


def qt(work):
    windows = sys.platform == "win32"
    data = work / "data"
    data.mkdir()
    stage_data(data)
    shutil.copyfile(ROOT / "NG-Extract.png", data / "NG-Extract.png")
    shutil.copyfile(ROOT / "packaging/LGPL-3.0.txt", data / "LGPL-3.0.txt")
    options = ["--onedir"]
    if windows:
        from PIL import Image
        icon = work / "ng.ico"
        with Image.open(data / "NG-Extract.png") as image:
            image.save(icon, format="ICO")
        options = ["--onefile", "--windowed", "--icon", icon]
    run(sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm", "--noupx",
        "--name", "ng-extract", "--paths", ROOT, "--specpath", work,
        "--workpath", work / "build", "--distpath", work / "out",
        "--copy-metadata", "cryptography", "--add-data", f"{data}:.", *options, ROOT / "packaging/entry.py", cwd=work)
    if windows:
        exe = DIST / "Neo-Geo-Extractor-Windows-x64.exe"
        shutil.copyfile(work / "out/ng-extract.exe", exe)
        return exe
    return appimage(work, work / "out/ng-extract")


def main():
    DIST.mkdir(exist_ok=True)
    if not UPDATE_KEY:
        print("WARNING: ng_version.py has no update key, so this build can't install updates.")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        if sys.platform == "darwin":
            artifact = macos(work, Path(sys.argv[1]).resolve())
        else:
            artifact = qt(work)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", APPIMAGE_EXTRACT_AND_RUN="1")
            run(artifact, "--self-test", cwd=work, env=env, timeout=120)
            print("Packaged app passed the scan and copy test.")
        with artifact.open("rb") as f:
            print(hashlib.file_digest(f, "sha256").hexdigest(), artifact.name)


if __name__ == "__main__":
    main()
