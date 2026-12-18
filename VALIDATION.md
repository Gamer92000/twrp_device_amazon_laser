# Validation

The claims below are scoped tightly to what was actually checked. All but
the last eight sections were made on a computer; four of those record what
one Echo showed. Three are of 2026-12-17: the run Firebreak's route made,
the light ring as read over adb, and a second run. The fourth is of
2026-12-18: the same Echo running the build with the fstab fixed.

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
2026-12-16. The next section tells how its fstab failed, and the one after
what replaced it. `python3 -m pytest` passes (72 tests, all fixture-based).

## The fstab, against the labels a Laser gives (2026-12-18)

Issue #1, opened on 2026-12-17 by the tester of Firebreak's fourth Laser,
reported the recovery of `recovery-2026-12-17` showing 0 MB for system,
data, cache and persist and mounting none of them: its fstab named
`/dev/block/platform/bootdevice/by-name/`, which that Echo's TWRP did not
have, and `system` without a slot. Both were read again, on a computer.

- **Stock's fstabs name that path.** The recovery ramdisk was taken out of
  the pinned `boot.img` again. Its `fstab.mt8512` puts `/`, `/data`,
  `/cache` and `/persist` on `/dev/block/platform/bootdevice/by-name/`, and
  its `etc/recovery.fstab` puts `/` there too, with `system` unsuffixed in
  both. This tree's first fstab took its paths from them. None of `init`,
  `sbin/recovery` and `sbin/multi_init` in that ramdisk carries the string
  `bootdevice`. What makes the alias on stock is not read.
- **This tree's init makes none.** The pinned `system/core`, `53782f5c`,
  links a partition as `/dev/block/platform/<controller>/by-name/<label>`
  and, for a boot device, as `/dev/block/by-name/<label>`
  (`init/devices.cpp`); `bootdevice` is in none of the `.cpp` and `.h`
  files directly under `init/`. The controller a Laser gives is
  `11230000.mmc`: the directory read on 2026-11-26 above, and named again
  in issue #1.
- **TWRP finds neither size nor node at a path that is not there.**
  `Find_Partition_Size` matches nothing in `/proc/partitions` and leaves 0,
  and `Find_Actual_Block_Device` marks the partition absent
  (`partition.cpp`): the 0 MB, and each failure to mount.
- **The labels are `system_a` and `system_b`, and no `system`:** in the
  read of 2026-11-26 and in fastboot's of 2026-11-21.
- **`slotselect` alone would have mounted the wrong slot.** TWRP appends
  the suffix that its partition manager reads when it is made, and it
  reads `ro.boot.slot_suffix` only as built with `AB_OTA_UPDATER`
  (`partitionmanager.cpp`). This tree did not set it: the `sbin/recovery`
  of 2026-12-17 carries `Boot slot feature not present` and not the data
  manager's `AB_OTA_UPDATER := true`. It would have named `_b` from
  whichever slot it started.

So `recovery/root/etc/recovery.fstab` names the controller's directory,
`system` carries `slotselect`, and `BoardConfig.mk` sets `AB_OTA_UPDATER`.
That stock U-Boot puts the suffix on the kernel's command line is read
from the strings of the U-Boot that `laser-os-builder` built for its
bundle, stock's with one gate off: `androidboot.slot_suffix=_a` and `=_b`.
That it puts it there on a `boot-recovery` boot is not read.

`laser_twrp.fstab` resolves the fstab of the ramdisk it is given as TWRP
does, for both slots, against the 18 labels of 2026-11-26 under
`11230000.mmc` alone, and `laser_twrp.pack` and `laser_twrp.prebuilt` each
call it before they write. It stops the pack on a device no slot gives, on
`slotselect` in a recovery whose `sbin/recovery` lacks the data manager's
`AB_OTA_UPDATER := true`, on an `etc/twrp.flags`, and on no fstab at all.
Against that layout the fstab of `recovery-2026-12-17` leaves its four
entries unresolvable from both slots; this one resolves all four, `system`
as `system_a` from slot A and as `system_b` from slot B, and names a label
a slot lacks instead of taking the other slot's.

Read in the pinned TWRP, `90e5d955`, and not run: with partitions it can
mount, TWRP mounts the system read-only at `/s` to tell a system-root
image from another, and unmounts it. It mounts `/cache` read-write, makes
`/cache/recovery` where that is missing, and leaves `/cache` mounted. It
mounts `/persist` read-write and unmounts it, and writes nothing there:
the time fix-up it means to run on it is Qualcomm's, and is not in this
build. It does not mount `/data` at all, this build having no crypto and
no partition here being a storage or a settings partition, and so it
mounts none for its settings. The `system_readonly` page it shows, "Keep
System Read only?", acts only on a button. As the fstab names no `/misc`,
it does not clear the `boot-recovery` trigger at a reboot it orders
itself, as Firebreak's needs. It also links `by-name/system` to the slot's
label: Firebreak's listing of by-name takes it as one more name and asks
nothing of it.

