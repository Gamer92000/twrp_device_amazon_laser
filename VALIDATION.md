# Validation

The claims below are scoped tightly to what was actually checked. All but
the last five sections were made on a computer; three of those record what
one Echo showed, on 2026-12-17: the run Firebreak's route made, the light
ring as read over adb, and a second run.

## Firmware identity (2026-11-21)

The pinned 8349 OTA (FTVDB record for `com.amazon.laser.android.os`,
build 13323246980, SHA-256 `a117deba…f88218f`) was downloaded and its
payload parsed with this repository's own extractor. The extracted
partition images hash to the pinned values: `boot.img`
`771c93d0…a32830`, and (recorded by the sibling OS builder)
`lk.img`, `system.img` and `uboot.img` to its `STOCK` constants.
`tee1` and `tee2` carry identical bytes.

## Stock FIT structure (checked against the real `boot.img`)

- 20 `/configurations` entries: one per board revision (`laser-dvt`,
  `-dvt1`, `-evt`, `-evt1`, `-hvt1`, `-mp-prq`, `-proto`, `-pvt`,
  `-mt8512`), each with a `-recovery` variant, plus `conf-1`.
- The stock `default` is **`conf-1`**, which pairs `kernel-1` + `fdt-7`
  with **no ramdisk**; every `-recovery` configuration pairs the same
  `kernel-1` + `fdt-7` plus `ramdisk-1`.
- `ramdisk-1`'s compression property is `gzip`; its stock content is the
  151-entry recovery ramdisk, whose `fstab.mt8512` is ext4/eMMC and
  matches `recovery/root/etc/recovery.fstab` here.
- For all 20 `signature-1` nodes, `hashed-nodes` excludes
  `/images/ramdisk-1` and `/images/ramdisk-1/hash-1` (the
  CVE-2026-46728 pattern), and does not cover the `/configurations`
  `default` property - both properties the pack rewrites are unsigned.

## End-to-end FIT repack (2026-11-21)

Built a TWRP-shaped ramdisk from the real stock recovery ramdisk's own
entries (`default.prop` renamed to `prop.default`, placeholder
`init.recovery.usb.rc`, `sbin/libminuitwrp.so`, `sbin/permissive.sh`
inserted before the trailer) and ran `laser_twrp.images.recovery()`
against the real `boot.img` with test serial `TEST1234`. It verified the
stock hash, replaced `ramdisk-1`'s data/hash, forced `default` to
`laser-mt8512-recovery`, rebuilt the FIT, and all 20 signed streams
matched the stock FIT's exactly. The result is 10465280 bytes, inside
the `recovery` partition's 16777216 bytes.

`python3 -m pytest` passes (46 tests, all fixture-based).

## Device survey through fastboot (2026-11-21, read-only)

One Echo (4th gen), stock 8349, held into fastboot over USB. Read-only
`getvar` queries only; nothing was flashed, and no serial is recorded.
The fastboot is served by U-Boot itself (`version 0.4`,
`version-bootloader U-Boot 2019.04-g0a0a16d`, `product laser`,
`secure yes`), with `max-download-size` 0x1e00000 and **slot-count 2,
current-slot `_a`**:

| Partition | Bytes | Partition | Bytes |
| --- | --- | --- | --- |
| boot_a / boot_b | 0x1000000 | tee1 / tee2 | 0x500000 |
| recovery | 0x1000000 | misc | 0x80000 |
| system_a / system_b | 0x3e800000 | expdb | 0xa00000 |
| uboot_a / uboot_b | 0x100000 | cache | 0x2000000 |
| userdata | 0x140780000 | persist | 0x1000000 |

`system_a`/`system_b` at 0x3e800000 are exactly the stock
`system.img`'s 1048576000 bytes. The `lk`/`lk2`/`seccfg`/`nvram`/
`proinfo`/`logo` names that the stock fstab lists are **not** exposed
to fastboot (the anti-rollback-burning LK is not reachable through it),
and `partition-type` is not implemented; `partition-size` is.

