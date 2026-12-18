"""The fstab TWRP lists Laser's partitions from, resolved as TWRP does against the labels a Laser gives."""

from __future__ import annotations

# The one by-name directory a Laser's kernel gives, the MT8512's first MMC host, and the labels in it: read on
# 2026-11-26 through a root shell on a stock unit, and named again by the unit that reported issue #1. Stock's own
# fstabs write /dev/block/platform/bootdevice/ for this directory, an alias the recovery's init never makes, and
# name system without a slot.
CONTROLLER = "/dev/block/platform/11230000.mmc/by-name"
LABELS = frozenset(
    {
        "boot_a",
        "boot_b",
        "cache",
        "dkb",
        "expdb",
        "kb",
        "lk",
        "misc",
        "persist",
        "recovery",
        "swdl",
        "system_a",
        "system_b",
        "tee1",
        "tee2",
        "uboot_a",
        "uboot_b",
        "userdata",
    }
)
# The fstabs TWRP reads, the first it finds: twrp.cpp falls back to the second.
FSTAB = ("etc/twrp.fstab", "etc/recovery.fstab")
SLOTS = ("_a", "_b")
# TWRP appends the suffix of the slot it started from to a device with this flag. It reads that suffix from the
# kernel's command line only as built with AB_OTA_UPDATER, which its data manager logs as AB_BUILD: without it,
# it names _b from whichever slot it started.
SLOT_SELECT = "slotselect"
AB_BUILD = b"AB_OTA_UPDATER := true"


def words(line: str) -> list[str]:
    tokens, token, quoted = [], [], False
    for char in line:
        if char == '"':
            quoted = not quoted
        if char.isspace() and not quoted:
            if token:
                tokens.append("".join(token))
                token = []
        else:
            token.append(char)
    if token:
        tokens.append("".join(token))
    return tokens


def partitions(fstab: bytes) -> list[tuple[str, tuple[str, ...], frozenset[str]]]:
    """The mount point, devices and TWRP flags of each line TWRP lists a partition from."""
    listed = []
    for line in fstab.decode().splitlines():
        if not line.startswith("/") or "swap" in line:
            continue
        tokens = words(line)
        if line.startswith(("/dev/", "/devices/")) and len(tokens) > 2:
            tokens = [tokens[1], tokens[2], tokens[0], *tokens[3:]]
        require(len(tokens) > 2, "The fstab line is too short: " + line)
        devices = tuple(token for token in tokens[2:] if token.startswith("/"))
        require(devices, "The fstab line names no device: " + tokens[0])
        flags = next((token[6:] for token in tokens if token.startswith("flags=")), "")
        listed.append(
            (tokens[0], devices, frozenset(flag for flag in flags.split(";") if flag))
        )
    return listed


def given(device: str, labels: frozenset[str]) -> bool:
    return (
        device.startswith(CONTROLLER + "/") and device[len(CONTROLLER) + 1 :] in labels
    )


def mounted(
    devices: tuple[str, ...], flags: frozenset[str], labels: frozenset[str], slot: str
) -> str:
    """TWRP's Find_Actual_Block_Device for one slot: the device it mounts, or none."""
    primary, alternates = devices[0], devices[1:]
    if SLOT_SELECT in flags and given(primary + slot, labels):
        return primary + slot
    if given(primary, labels):
        return primary
    return next((device for device in alternates if given(device, labels)), "")


def missing(fstab: bytes, labels: frozenset[str] = LABELS) -> list[str]:
    """The devices the fstab names that the labels give in no slot."""
    lost = []
    for _, devices, flags in partitions(fstab):
        for slot in SLOTS:
            if mounted(devices, flags, labels, slot):
                continue
            sought = devices[0] + slot if SLOT_SELECT in flags else devices[0]
            lost.append(sought.removeprefix(CONTROLLER + "/"))
    return list(dict.fromkeys(lost))


def checked(entries: list[tuple[str, bytes, bytes]]) -> None:
    """Refuse a ramdisk whose fstab names a partition a Laser does not give, or whose slot TWRP cannot tell."""
    names = [name for name, _, _ in entries]
    fstab = next((name for name in FSTAB if name in names), None)
    require(fstab is not None, "The ramdisk carries no fstab")
    require(
        "etc/twrp.flags" not in names, "The ramdisk's etc/twrp.flags is not resolved"
    )
    body = next(data for name, _, data in entries if name == fstab)
    lost = missing(body)
    require(
        not lost, "The fstab names partitions a Laser does not give: " + ", ".join(lost)
    )
    binary = next((data for name, _, data in entries if name == "sbin/recovery"), b"")
    require(
        all(SLOT_SELECT not in flags for _, _, flags in partitions(body))
        or AB_BUILD in binary,
        "The fstab selects a slot: build with AB_OTA_UPDATER, or TWRP names _b from either slot",
    )


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)