## The build of 2026-12-18, with the fstab fixed

**The first build of the day could not have started, which a review of it
found before any left this computer.** Built as above, `sbin/recovery`
needed `android.hardware.boot@1.0.so`, which TWRP's makefile links for an
A/B build and none of its code that names a slot calls, and `sbin/bootctl`
needed it too. That library needs `libhidlbase.so`,
`libhidltransport.so` and `libhwbinder.so`, which the ramdisk did not
carry: the build made all three and put them under `system/lib`, and
nothing copied them in. The linker loads a binary's every needed library
before it runs, so it would have refused the recovery. The checks made
until then had read strings in the binary, not the libraries it names.
Now `patches/without-boot-hal.patch` leaves that library and `bootctl`
out, and `laser_twrp.link` reads each executable's interpreter and the
libraries it names, one after the other, and refuses a ramdisk that does
not carry one of them; both packers call it. It passes on the ramdisk of
2026-12-17, whose 32 executables all link, names nine chains on the first
build's, and passes on this one.

`build.sh` ran from a fresh output directory against the same 226 pinned
projects, every revision checked again: 1 min 23 s of make with 24 jobs. Its
first run stopped in `repo sync`: the checkout of this repository under
`.repo/manifests` stood on `f152709`, this repository's commit before it
was amended into `4999066`, and repo could not rebase a commit that has no
parent. It was put on `origin/main` by hand; `manifests/pinned.xml` is the
same in both.

- `ramdisk-recovery.img` is 8286844 bytes gzipped, 18442496 uncompressed,
  441 entries, and names `firebreak` on `buildhost`. `sbin/recovery` names
  TWRP 3.7.0_9-0, carries `AB_OTA_UPDATER := true` and no longer `Boot
  slot feature not present`, and needs one library more than that of
  2026-12-17 did, `libhardware.so`, whose own needs that ramdisk already
  carried. `libminuitwrp.so` is 244740 bytes, the headless build;
  `etc/recovery.fstab` in it is this tree's.
- Against the ramdisk of 2026-12-17, four entries are added and none is
  gone, all under `AB_OTA_UPDATER`: `sbin/libhardware.so`, 15936 bytes,
  which `recovery` now links (`Android.mk`);
  `etc/update_engine/update-payload-key.pub.pem`, 451, made from the
  build's default key (`build/make/core/Makefile`); and the empty
  directories `etc/update_engine` and `postinstall`.
- Of the 436 entries the two share, 388 keep their size. `etc/recovery.fstab`
  is 1254 bytes for 850; `prop.default` gains `ro.build.ab_update=true` and
  the build stamps; `file_contexts` differs in its three `#line` paths
  alone, the output directory's; `sbin/libaosprecovery.so` is 4188 bytes
  longer and `sbin/recovery` 312 shorter with the flag; `init` is 60 bytes
  shorter and the two file lists differ; 40 other binaries differ by 4 to
  96 bytes, which was not traced.
- `laser_twrp.pack` passes the fstab check and the link check on this
  ramdisk, and over the stock `boot.img` gives `boot_b.img`, 12091392
  bytes, 491520 under the 12 MiB, where the build of 2026-12-17 gave
  12087296 bytes, 495616 under. Its ramdisk is 4955935 bytes, 4949592
  before. The twenty signed streams are stock's. A second pack gives the
  same image and the same archive, byte for byte. Firebreak's own packer,
  run on it too without a device, takes the same 12091392 bytes and gives
  another image, `d48b02cd…b08609`, since it changes a ramdisk's USB files
  as it does for every build. Its executables link there as well, with the
  one library it leaves out, the ubsan runtime, which nothing that runs
  names. That is the image that ran, in the next section.

| Archive | Size | SHA-256 |
| --- | --- | --- |
| `twrp-laser-3.7.0_9-0-2026-12-18.zip` | 8394223 | `1a2d73f3cbf32bb9312e418b60cad65edc7bf149a8782ea8d981ab7f1d9f19aa` |

`laser_twrp.prebuilt` makes it. It is published, as `recovery-2026-12-18`,
with the daemon and the tool of `recovery-2026-12-17`; its files were
fetched again from their URLs and hashed to the values above.
`python3 -m pytest` passes (99 tests, all fixture-based).

## The build of 2026-12-18 on a Laser (2026-12-18)