## The `recovery` partition on a stock unit (2026-11-26, read-only)

One Echo (4th gen), stock 8349, read through a root adb shell on a
rooted system slot; reads only, no serial recorded. The kernel's
partition table (`/dev/block/platform/11230000.mmc/by-name`) names
`boot_a`, `boot_b`, `cache`, `dkb`, `expdb`, `kb`, `lk`, `misc`,
`persist`, `recovery`, `swdl`, `system_a`, `system_b`, `tee1`, `tee2`,
`uboot_a`, `uboot_b` and `userdata`.

- `recovery` is `mmcblk0p16`, 16777216 bytes, and **all zero**: the
  whole partition read through adb holds no byte but 0x00.  Stock boots
  and updates on this unit with nothing there, so nothing stock depends
  on it; and the OTA carries no image for it.
- `misc` is `mmcblk0p8`, 1024 bytes, where fastboot reports
  `partition-size misc` 0x80000; its bootloader-message command field
  is empty.
- The stock loader (U-Boot 2019.04 of build 8349) carries the strings
  `check_recovery_mode`, `boot-recovery` and "Boot Ctrl - Recovery Tries
  Remaining : %d", so it has a recovery-mode path.  What starts it and
  which partition it then loads is not traced.

## The recovery path, read in the stock U-Boot (2026-12-16)

The 8349 OTA's `uboot.img` payload (AArch64, link base `0x44e00000`) was
disassembled. `is_recovery_boot()` is computed once per boot, and three
things set its flag: a watchdog recovery bit, which U-Boot clears when it
sees it; idme `bootmode` 3, which U-Boot sets back to 1; and
`check_recovery_mode()`, which reads 0x440 bytes of `misc` and compares its
first 13 with `boot-recovery`, and which nothing clears. In a recovery boot
the board's configuration is its `-recovery` one, `laser-mt8512-recovery`;
`boot_rd_img` reads 0x6000 blocks, 12582912 bytes, of the **active slot's
boot partition**; and `bootm` starts that configuration with
`root=/dev/ram0` on the kernel's command line, without `skip_initramfs`,
and never calls the dm-verity gate. `bootcmd` ends in `reset`. The LK has
no `recovery` partition name, and neither has U-Boot: the `recovery`
partition is loaded by nothing.

## The stock kernel (2026-12-16)

The stock `kernel-1` is a gzip-packed zImage whose vmlinux embeds its
configuration: `CONFIG_RD_GZIP`, `RD_BZIP2`, `RD_LZMA`, `RD_XZ`, `RD_LZO`
and `RD_LZ4` are all `y`, so the kernel unpacks a ramdisk packed with any
of them, lzma included, which is how Firebreak packs one. It is Linux
4.9.77+, and it is Brownie's 8349 kernel in all but 78 bytes of 17,510,400,
built three minutes later on another host: the kernel that boots
Firebreak's TWRP on a Brownie.

## The source build (2026-12-16)

`build.sh` ran on x86-64 Linux against the 226 pinned projects, every
revision checked by `verify_sources.py`: 1 min 40 s of make with 24 jobs.

- Built as this tree stood, with Cannoli's settings: `ramdisk-recovery.img`
  11672590 bytes gzipped, 28321280 uncompressed, 3437 entries, the count
  Cannoli's and Cheesecake's ramdisks have. Packed with lzma as Firebreak
  packs it, 6945813 bytes, where the stock U-Boot's 12 MiB leave 5447449:
  too large by 1498364, and Firebreak's packer refused it.
- With `TW_EXCLUDE_NANO`, `TW_EXCLUDE_BASH`, `TW_EXCLUDE_PYTHON` and
  `TW_EXCLUDE_MTP`, and the `without-charger` and `without-keymaster`
  patches, as Brownie's tree has them, built again in 37 s:
  8272430 bytes gzipped, 18416640 uncompressed, 436 entries, the count
  Brownie's ramdisk has. `laser_twrp.pack` over the stock `boot.img` gives
  `boot_b.img`, 12083200 bytes, with all 20 signed streams equal to the
  stock FIT's; Firebreak's own packer gives an image of the same size, its
  ramdisk 4946852 bytes.
