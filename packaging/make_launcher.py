"""Compile the small Windows GUI launcher using Zig and the existing NG icon."""
from pathlib import Path
import struct
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
work = Path(sys.argv[1]).resolve()
work.mkdir(parents=True, exist_ok=True)
icns = (root / "NG-Extract.icns").read_bytes()
icons = {}
i = 8
while i < len(icns):
    length = int.from_bytes(icns[i + 4:i + 8])
    image = icns[i + 8:i + length]
    if image.startswith(b"\x89PNG"):
        width = int.from_bytes(image[16:20])
        if width <= 256:
            icons[width] = image
    i += length
# Win32 .res directory. RT_GROUP_ICON references individual RT_ICON images.
def resource(kind, index, data):
    header = struct.pack("<IIHHHHIHHII", len(data), 32, 0xffff, kind, 0xffff, index,
                         0, 0x1030 if kind else 0, 0, 0, 0)
    return header + data + bytes(-len(data) % 4)


group = struct.pack("<HHH", 0, 1, len(icons))
resources = resource(0, 0, b"")
for index, (width, image) in enumerate(icons.items(), 1):
    group += struct.pack("<BBBBHHIH", width % 256, width % 256, 0, 0, 1, 32, len(image), index)
    resources += resource(3, index, image)
(work / "icon.res").write_bytes(resources + resource(14, 1, group))
subprocess.run([sys.executable, "-m", "ziglang", "cc", "-target", "x86_64-windows-gnu",
                "-municode", "-Wl,--subsystem,windows", "-Os", "-s", str(root / "packaging/launcher.c"),
                "icon.res", "-luser32", "-o", "Neo Geo Extractor.exe"], cwd=work, check=True)
subprocess.run([sys.executable, "-m", "ziglang", "cc", "-target", "x86_64-linux-musl",
                "-static", "-Os", "-s", str(root / "packaging/linux.c"),
                "-o", "Neo Geo Extractor"], cwd=work, check=True)
