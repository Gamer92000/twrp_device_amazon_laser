# TWRP device tree for Amazon Laser

Build headless TWRP and package a slot B recovery FIT for the Amazon Echo
(4th Generation), codename **Laser**, on stock **NS6575/8349**. This is an
unofficial recovery builder. It never connects to or flashes a device and
does not depend on Firebreak or the OS builder. Besides the recovery, it
builds and packs the two other files Firebreak downloads for this Echo:
the adb daemon and the SELinux policy tool.

This is [Cannoli's tree][cannoli] carried over to Laser, the Echo 4th gen,
as [Brownie's tree][brownie] was: the same SoC (an MT8512), and the same
kernel, which is Brownie's in all but 78 bytes of 17,510,400. What is
Laser's own is its storage, eMMC with an ext4 system where a Dot has NAND
with UBI volumes, the stock boot image its recovery is packed into, and the
device tree that boots. Its scripts are the ones that build Cannoli's
recovery. **The adb daemon, the policy tool and a recovery built from this
tree on 2026-12-16 have each run on one Laser**, on 2026-12-17, by
Firebreak's route and from a computer's cache: the recovery started there
and took adb. The recovery of 2026-12-17, with the light ring's script in
it, started on the same Laser in a second run, and its ring lit. Its fstab
named partitions a Laser does not give, which its tester reported as
issue #1. The recovery a build gives now has that fixed, and **ran on the
same Laser on 2026-12-18**, by Firebreak's route to its end: at its start
it mounted the system of slot B, data, cache and persist by that fstab
([VALIDATION.md](VALIDATION.md)).

## Supported device

| Device | Codename | Stock build | Installation |
| --- | --- | --- | --- |
| Amazon Echo (4th Generation) | laser | NS6575/8349 | [recovery-2026-12-17][release]; [Firebreak guide][install] |

The root device-tree layout follows
[R0rt1z2's Echo recovery trees][example]. `AndroidProducts.mk`,
`BoardConfig.mk`, `omni_laser.mk`, `vendorsetup.sh` and `recovery/`
map directly to `device/amazon/laser` in an Android source checkout.
Our pinned manifest and packaging helpers live alongside that tree.

## Laser in one paragraph

The Echo (4th gen) shares the Echo Dot 4th gen's (brownie) MT8512 SoC and
NS6575/8349 build label but not its storage: laser's OTA payload writes an
A/B payload (`boot`, `lk`, `system`, `tee1`, `tee2`, `uboot`) onto **eMMC
with an ext4 system**, not NAND with squashfs/UBI. It has a `recovery`
partition of 16 MiB, all zeros on a stock unit, and nothing in the boot
chain loads it: the LK and U-Boot have no `recovery` partition name. What
starts a recovery is `misc` beginning with `boot-recovery`, which the stock
U-Boot reads and never clears; it then reads 12 MiB of the **active slot's
boot partition** and starts that FIT's `laser-mt8512-recovery` configuration,
with Amazon's kernel and device tree and whatever ramdisk the image holds.
That was read in the 8349 U-Boot's disassembly on 2026-12-16. So Firebreak
puts this tree's recovery into slot B's boot image, as Amazon's own boot
FIT with its ramdisk replaced and its default configuration set to the
recovery's, selects slot B and asks for its recovery.
`boot.img` and `uboot.img` are U-Boot FIT images signed `sha256,rsa2048`
with key hint `fireos-production`, the same signing scheme as cannoli.

The 12 MiB leave little room for a ramdisk: the stock kernel, its device
tree and the FIT's frames take 7,135,463 bytes, so the ramdisk has
5,447,449 as Firebreak packs it with lzma. Laser's stock kernel can unpack
that, since its embedded configuration has every initramfs decompressor.
Built as Cannoli's ramdisk is, this tree's packed to 6,945,813 bytes and
did not fit; so, as Brownie's tree does, it leaves out nano, bash, Python
and MTP, and charger and keymaster's libraries, and its ramdisk then packs
to 4,949,592 bytes.

## Build on x86-64 Linux

Use Python 3.10 or later and a dedicated TWRP tree. Allow about 26 GB.
Run these commands from this repository root:

```sh
sudo apt install python3 git repo build-essential unzip curl rsync bc bison \
  flex libssl-dev libxml2-utils xsltproc zlib1g-dev gcc-multilib g++-multilib lib32z1
python3 -m laser_twrp.prepare "$PWD/work/inputs"
export STOCK_IMAGES="$PWD/work/inputs/images"
export TWRP_TREE="$PWD/work/twrp"
bash build.sh
```

The preparer resolves [FTVDB's Laser 8349 record][firmware], verifies the
pinned OTA SHA-256 and extracts/verifies the stock boot FIT. To use a local
OTA, add `--ota /absolute/path/to/update.bin`. There is no hardcoded CDN
fallback.

`build.sh` syncs `manifests/pinned.xml` and checks all 226 project revisions
before building. It stages the root device-tree files at
`device/amazon/laser`, extracts the stock kernel, applies the headless
graphics, host build and size patches, and, since `BoardConfig.mk` builds
an A/B recovery, the one that leaves out the boot HAL TWRP links then and
does not call. A hash-pinned Python 2.7.18 is built
locally for legacy Android build tools; the Python modules in this
repository use Python 3. `JOBS` defaults to 4. Android's `OUT_DIR` can
select a fresh output directory.

Run `build.sh` again after a sync stops partway: it resumes where it stopped.
The build needs no git identity and changes no git configuration. It runs
again after this repository gains a commit as well: the 226 projects stay
shallow, and the manifest checkout follows the new commit.

On WSL, keep `TWRP_TREE` on the Linux ext4 filesystem (`~/twrp-laser`), not
on the Windows drive: the 9p bridge onto a case-insensitive NTFS target
hangs the source sync around the 20 GB mark. One Ubuntu 22.04 reporter also
needed the `en_US.UTF-8` locale generated first
(`sudo locale-gen en_US.UTF-8`); if a clean build fails on a locale error,
this is the cause.

The ramdisk names `firebreak` as its builder and `buildhost` as its host,
in `ro.build.user`, `ro.build.host` and the fingerprints, so a published
recovery says neither whose account nor which machine made it. `BUILD_USER`
and `BUILD_HOST` set others. An incremental build keeps the names it was
first given; to change them, remove `$TWRP_TREE/out` and build again.

## Package the build

```sh
PRODUCT="$TWRP_TREE/out/target/product/laser"
python3 -m laser_twrp.pack \
  --images "$STOCK_IMAGES" \
  --ramdisk "$PRODUCT/ramdisk-recovery.img" \
  --graphics "$PRODUCT/system/lib/libminuitwrp.so" \
  --output "$PWD/work/recovery"
```

If using `OUT_DIR`, set `PRODUCT` to `$OUT_DIR/target/product/laser`.
Use a new output directory. The result is `boot_b.img` plus
`recovery.json`, which records the build, image hash/size and input
artifact hashes. The recovery takes no serial: its USB gadget reports
`ro.serialno`, the serial of whichever Echo it runs on, so one build serves
every unit. Packaging retains the stock kernel/device tree and checks that
each signed FIT stream is unchanged. It requires the headless graphics
library and rejects images larger than the 12 MiB the stock U-Boot reads,
`12582912` bytes; Firebreak stops on the same size. It also resolves the
ramdisk's fstab as TWRP does, for both slots, against the labels a Laser
gives, and refuses a ramdisk whose fstab names one that is not there. It
also reads each executable's interpreter and follows the libraries it
names, one after the other, and refuses a ramdisk that does not carry one
of them: the linker would refuse to start it.

Nothing is built on top of this recovery: Firebreak makes the recovery
image itself at install time, from the archive below and the stock boot
image, and the loaders and the rooted system image too. Its Laser route
takes all three files from this repository's release: the recovery and the
two below, which this tree packs itself. Neither of the two knows an Echo,
and the programs in them are Cannoli's, byte for byte; their archives name
Laser, so a change to Cannoli's release never reaches a Laser.

## Publish the recovery

`boot_b.img` keeps Amazon's kernel and device tree, so it is never
published. What Firebreak needs to make that image itself is the recovery
ramdisk and the headless graphics library, and neither is Amazon's:

```sh
python3 -m laser_twrp.prebuilt \
  --ramdisk "$PRODUCT/ramdisk-recovery.img" \
  --graphics "$PRODUCT/system/lib/libminuitwrp.so" \
  --output "$PWD/work/prebuilt"
```

Use a new output directory. It writes `twrp-laser-<version>-<date>.zip`
with those two files and a `recovery.json` that names the TWRP version, the
build date and each file's size and SHA-256, and `SHA256SUMS` beside it. The
same inputs give the same archive byte for byte. It makes the same checks
on the ramdisk as `pack` does. It prints the name, size and
SHA-256 to pin in Firebreak, which packs the recovery from it and the
stock boot image at install time. [RELEASING.md](RELEASING.md) has the
procedure.

## Publish the ADB daemon

Rooted Fire OS needs a daemon that runs as root, which the stock user build
does not have, and the one to publish is not Google's either: it is AOSP
android-7.1.1_r58's `system/core/adb`, built here from 29 commit-pinned
projects. `adbd/build.sh` syncs them into a lean tree (near 4 GB; the host
needs Google's `repo` launcher, JDK 8 and a 32-bit loader), applies one
patch and builds the static ARM32 executable. The patch leaves out adb's
remount and verity services, which an Echo does not use and which are what
link Android 7.1's LGPL Reed-Solomon library; what remains is AOSP code
under permissive licences (RELEASING.md, "The ADB daemon").

```sh
ADBD_TREE="$PWD/work/adbd" JOBS=8 bash adbd/build.sh
python3 -m laser_twrp.adbd_prebuilt \
  --tree "$PWD/work/adbd" \
  --output "$PWD/work/adbd-prebuilt"
```

Use a new output directory. The same sources give the same daemon, so the
archive is named for it, `laser-adbd-<hash>.zip`: the daemon, a
`NOTICE.txt` made from the notice files of everything linked into it, and an
`adbd.json`, with `SHA256SUMS` beside it. It prints the name, size and
SHA-256 to pin in Firebreak. Built here on 2026-12-16 it gave
`8c38b2eb…`, 679,524 bytes, the daemon Cannoli's, Brownie's and
Cheesecake's releases hold.

## Publish the policy tool

Firebreak makes the Echo's rooted system image on the computer, and the one
program the Echo runs for that in recovery is `magiskpolicy`, which patches
the SELinux policy there and which TWRP lacks: topjohnwu's `magiskpolicy`
v30.7, unmodified from his APK. `--fetch` downloads the APK pinned and takes
the tool out of it, and the packer makes the archive:

```sh
python3 -m laser_twrp.tools_prebuilt --fetch "$PWD/work/inputs"
python3 -m laser_twrp.tools_prebuilt \
  --policy "$PWD/work/inputs/magiskpolicy32" \
  --output "$PWD/work/tools-prebuilt"
```

Use a new output directory. `laser-tools-<hash>.zip` holds the program,
a `NOTICE.txt` with its licence and where its source is, and `tools.json`,
with `SHA256SUMS` beside it. The same APK gives the same archive, holding
the tool `e5fafc1f…` that ran on a Cannoli, a Brownie and a Cheesecake. It
is under the GPL; [RELEASING.md](RELEASING.md) says what a release of it has
to carry.

## Layout and limitations

- Root `*.mk`, `vendorsetup.sh` and `recovery/`: Android device tree.
- `manifests/pinned.xml`: commit-pinned upstream source projects.
- `patches/`: headless recovery, host build compatibility, size changes,
  and the boot HAL left out of the A/B build.
- `laser_twrp/`: stock preparation, FIT/ramdisk packaging, the checks of a
  ramdisk's fstab and of its executables' libraries, and the archives to
  publish.
- `adbd/`: the ADB daemon's pinned manifest, patch, source check and build
  script.
- `licenses/`: the licence texts of what the archives to publish carry.
- `tests/`: OTA extraction, firmware resolution, packaging, the fstab, the
  executables' libraries and archive checks.

Laser has no screen. Recovery provides an unauthenticated root USB ADB
shell using configfs/FunctionFS, as Cannoli's does, and says on its light
ring that it is up, as Brownie's recovery does. The ramdisk carries that
itself: `recovery/root/sbin/laser-leds.sh`, built in as
`/sbin/laser-leds.sh`, fills the ring's twenty-four LEDs in TWRP's orange
and leaves them lit, and `recovery/root/init.recovery.mt8512.rc`, which
init imports as the recovery's own, starts it once adbd is ready. Neither
packer adds a script for the ring, and Firebreak has none. It lit the ring
on the one Laser to run it, on 2026-12-17. Generic TWRP wipe,
format, GUI, encryption and ZIP installation are not validated for its
eMMC layout. Use the [Firebreak Laser route][install] for installation and
restoration.

The fstab, `recovery/root/etc/recovery.fstab`, names Laser's partitions
under the controller's own by-name directory,
`/dev/block/platform/11230000.mmc/by-name/`. Stock's fstabs write
`bootdevice` there, an alias nothing in this ramdisk makes, which left
the recovery of 2026-12-17 showing 0 MB for system, data, cache and
persist on a Laser.
`system` carries `slotselect`, so TWRP mounts the system of the slot it
started from, `system_a` or `system_b`: `BoardConfig.mk` builds it with
`AB_OTA_UPDATER`, without which TWRP names `_b` from whichever slot it
starts, and a Laser's recovery boot passes the slot to the kernel as
`androidboot.slot_suffix`, as the run of 2026-12-18 showed.
`laser_twrp.fstab`
resolves the fstab of the ramdisk it is given, for both slots, against the
labels one Laser gave, and both packers stop on one that does not resolve.
`laser_twrp.link` does the same for the libraries the ramdisk's executables
name.
By this fstab the recovery of 2026-12-18 mounted, on the one Laser to run
it, the system of slot B read-only, data, cache and persist at its start,
and read each one's size; none of TWRP's own commands on them has run on
one.

```sh
uv run --with pytest python -m pytest -q
uvx ruff check .
uvx ruff format --check .
bash -n build.sh adbd/build.sh
```

See [repository conventions](CONVENTIONS.md), [release
process](RELEASING.md), [source provenance](NOTICE.md)
and [validation](VALIDATION.md). No firmware, kernel binary, generated
image, private key or synced Android source tree is committed.

[firmware]: https://ftvdb.com/echo/firmware/com.amazon.laser.android.os/de6d85aee9055e1f5192ee186d11648c-13323246980-fire-os-6-5-7-5-ns6575-8349-2026-10-27/

[install]: https://github.com/Gamer92000/gamer-firebreak/blob/main/docs/laser.md
[release]: https://github.com/Gamer92000/twrp_device_amazon_laser/releases/tag/recovery-2026-12-17
[cannoli]: https://github.com/Gamer92000/twrp_device_amazon_cannoli
[brownie]: https://github.com/Gamer92000/twrp_device_amazon_brownie

[example]: https://github.com/R0rt1z2/twrp_device_amazon_cronos/tree/20f00d86d36fc1e80a232c3b3e037755ccc14462
