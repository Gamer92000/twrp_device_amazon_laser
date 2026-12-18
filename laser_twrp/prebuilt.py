"""Package what Firebreak repacks on its own: the recovery ramdisk and the
headless graphics library, with a manifest, as one archive to publish.

Nothing in it is Amazon's. `boot_b.img`, which `laser_twrp.pack` makes from
these two and the stock boot image, is: it keeps Amazon's kernel and device
tree, so it stays a local build output (see RELEASING.md).
"""

import argparse
import gzip
import hashlib
import json
import re
import time
import zipfile
from pathlib import Path

from laser_twrp import fstab, link
from laser_twrp.cpio import read_cpio
from laser_twrp.images import HEADLESS, REQUIRED, themed

BUILD = "NS6575/8349"
STAMP = (1980, 1, 1, 0, 0, 0)


def prebuilt(ramdisk: Path, graphics: Path, output: Path) -> dict:
    entries = read_cpio(gzip.decompress(ramdisk.read_bytes()))
    require(
        REQUIRED.issubset({name for name, _, _ in entries}), "Incomplete TWRP ramdisk"
    )
    themed(entries)
    fstab.checked(entries)
    link.checked(entries)
    library = graphics.read_bytes()
    require(HEADLESS in library, "Build the headless TWRP graphics library")
    props = dict(
        line.split("=", 1)
        for name, _, data in entries
        if name == "prop.default"
        for line in data.decode().splitlines()
        if "=" in line
    )
    version = b""
    for name, _, data in entries:
        if name == "sbin/recovery":
            found = re.search(rb"(?<=\x00)(\d+\.\d+\.\d+[_\w.-]+)(?=\x00)", data)
            version = found[1] if found else b""
    require(version != b"", "The recovery binary names no TWRP version")
    version = version.decode()
    try:
        built = time.gmtime(int(props["ro.build.date.utc"]))
    except (KeyError, ValueError, OverflowError) as error:
        raise ValueError("The ramdisk names no build date") from error
    files = {"libminuitwrp.so": library, "ramdisk-recovery.img": ramdisk.read_bytes()}
    manifest = {
        "build": BUILD,
        "built": time.strftime("%Y-%m-%d", built),
        "files": {
            name: {"sha256": sha(data), "size": len(data)}
            for name, data in files.items()
        },
        "format": 1,
        "product": "laser",
        "twrp": version,
    }
    name = f"twrp-laser-{version}-{manifest['built']}.zip"
    output.mkdir(parents=True, exist_ok=False)
    archive = output / name
    members = {
        **files,
        "recovery.json": (json.dumps(manifest, indent=2) + "\n").encode(),
    }
    with zipfile.ZipFile(archive, "w") as zipped:
        for member, data in sorted(members.items()):
            info = zipfile.ZipInfo(member, date_time=STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            zipped.writestr(info, data)
    digest = sha(archive.read_bytes())
    (output / "SHA256SUMS").write_text(f"{digest}  {name}\n")
    print(f"{name}  {archive.stat().st_size} bytes  sha256 {digest}")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ramdisk", "graphics", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    try:
        prebuilt(args.ramdisk, args.graphics, args.output)
    except (OSError, ValueError) as error:
        parser.exit(1, f"laser_twrp.prebuilt: {error}\n")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


if __name__ == "__main__":
    main()
