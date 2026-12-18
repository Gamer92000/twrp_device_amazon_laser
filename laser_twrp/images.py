from __future__ import annotations

import gzip
import hashlib
import lzma
import struct
from pathlib import Path

from laser_twrp import fstab, link
from laser_twrp.cpio import read_cpio, write_cpio
from laser_twrp.fit import Fit

ASSETS = Path(__file__).resolve().parent / "assets"
# What the stock U-Boot reads of a boot partition, 0x6000 blocks of 512 bytes, into which the
# stock kernel, its device tree and the FIT's frames take 7135463 bytes: the ramdisk has the rest.
BOOT_LIMIT = 0xC00000
HEADLESS = b"headless memory graphics"
PLACEHOLDER = b"{themeversion}"
REQUIRED = frozenset(
    {
        "init.recovery.mt8512.rc",
        "init.recovery.usb.rc",
        "prop.default",
        "sbin/laser-leds.sh",
        "sbin/libminuitwrp.so",
        "sbin/permissive.sh",
        "twres/splash.xml",
        "twres/ui.xml",
    }
)
# sha256 of the boot.img extracted from the pinned 8349 OTA's payload.bin,
# computed directly from the downloaded firmware (not assumed).
STOCK = {"boot.img": "771c93d070a19f33928842779f2dabcc42fa50159f5d0dd7fab7ba17b1a32830"}
THEME = ("twres/splash.xml", "twres/ui.xml")


def rebuild(fit: Fit, edits: list[tuple[int, int, bytes]]) -> bytes:
    structure = bytearray(fit.struct)
    for start, end, value in sorted(edits, reverse=True):
        structure[start:end] = value
    shift = len(structure) - fit.sz
    header = bytearray(fit.data[: fit.so])
    for offset, value in [
        (4, fit.total + shift),
        (12, fit.st + shift),
        (36, len(structure)),
    ]:
        struct.pack_into(">I", header, offset, value)
    return bytes(header) + structure + fit.data[fit.st : fit.total]


def recovery(  # ruff: ignore[complex-structure]
    images: Path, ramdisk: Path, graphics: Path, output: Path
) -> None:
    fit = Fit(verified(images / "boot.img", STOCK["boot.img"]))
    entries = read_cpio(gzip.decompress(ramdisk.read_bytes()))
    library = graphics.read_bytes()
    require(
        HEADLESS in library,
        "Build the headless TWRP graphics library",
    )
    headers = {name: header for name, header, _ in entries}
    require(REQUIRED.issubset(headers), "Incomplete TWRP ramdisk")
    themed(entries)
    fstab.checked(entries)
    link.checked(entries)
    changed = []
    for name, header, original_data in entries:
        data = original_data
        if name == "sbin/libclang_rt.ubsan_standalone-arm-android.so":
            continue
        if name == "init.recovery.usb.rc":
            data = (ASSETS / "usb.rc").read_bytes()
        elif name == "prop.default":
            data += b"\nro.adb.secure=0\nro.twrp.headless=1\n"
        elif name == "sbin/libminuitwrp.so":
            data = library
        elif name == "TRAILER!!!":
            changed.append(
                (
                    "sbin/laser-usb-bind.sh",
                    headers["sbin/permissive.sh"],
                    (ASSETS / "bind.sh").read_bytes(),
                )
            )
        changed.append((name, header, data))
    compressed = lzma.compress(write_cpio(changed), format=lzma.FORMAT_ALONE, preset=9)
    edits = []
    for node, prop, value in [
        ("/images/ramdisk-1", "data", compressed),
        ("/images/ramdisk-1/hash-1", "value", hashlib.sha256(compressed).digest()),
        ("/configurations", "default", b"laser-mt8512-recovery\0"),
    ]:
        replacement, (a, b) = fit.prop_replace(node, prop, value)
        edits.append((a, b, replacement))
    built = rebuild(fit, edits)
    built += b"\0" * (-len(built) % 4096)
    final = Fit(built)
    for node in fit.nodes:
        if node.endswith("/signature-1"):
            require(
                fit.signed_stream(node) == final.signed_stream(node),
                "Boot signature changed",
            )
    require(len(built) <= BOOT_LIMIT, "Recovery image exceeds its volume")
    (output / "boot_b.img").write_bytes(built)


def require(condition: bool, message: str) -> None:  # ruff: ignore[boolean-type-hint-positional-argument]
    if not condition:
        raise ValueError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def themed(entries) -> None:
    """TWRP writes its theme version in as a post-install step of its recovery module, which a build in place may skip."""
    for name in THEME:
        data = next((data for entry, _, data in entries if entry == name), b"")
        require(
            PLACEHOLDER not in data,
            "Theme version left unsubstituted: build without out/",
        )


def verified(path: Path, checksum: str | None) -> bytes:
    data = path.read_bytes()
    require(sha(data) == checksum, f"Checksum mismatch: {path}")
    return data