- The ramdisk names `firebreak` on `buildhost`, `ro.product.device` is
  `laser`, the recovery binary names TWRP 3.7.0_9-0, and
  `libminuitwrp.so`, 244732 bytes, is the headless build.

## The daemon and the policy tool (2026-12-16)

`adbd/build.sh` built `adbd` from the 29 pinned projects, 10 s of make
after the product output was removed: 679524 bytes,
`8c38b2eb4a622e47…`, the bytes Cannoli's, Brownie's and Cheesecake's
releases hold. `tools_prebuilt` took `magiskpolicy` `e5fafc1f…`, 256104
bytes, from the pinned Magisk v30.7 APK.

| Archive | Size | SHA-256 |
| --- | --- | --- |
| `twrp-laser-3.7.0_9-0-2026-12-16.zip` | 8378840 | `0f82f24d1832b94b4d6bdd9e5bc6ffde670598156c85c14ece8b5d4695674154` |
| `laser-adbd-8c38b2eb.zip` | 423863 | `0e379f7d007843bd02589cd4daa1a3f19882a7294ae505c8e0b77e64e9d6e799` |
| `laser-tools-0ff82b74.zip` | 163909 | `45cde125e6a34c1d6b28a6a919994bf0ce726c8e725f8b1ec9e62c45aa510904` |

Firebreak's own code, given the three from a cache, packed the recovery
image from the first, 12083200 bytes with its twenty signed streams equal
to stock's, and took the daemon and the tool from the other two.

`python3 -m pytest` passes (69 tests, all fixture-based).

## The run on one Laser (2026-12-17)

Firebreak's `unlock --device laser` ran from end to end on one Echo (4th
gen) on 8349, taking the three archives of 2026-12-16 from a computer's
cache, the recovery among them without the light ring. It was a
unit the older bundle route had rooted on 2026-11-26, so its active slot
was B, with that route's rooted bootloader in `uboot_b`. No serial is
recorded.

- The recovery image, packed by Firebreak from this tree's ramdisk over
  the stock `boot.img`, went to `boot_b`, and `misc` selected slot B with
  the `boot-recovery` trigger. On the power-cycle the Echo came up in TWRP
  and answered adb over USB inside Firebreak's three-minute wait. It was
  the bundle's rooted bootloader, stock's with one gate off, that started
  it, as the path was read to work: from `misc`'s trigger, the active
  slot's boot image, the recovery's configuration. The stock U-Boot's own
  recovery path has started this recovery on no Echo.
- `magiskpolicy` `e5fafc1f…` ran in that TWRP on the 8349 stock policy and
  patched it, with Firebreak's rule set, dropping no rule.
- `adbd` `8c38b2eb…` gave the rooted Fire OS that then came up in slot A
  its root adb shell, taking the computer's key alone.
- The run did not upload the access loader through the preloader's window:
  the loader was already in the RAM. That step is Firebreak's, and ran on
  this unit by the bundle route on 2026-11-26.

The recovery archive a build gives now is another, that of 2026-12-17,
with the ring in it: "A second run on the same Laser" says how it has run,
and "The build of 2026-12-17" how it differs from this one.

## The light ring (2026-12-17)

Read on the rooted Echo of the run above, over adb. Its ring is
twenty-four RGB LEDs behind two LP5036, at `0x30` and at `0x31` on the
first I2C bus: the kernel gives each a directory under `/sys/class/leds`,
`lp5036:ledmod_0` to `lp5036:ledmod_23`, with `red`, `green`, `blue`,
`brightness` and `trigger`, and the device tree names `boot-anim` as the
trigger of each.

The ring is the recovery's own, and no packer's: Firebreak adds no script
for it.

