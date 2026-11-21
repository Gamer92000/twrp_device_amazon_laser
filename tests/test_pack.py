from pathlib import Path

import pytest

from laser_twrp.images import ASSETS, REQUIRED, recovery

ROOT = Path(__file__).resolve().parents[1] / "recovery" / "root"


def test_recovery_refuses_wrong_stock(tmp_path):
    (tmp_path / "boot.img").write_bytes(b"wrong stock firmware")
    with pytest.raises(ValueError, match="Checksum mismatch"):
        recovery(tmp_path, tmp_path / "ramdisk", tmp_path / "graphics", tmp_path)
    assert not (tmp_path / "boot_b.img").exists()


def test_usb_gadget_takes_its_serial_from_the_dot():
    lines = (ASSETS / "usb.rc").read_text().splitlines()
    serial = [line.split()[-1] for line in lines if "serialnumber" in line]
    assert serial == ["${ro.serialno}"]
    assert "@SERIAL@" not in "\n".join(lines)


def test_the_ramdisk_s_own_init_file_starts_the_ring():
    # The build copies recovery/root into the ramdisk's root, and init imports this file as the recovery's own.
    init = (ROOT / "init.recovery.mt8512.rc").read_text()
    assert (
        "service laser-leds /sbin/sh /sbin/laser-leds.sh\n"
        "    disabled\n"
        "    seclabel u:r:recovery:s0\n"
        "\n"
        "on property:sys.usb.ffs.ready=1\n"
        "    start laser-leds\n"
    ) in init
    assert "/sys/devices/platform/mt_usb/cmode" not in init
    script = ROOT / "sbin" / "laser-leds.sh"
    assert script.stat().st_mode & 0o111
    assert "sbin/laser-leds.sh" in REQUIRED
    assert "laser-leds" not in (ASSETS / "usb.rc").read_text()
    assert not (ASSETS / "leds.sh").exists()


def test_the_ring_script_is_for_laser_s_twenty_four_leds():
    text = (ROOT / "sbin" / "laser-leds.sh").read_text()
    assert text.startswith("#!/sbin/sh\n")
    assert "laser-leds.log" in text
    assert (
        'NUMBERS="0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23"'
        in text
    )
    assert "two LP5036, at 0x30 and at 0x31" in text
    assert "brownie" not in text.lower()
    for asset in ("usb.rc", "bind.sh"):
        said = (ASSETS / asset).read_text().lower()
        assert "brownie" not in said
        assert "cannoli" not in said
