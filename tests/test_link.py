import struct

import pytest
from test_prebuilt import inputs, ramdisk

from laser_twrp.link import checked, described, unresolved
from laser_twrp.prebuilt import prebuilt

HEADER = b"070701" + b"0" * 104
# A fixture's dynamic table begins after the 52-byte header and three program headers of 32.
TABLE = 52 + 3 * 32
LOADER = "/sbin/linker"


def elf(needs=(), soname="", executable=True):
    """A 32-bit little-endian ELF whose dynamic section names `needs` and answers to `soname`."""
    strings, offsets = bytearray(), []
    for name in (*needs, soname):
        offsets.append(len(strings))
        strings += name.encode() + b"\0"
    entries = [(1, offset) for offset in offsets[: len(needs)]]
    if soname:
        entries.append((14, offsets[-1]))
    entries.append((5, 0x1000 + TABLE + 8 * (len(entries) + 2)))
    dynamic = b"".join(struct.pack("<iI", *entry) for entry in entries)
    dynamic += struct.pack("<iI", 0, 0)
    # The interpreter's name is the last thing in the file.
    where = TABLE + len(dynamic) + len(strings)
    size = where + len(LOADER) + 1 if executable else where
    header = struct.pack(
        "<16sHHIIIIIHHHHHH",
        b"\x7fELF\x01\x01\x01" + b"\0" * 9,
        2 if executable else 3,
        40,
        1,
        0,
        52,
        0,
        0,
        52,
        32,
        3,
        40,
        0,
        0,
    )
    load = (1, 0, 0x1000, 0x1000, size, size, 5, 0x1000)
    table = (
        2,
        TABLE,
        0x1000 + TABLE,
        0x1000 + TABLE,
        len(dynamic),
        len(dynamic),
        6,
        8,
    )
    interp = (
        (
            3,
            where,
            0x1000 + where,
            0x1000 + where,
            len(LOADER) + 1,
            len(LOADER) + 1,
            4,
            1,
        )
        if executable
        else (0,) * 8
    )
    segments = b"".join(
        struct.pack("<8I", *segment) for segment in (load, table, interp)
    )
    return (
        header
        + segments
        + dynamic
        + strings
        + (LOADER.encode() + b"\0" if executable else b"")
    )


def ramdisk_of(*files):
    """A ramdisk that carries the linker, which every executable in these tests is run by."""
    return [(name, HEADER, data) for name, data in files] + [
        ("sbin/linker", HEADER, elf(soname="ld-android.so"))
    ]


def test_the_fixture_is_read_as_readelf_would():
    assert described(elf(needs=("liba.so", "libc.so"), soname="libx.so")) == (
        True,
        "libx.so",
        ("liba.so", "libc.so"),
        LOADER,
    )
    assert described(elf(executable=False)) == (False, "", (), "")
    # Alone, the soname is the first string, at offset 0: not "no soname".
    assert described(elf(soname="libx.so"))[1] == "libx.so"


def test_an_executable_whose_libraries_are_carried_passes():
    checked(
        ramdisk_of(
            ("sbin/tool", elf(needs=("liba.so", "libc.so"))),
            (
                "sbin/liba.so",
                elf(needs=("libc.so",), soname="liba.so", executable=False),
            ),
            ("sbin/libc.so", elf(soname="libc.so", executable=False)),
        )
    )


def test_an_executable_run_by_an_interpreter_that_is_not_carried_is_refused():
    ramdisk = [("sbin/tool", HEADER, elf())]
    assert unresolved(ramdisk) == [
        "sbin/tool is run by /sbin/linker, which is not in it"
    ]
    with pytest.raises(ValueError, match="sbin/tool is run by /sbin/linker"):
        checked(ramdisk)


def test_a_library_reached_only_through_another_is_followed():
    ramdisk = ramdisk_of(
        ("sbin/tool", elf(needs=("liba.so",))),
        ("sbin/liba.so", elf(needs=("libb.so",), soname="liba.so", executable=False)),
    )
    assert unresolved(ramdisk) == ["sbin/tool needs liba.so, which needs libb.so"]
    with pytest.raises(ValueError, match="needs liba.so, which needs libb.so"):
        checked(ramdisk)


def test_the_linker_answers_to_its_soname():
    # libc.so names ld-android.so, which is no file's name: it is the linker's soname.
    checked(
        ramdisk_of(
            ("sbin/tool", elf(needs=("libc.so",))),
            (
                "sbin/libc.so",
                elf(needs=("ld-android.so",), soname="libc.so", executable=False),
            ),
        )
    )


def test_a_library_no_executable_reaches_is_not_asked_for():
    # The released ramdisk carries libbacktrace.so, which names libraries it does not carry: nothing runs it.
    checked(
        ramdisk_of(
            ("sbin/tool", elf()),
            (
                "sbin/libbacktrace.so",
                elf(needs=("libunwindstack.so",), executable=False),
            ),
        )
    )


def test_libraries_that_need_each_other_do_not_hang():
    checked(
        ramdisk_of(
            ("sbin/tool", elf(needs=("liba.so",))),
            (
                "sbin/liba.so",
                elf(needs=("libb.so",), soname="liba.so", executable=False),
            ),
            (
                "sbin/libb.so",
                elf(needs=("liba.so",), soname="libb.so", executable=False),
            ),
        )
    )


def test_what_is_not_a_32_bit_elf_is_no_executable():
    assert described(b"#!/sbin/sh\nexit 0\n") == (False, "", (), "")
    assert described(b"\x7fELF\x02\x01" + b"\0" * 64) == (False, "", (), "")
    checked(
        [
            ("sbin/sh", HEADER, b"#!/system/bin/sh\n"),
            ("init.recovery.rc", HEADER, b"on init\n"),
        ]
    )


def test_prebuilt_refuses_a_ramdisk_whose_recovery_cannot_link(tmp_path):
    unlinked = elf(needs=("libmissing.so",)) + b"\x003.7.0_9-0\x00"
    ramdisk_path, graphics_path = inputs(tmp_path, ramdisk({"sbin/recovery": unlinked}))
    with pytest.raises(ValueError, match="recovery needs libmissing.so"):
        prebuilt(ramdisk_path, graphics_path, tmp_path / "out")
    assert not (tmp_path / "out").exists()