- `recovery/root/sbin/laser-leds.sh`, which the build copies into the
  ramdisk as `/sbin/laser-leds.sh`, is Brownie's script with twenty-four
  LEDs where that has twelve.
- `recovery/root/init.recovery.mt8512.rc` names it a service and starts it
  once adbd is ready, on `sys.usb.ffs.ready=1`. Init imports that file as
  the recovery's own, `/init.recovery.${ro.hardware}.rc`, after it has
  read the kernel's command line. The stock U-Boot's string for that
  command line names `mt8512` in `androidboot.hardware`, where the one in
  the boot FIT says `mt8518`, and the stock recovery ramdisk carries the
  same file name. In the second run below, that import is what started
  the script.
- The file held stock's writes to `mt_usb`'s `cmode` until this change,
  and both packers emptied it. It holds the ring alone now, stock's writes
  are left out, as they were from the recovery that ran, and neither
  `laser_twrp.pack` nor Firebreak's packer touches the file.

Whether the LEDs' numbers run round the ring in order was not read, and
the second run did not say.

## A second run on the same Laser (2026-12-17)

Firebreak's `unlock --device laser` ran again on the Echo of the run
above, from this repository's build of 2026-12-17 taken from the cache. It
stopped at the backup, by a fault in Firebreak since fixed, and wrote
nothing to slot A; a third run, from the TWRP it left, went on from the
first backup to its end, by the tester's account, and wrote the rooted
image from under this build. Before the second run stopped it showed:

- The access loader went in through the preloader's USB window, the first
  time Firebreak's own code uploaded it to a Laser, and the loader's
  `identify` answered with the serial, product and partition geometry of
  the survey.
- The recovery of 2026-12-17, with the ring's script in it, started on the
  power-cycle and answered adb inside Firebreak's wait.
- The ring lit, by the tester's account: the device init file was
  imported and its service started the script. How it filled, and in what
  order, was not reported.

## The build of 2026-12-17, with the ring

`build.sh` ran from a fresh output directory against the same 226 pinned
projects: 1 min 20 s of make with 24 jobs. `ramdisk-recovery.img` is
8274623 bytes gzipped, 18420992 uncompressed, 437 entries, and still names
`firebreak` on `buildhost`; `libminuitwrp.so` is the headless build, the
same 244732 bytes as on 2026-12-16. Against the ramdisk of 2026-12-16,
the one that ran, `sbin/laser-leds.sh` is added and
`init.recovery.mt8512.rc` and the two file lists differ; `prop.default`
and `sbin/adbd` differ in their build stamps alone, `adbd` in 27 bytes;
`sbin/libminadbd.so` is 16 bytes longer, in its compressed debug data; and
`file_contexts.bin` differs in 7335 bytes though `file_contexts` is the
same, as `sefcontext_compile` gives different bytes for one text on two
runs. Firebreak's packer and `laser_twrp.pack` each give 12087296 bytes,
495616 under the 12 MiB, with the twenty signed streams equal to stock's
and the script and the init file as built; the ramdisk is 4949592 bytes as
Firebreak packs it. `laser_twrp.prebuilt` gives the same archive twice.

| Archive | Size | SHA-256 |
| --- | --- | --- |
| `twrp-laser-3.7.0_9-0-2026-12-17.zip` | 8381305 | `f3fbb360f5f4c211b8e2fb83865784d2790c2d9a5d6a6114351cc4dd24ce2bf2` |

It is pinned in Firebreak beside the daemon and the policy tool of
2026-12-16, and none is published. `python3 -m pytest` passes (72 tests,
all fixture-based).

## Not validated

Not yet run on a Laser: the recovery started by the
**stock** U-Boot's recovery path, as it would be on a unit never rooted,
since the one Laser that ran it had the bundle's rooted bootloader in its
active slot; a second
Laser; a cold start and a reboot of that Echo in the rooted system;
Firebreak's `stock` and its `--overlay`; and the recovery's generic wipe,
format, GUI, encryption and ZIP installation. Until each has run, treat a
first run of it as a test.