Firebreak's `unlock --device laser` ran from end to end on the Echo of the
runs above, with the archive of this build, which Firebreak took from a
computer's cache, as the run came before `recovery-2026-12-18` was
published. The run was to stop in TWRP, at
Firebreak's question before slot A is written, and went past that to its
end, so it is recorded as it ran. No serial is recorded. Everything below
was read afterwards over the rooted system's adb, and nothing was written
to the Echo by hand.

- **The recovery that ran is this build.** The first 12091392 bytes of
  `boot_b` hash to `d48b02cd…b08609`, the image Firebreak's own packer
  makes from this archive, and the rest of the partition is zeros. TWRP's
  log names the build: `ro.build.date=Fri Dec 18 09:30:23 PM CET 2026` and
  `eng.firebr.20261218.213031`.
- **Firebreak's route ran from it to its end.** The recovery answered adb
  inside Firebreak's wait, the run went on from the backup of 2026-12-17,
  and the Echo came up in rooted Fire OS 8349 in slot A: `misc` selects
  slot A with no trigger, and the system answers adb as root.
- **By this fstab TWRP mounted every partition in it at its start.** TWRP
  copies its log, gzipped, to `/cache/recovery/log.gz` in its fourth
  second, with its fstab beside it. That log says what issue #1 found
  missing, where the recovery of 2026-12-17 showed 0 MB:

  ```
  I:AB_OTA_UPDATER := true
  I:Setting active slot B
  I:SAR-DETECT: SAR System detected
  I:Processing '/system'
  I:Processing '/data'
  I:Processing '/cache'
  I:Processing '/persist'
  I:mount -o bind '/data/media' '/sdcard' process ended with RC=0
  ...
  Partition Logs:
  /system_root | /dev/block/platform/11230000.mmc/by-name/system_b | Size: 952MB Used: 289MB Free: 662MB Backup Size: 289MB
     Flags: Can_Be_Mounted Can_Be_Wiped Can_Be_Backed_Up Wipe_Available_in_GUI IsPresent SlotSelect Mount_Read_Only
  /data | /dev/block/platform/11230000.mmc/by-name/userdata | Size: 4966MB Used: 111MB Free: 4808MB Backup Size: 111MB
  /cache | /dev/block/platform/11230000.mmc/by-name/cache | Size: 27MB Used: 0MB Free: 27MB Backup Size: 0MB
  /persist | /dev/block/platform/11230000.mmc/by-name/persist | Size: 11MB Used: 0MB Free: 11MB Backup Size: 0MB
  ```

  Each size there is read with `statfs` after a mount that succeeded
  (`TWPartition::Update_Size`), so system, data, cache and persist were
  each mounted through the controller's by-name directory: the system of
  slot B read-only at `/system_root`, for the SAR detection, and data for
  its media folder, with `/sdcard` bound to it.
- **The slot is on the command line of a recovery boot.** The same log's
  startup commands carry `ro.boot.slot_suffix=_b`, which init sets from
  `androidboot.slot_suffix` on the kernel's command line, and TWRP set
  slot B from it. So `slotselect` names `system_b` here because the Echo
  started from slot B, not because `_b` is TWRP's fallback, as it was in
  the build of 2026-12-17.
- The log ends in TWRP's fourth second, with its theme loaded and its main
  page set. Firebreak's restart of the Echo left no later log in
  `/cache/recovery`, so what TWRP did while the route ran is known only
  from the route's having finished.
- **The rooted system's first boot left its ring in a dim teal.** Read over
  adb half an hour into that boot: Fire OS's `uxeventd`, which turns
  Alexa's events into ring animations, failed about every twenty seconds,
  `AIPC can't Connect to Led Controller`, and init started it again; all
  twenty-four LEDs stood at trigger `none`, colour 0, 242, 138 and
  brightness 43, with the brightness PWM flat. No denial in the kernel's
  log named it. A reboot from rooted Fire OS cleared it, by the owner's
  account. Whether the earlier builds left the same is not known, since no
  run looked at the ring in the rooted system.

## Not validated

Not yet run on a Laser: any of TWRP's own commands on these partitions, a
mount of data on request, a backup, a restore or a wipe, since Firebreak's
route sends none and the run above sent none; and what TWRP did after its
fourth second, of which it left no log. Nor, from the releases: the
recovery started by the **stock** U-Boot's recovery path, as it would be on
a unit never rooted, since the one Laser that ran each build has the
bundle's rooted bootloader in its active slot; a second
Laser; a cold start and a reboot of that Echo in the rooted system;
Firebreak's `stock` and its `--overlay`; and the recovery's generic wipe,
format, GUI, encryption and ZIP installation. Until each has run, treat a
first run of it as a test.
