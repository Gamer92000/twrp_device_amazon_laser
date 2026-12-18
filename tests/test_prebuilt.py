import gzip
import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from laser_twrp.cpio import write_cpio
from laser_twrp.prebuilt import prebuilt

HEADER = b"070701" + b"0" * 104
NAME = "twrp-laser-3.7.0_9-0-2026-11-30.zip"
FSTAB = "etc/recovery.fstab"
TREE = (
    Path(__file__).resolve().parents[1] / "recovery/root/etc/recovery.fstab"
).read_bytes()
STOCK = b"/system ext4 /dev/block/platform/bootdevice/by-name/system flags=backup=1\n"
ENTRIES = [
    (
        FSTAB,
        b"/data ext4 /dev/block/platform/11230000.mmc/by-name/userdata flags=backup=1\n",
    ),
    ("init.recovery.mt8512.rc", b""),
    ("init.recovery.usb.rc", b"on init\n"),
    ("prop.default", b"ro.product.device=laser\nro.build.date.utc=1796035174\n"),
    ("sbin/laser-leds.sh", b"#!/sbin/sh\n"),
    ("sbin/libminuitwrp.so", b"the build's own\n"),
    ("sbin/permissive.sh", b"#!/sbin/sh\nsetenforce 0\n"),
    ("sbin/recovery", b"\x00the recovery\x003.7.0_9-0\x00\x00"),
    ("twres/splash.xml", b"<details><themeversion>5</themeversion></details>\n"),
    ("twres/ui.xml", b"<details><themeversion>5</themeversion></details>\n"),
    ("TRAILER!!!", b""),
]
GRAPHICS = b"ELF" + b"headless memory graphics backend" + b"\0" * 64


def ramdisk(replace=None, drop=()):
    replace = replace or {}
    kept = [
        (name, HEADER, replace.get(name, data))
        for name, data in ENTRIES
        if name not in drop
    ]
    return gzip.compress(write_cpio(kept), mtime=0)


def inputs(tmp_path, ramdisk_bytes=None, library=GRAPHICS):
    (tmp_path / "ramdisk").write_bytes(ramdisk_bytes if ramdisk_bytes else ramdisk())
    (tmp_path / "graphics").write_bytes(library)
    return tmp_path / "ramdisk", tmp_path / "graphics"


def test_prebuilt_is_reproducible_and_names_what_is_in_it(tmp_path):
    ramdisk_path, graphics_path = inputs(tmp_path)
    first = prebuilt(ramdisk_path, graphics_path, tmp_path / "one")
    prebuilt(ramdisk_path, graphics_path, tmp_path / "two")
    archive = tmp_path / "one" / NAME
    assert archive.read_bytes() == (tmp_path / "two" / NAME).read_bytes()
    assert (tmp_path / "one" / "SHA256SUMS").read_text() == (
        f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {NAME}\n"
    )
    with zipfile.ZipFile(archive) as zipped:
        assert zipped.namelist() == [
            "libminuitwrp.so",
            "ramdisk-recovery.img",
            "recovery.json",
        ]
        assert all(
            info.date_time == (1980, 1, 1, 0, 0, 0) for info in zipped.infolist()
        )
        assert zipped.read("ramdisk-recovery.img") == ramdisk_path.read_bytes()
        assert zipped.read("libminuitwrp.so") == graphics_path.read_bytes()
        manifest = json.loads(zipped.read("recovery.json"))
    assert manifest == first
    assert manifest["built"] == "2026-11-30" and manifest["twrp"] == "3.7.0_9-0"
    assert manifest["product"] == "laser" and manifest["format"] == 1
    assert manifest["build"] == "NS6575/8349"
    assert manifest["files"] == {
        "libminuitwrp.so": {
            "sha256": hashlib.sha256(GRAPHICS).hexdigest(),
            "size": len(GRAPHICS),
        },
        "ramdisk-recovery.img": {
            "sha256": hashlib.sha256(ramdisk()).hexdigest(),
            "size": len(ramdisk()),
        },
    }


@pytest.mark.parametrize(
    ("ramdisk_bytes", "said"),
    [
        (ramdisk(drop=("sbin/permissive.sh",)), "Incomplete"),
        (ramdisk(drop=("sbin/laser-leds.sh",)), "Incomplete"),
        (ramdisk({"sbin/recovery": b"\x00no version here\x00"}), "no TWRP version"),
        (
            ramdisk({"prop.default": b"ro.build.date.utc=not-a-number\n"}),
            "no build date",
        ),
        (ramdisk({"prop.default": b"ro.product.device=laser\n"}), "no build date"),
        (gzip.compress(b"not a cpio archive", mtime=0), "newc archive"),
        (b"\x1f\x8b" + b"\x00" * 32, "compression method"),
        (ramdisk({FSTAB: STOCK}), "Laser does not give"),
        (ramdisk({FSTAB: TREE}), "AB_OTA_UPDATER"),
        (ramdisk(drop=(FSTAB,)), "no fstab"),
    ],
    ids=[
        "missing-entry",
        "no-ring-script",
        "no-version",
        "bad-date",
        "no-date",
        "not-cpio",
        "bad-gzip",
        "stock-fstab",
        "slot-without-the-a-b-build",
        "no-fstab",
    ],
)
def test_prebuilt_refuses_a_ramdisk_it_cannot_describe(tmp_path, ramdisk_bytes, said):
    ramdisk_path, graphics_path = inputs(tmp_path, ramdisk_bytes=ramdisk_bytes)
    with pytest.raises((ValueError, OSError), match=said):
        prebuilt(ramdisk_path, graphics_path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_prebuilt_refuses_a_graphics_library_that_is_not_headless(tmp_path):
    ramdisk_path, graphics_path = inputs(
        tmp_path, library=b"ELF" + b"the stock framebuffer backend" + b"\0" * 64
    )
    with pytest.raises(ValueError, match="headless"):
        prebuilt(ramdisk_path, graphics_path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("name", ["twres/splash.xml", "twres/ui.xml"])
def test_prebuilt_refuses_a_theme_whose_version_was_left_out(tmp_path, name):
    ramdisk_path, graphics_path = inputs(
        tmp_path,
        ramdisk(replace={name: b"<themeversion>{themeversion}</themeversion>\n"}),
    )
    with pytest.raises(ValueError, match="Theme version left unsubstituted"):
        prebuilt(ramdisk_path, graphics_path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_prebuilt_needs_a_new_output_directory(tmp_path):
    ramdisk_path, graphics_path = inputs(tmp_path)
    (tmp_path / "out").mkdir()
    with pytest.raises(FileExistsError):
        prebuilt(ramdisk_path, graphics_path, tmp_path / "out")
