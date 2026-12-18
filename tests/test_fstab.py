from pathlib import Path

import pytest

from laser_twrp.fstab import (
    AB_BUILD,
    CONTROLLER,
    LABELS,
    checked,
    missing,
    partitions,
)

HEADER = b"070701" + b"0" * 104
ROOT = Path(__file__).resolve().parents[1]
TREE = (ROOT / "recovery/root/etc/recovery.fstab").read_bytes()
ALIAS = "/dev/block/platform/bootdevice/by-name"
STOCK = "".join(
    f"/{mount} ext4 {ALIAS}/{label} flags=backup=1\n"
    for mount, label in (
        ("/system", "system"),
        ("/data", "userdata"),
        ("/cache", "cache"),
        ("/persist", "persist"),
    )
)
UNRESOLVED = f"/cache ext4 {ALIAS}/cache flags=backup=1\n".encode()


def line(mount, label, flags):
    return f"{mount} ext4 {CONTROLLER}/{label} flags={flags}\n".encode()


def ramdisk(fstab, binary=b"\x00the recovery\x00", extra=()):
    entries = [("etc/recovery.fstab", fstab), ("sbin/recovery", binary), *extra]
    return [(name, HEADER, data) for name, data in entries]


def test_the_tree_s_fstab_names_what_a_laser_gives_in_either_slot():
    assert missing(TREE) == []
    assert {mount: devices for mount, devices, _ in partitions(TREE)} == {
        "/system": (CONTROLLER + "/system",),
        "/data": (CONTROLLER + "/userdata",),
        "/cache": (CONTROLLER + "/cache",),
        "/persist": (CONTROLLER + "/persist",),
    }
    selected = [mount for mount, _, flags in partitions(TREE) if "slotselect" in flags]
    assert selected == ["/system"]


def test_the_tree_builds_the_recovery_that_can_tell_the_slot():
    assert "AB_OTA_UPDATER := true" in (ROOT / "BoardConfig.mk").read_text()


def test_stock_s_paths_name_partitions_no_laser_gives():
    assert missing(STOCK.encode()) == [
        ALIAS + "/" + label for label in ("system", "userdata", "cache", "persist")
    ]


def test_system_is_no_label_unless_the_entry_selects_the_slot():
    assert "system" not in LABELS and {"system_a", "system_b"} < LABELS
    plain = line("/system", "system", 'display="System";backup=1')
    assert missing(plain) == ["system"]
    assert missing(plain.replace(b"backup=1", b"backup=1;slotselect")) == []


def test_a_label_a_slot_lacks_is_named_and_no_other_stands_in():
    selected = line("/system", "system", "backup=1;slotselect")
    assert missing(selected, LABELS - {"system_a"}) == ["system_a"]
    assert missing(selected, LABELS - {"system_b"}) == ["system_b"]
    assert missing(selected, LABELS - {"system_a", "system_b"}) == [
        "system_a",
        "system_b",
    ]


def test_an_alternate_device_twrp_finds_stands_in_for_one_it_does_not():
    fstab = f"/cache ext4 {CONTROLLER}/cache-old {CONTROLLER}/cache flags=backup=1\n"
    assert missing(fstab.encode()) == []


def test_lines_are_read_as_twrp_reads_them():
    fstab = (
        "# a comment\n"
        "\n"
        "/zram swap /dev/block/zram0 none swap defaults zramsize=83886080\n"
        f'/cache ext4 {CONTROLLER}/cache flags=display="Cache and Dalvik";backup=1\n'
        f"{CONTROLLER}/persist /persist ext4 defaults flags=backup=1\n"
        f"/misc emmc {CONTROLLER}/misc\n"
    ).encode()
    assert partitions(fstab) == [
        (
            "/cache",
            (CONTROLLER + "/cache",),
            frozenset({'display="Cache and Dalvik"', "backup=1"}),
        ),
        ("/persist", (CONTROLLER + "/persist",), frozenset({"backup=1"})),
        ("/misc", (CONTROLLER + "/misc",), frozenset()),
    ]


def test_a_ramdisk_passes_whose_fstab_resolves_and_whose_recovery_tells_the_slot():
    checked(ramdisk(TREE, b"\x00" + AB_BUILD + b"\x00"))


@pytest.mark.parametrize(
    ("entries", "said"),
    [
        (ramdisk(STOCK.encode()), "Laser does not give: " + ALIAS + "/system, "),
        (ramdisk(TREE), "AB_OTA_UPDATER"),
        ([("sbin/recovery", HEADER, b"")], "no fstab"),
        (ramdisk(b"/cache ext4 flags=backup=1\n"), "names no device: /cache"),
        (ramdisk(b"/cache ext4\n"), "too short"),
        (
            ramdisk(
                TREE,
                b"\x00" + AB_BUILD + b"\x00",
                [("etc/twrp.flags", UNRESOLVED)],
            ),
            "twrp.flags",
        ),
    ],
    ids=[
        "stock-fstab",
        "slot-told-by-no-one",
        "no-fstab",
        "no-device",
        "short-line",
        "twrp-flags",
    ],
)
def test_a_ramdisk_is_refused_whose_fstab_twrp_could_not_mount_from(entries, said):
    with pytest.raises(ValueError, match=said):
        checked(entries)


def test_the_fstab_checked_is_the_one_twrp_reads():
    built = b"\x00" + AB_BUILD + b"\x00"
    entries = ramdisk(UNRESOLVED, built, extra=[("etc/twrp.fstab", TREE)])
    checked(entries)
    entries[0] = ("etc/recovery.fstab", HEADER, TREE)
    entries[2] = ("etc/twrp.fstab", HEADER, UNRESOLVED)
    with pytest.raises(ValueError, match="bootdevice"):
        checked(entries)
