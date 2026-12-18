# Release process

Building does not publish sources, create a GitHub release or post to
XDA. The model for eventual publication is R0rt1z2's separation of device
sources, downloadable artifacts and
[device-specific installation threads](https://github.com/R0rt1z2/amonet/tree/mt8163-echo-show).

When preparing a public source release, identify the exact source commit
and pinned manifest, supported device and stock build, build commands,
known limitations and validation results. Link the matching recovery source,
Firebreak installer and FTVDB stock record. Retain existing licenses and
credits. Record changes against the preceding release.

Three artifacts of this tree are meant for publication, and Firebreak fetches
each as it fetches boot-root.zip: from a fixed URL, pinned by SHA-256 and
size. None of the three holds anything of Amazon's; Firebreak makes what
does itself, the loaders, the recovery image and the rooted system image,
from Amazon's own OTA and from these. All three go into one release, tagged
for the recovery it was made with, `recovery-<build date>`, so one URL
serves the set Firebreak's pins name. The sections below have each: the
recovery, the ADB daemon and the policy tool. **The daemon, the policy
tool and the recovery archive of 2026-12-16 each ran on one Laser on
2026-12-17**, by Firebreak's route, taken from a computer's cache: the
recovery started and took adb, the daemon gave rooted Fire OS
its root shell and the policy tool patched the policy in the recovery's
memory. The recovery archive pinned in Firebreak is a later build, that of
2026-12-17, with the light ring's script in it: it started on the same
Laser in a second run that day, and its ring lit, and a third run, from
the TWRP it left, wrote the rooted image from under it, by the tester's
account; the other two were built on
2026-12-16. The release of 2026-12-18 holds the build of that day, with the
fstab fixed, which ran on the same Laser from end to end; `VALIDATION.md`
has it. Both releases are published: before one exists, Firebreak's Laser
guide says how a run takes its files from a computer's cache. The daemon and the policy tool are the
artifacts [Cannoli's tree][cannoli] publishes, from the same sources and the
same scripts, packed again here as Laser's: Firebreak's Laser route
downloads all three from this repository's release, and nothing from
Cannoli's, so a change to one release never reaches the other Echo.

[cannoli]: https://github.com/Gamer92000/twrp_device_amazon_cannoli

## The recovery to publish

`laser_twrp.prebuilt` makes it (README.md, "Publish the recovery"): the
recovery ramdisk and the headless graphics library with a manifest. Neither
is Amazon's. `boot_b.img` keeps Amazon's kernel and device tree, so it is not
published: Firebreak packs it at install time, into slot B's boot image, and
a maintainer's own build of it stays a local build output.

1. Build, and check that the result packs: `laser_twrp.pack` into a directory
   under `work/`. The stock U-Boot reads 12582912 bytes of a boot partition,
   and the stock kernel, its device tree and the FIT's frames leave
   5447449 of them for the ramdisk; a larger one `pack` refuses with
   `Recovery image exceeds its volume`, and Firebreak stops on the same
   size. The ramdisk of 2026-12-17 packs to 4949592 bytes as Firebreak packs
   it. It fits only because the tree leaves out nano, bash, Python and MTP,
   and charger and keymaster's libraries, as Brownie's tree does: built as
   Cannoli's is, it packed to 6945813 bytes and did not fit.
2. Run it on an Echo before the first release of a new recovery, or say in
   the release notes that nobody has. The archive of 2026-12-16 started on
   one Laser on 2026-12-17, by Firebreak's route; the archive of
   2026-12-17, with the light ring's script, started on the same Laser in
   a second run, and its ring lit; and the archive of 2026-12-18, with the
   fstab fixed, ran on the same Laser on 2026-12-18 by Firebreak's route to
   its end, mounting the system, data, cache and persist by that fstab.
3. `python3 -m laser_twrp.prebuilt --ramdisk ... --graphics ... --output
   work/prebuilt`. It prints the archive's name, size and SHA-256. The same
   inputs give the same archive, so the numbers can be reproduced.
4. Create a GitHub release on this repository tagged
   `recovery-<build date>`, and attach the
   archive and `SHA256SUMS`, and with them the other two artifacts, the
   daemon and the policy tool, each with its `SHA256SUMS`: one release holds
   all that Firebreak downloads. The date is the one in the archive's name.
   Name the source in the release notes, as "Notices and source" below says.
5. Put the archive's name, size and SHA-256, and the release URL, in
   Firebreak's Laser route, `RECOVERY` in `firebreak/devices/laser.py`, as
   they are for the archive of 2026-12-17. A published archive is never
   replaced under the same name: a new build gets a new release and new
   pins.

Publish only artifacts intentionally built for distribution. The ramdisk
names `firebreak` on `buildhost` as its builder, which `build.sh` fixes for
the make; read `ro.build.user` and `ro.build.host` over before uploading all
the same, as the last check that the build was the script's.

## The ADB daemon to publish

Rooted Fire OS needs a daemon that runs as root, which the stock user build
does not have. Firebreak's older routes took Google's daemon out of his
Android 7.1.1 emulator image. That is AOSP `system/core/adb`: built here
from the public tag, it differs from Google's in 32 bytes, the build ID and
the commit hash in its version string. Google's SDK terms let a component
under an open-source licence be passed on under that licence. But a static
Android 7.1.1 daemon links `external/fec`, Phil Karn's Reed-Solomon code
under the LGPL, through its verity services; of Google's build we could
offer neither the objects to relink against a changed library nor its exact
sources. So the daemon to publish is built here, without the remount and
verity services and so without that library: `adbd/build.sh`, then
`python3 -m laser_twrp.adbd_prebuilt` (README.md, "Publish the ADB daemon").
It is AOSP code under Apache-2.0 and BSD-style licences, with GCC's runtime
library under its exception; the archive's `NOTICE.txt` holds the notice file
of every project linked in.

1. Build and pack. The same sources give the same daemon: Cannoli's tree's
   three builds gave `8c38b2eb…`, 679,524 bytes, and a build here on
   2026-12-16 gave the same. An archive packed here is not Cannoli's
   `adbd-8c38b2eb.zip`, as its notice and its manifest name this repository
   and Laser, so it has another name, `laser-adbd-<hash>.zip`: the two never
   meet in Firebreak's cache.
2. Run it on an Echo before the first release of a new daemon, or say in the
   release notes that nobody has. Cannoli's gave a Dot root adb over USB
   with no key on 2026-12-01, and a Brownie's and a Cheesecake's too, the
   last from the computer's key alone, as Firebreak now locks it. The
   Lasers rooted before this route ran the OS builder's daemon, another
   binary; this one gave a Laser root adb from the computer's key alone on
   2026-12-17.
3. Attach the archive and its `SHA256SUMS` to the recovery's release,
   `recovery-<build date>`, which holds all that Firebreak downloads.
4. Put the archive's name, size and SHA-256, and the release URL, in
   Firebreak's Laser route. It is never replaced under the same name: other
   bytes get another name, release and pins.

This is the maintainers' reading of those licences and terms, not legal advice.

## The policy tool to publish

Firebreak makes the Echo's rooted system image on the computer, and the one
program the Echo runs for that in recovery is `magiskpolicy`, which TWRP
lacks: topjohnwu's, unmodified from his Magisk v30.7, in one archive made by
`python3 -m laser_twrp.tools_prebuilt` (README.md, "The policy tool to
publish"). It is under the GPL, version 3; `NOTICE.txt` in the archive carries
the licence's full text and where Magisk's source is. A release of the binary
has to offer its corresponding source from the same place.

1. Pack. The same APK gives the same tool: `magiskpolicy` `e5fafc1f…`,
   256,104 bytes. An archive packed here is not Cannoli's
   `cannoli-tools-0ff82b74.zip`, as its notice and its manifest name
   Laser, so it has another name: `laser-tools-0ff82b74.zip`, with the tool
   `e5fafc1f…` in it, the one that ran on a Cannoli, on a Brownie, on a
   Cheesecake and, on 2026-12-17, in a Laser's recovery.
2. Attach the archive and its `SHA256SUMS` to the recovery's release,
   `recovery-<build date>`, which holds all that Firebreak downloads.
3. Name the Magisk tag, `v30.7`, in the release notes, with its repository.
4. Put the archive's name, size and SHA-256, and the release URL, in
   Firebreak's Laser route. It is never replaced under the same name: other
   bytes get another name, release and pins.

The same reading of that licence applies as above, and the same reservation:
this is not legal advice.

## Notices and source

The ramdisk is this tree's own build, and it carries more than TWRP's
Apache-2.0 code: the e2fsprogs, exFAT and `sgdisk` tools (GPL-2.0),
`mkfs.fat` and `fsck.fat` (GPL-3.0), `sbin/toybox` (BSD), and `sbin/adbd`,
which statically links the LGPL Reed-Solomon library of Android 9's
`external/fec` through its verity code. It carries neither bash nor nano.
For all of these the corresponding source is the same thing: this repository
at the release's tag, whose `manifests/pinned.xml` and `patches/` build that
very ramdisk. Say so in the release notes: name the tag and this repository
as the source, and that each project stands at the revision the manifest
pins.

The daemon and the policy tool are Cannoli's tree's artifacts as well, from
the same sources and the same scripts. A Laser release carries its own, and
Firebreak's Laser route downloads them from there.

An eventual XDA opening post should identify Laser/NS6575/8349, point to
those exact sources and downloads, and link the installation and restore
guide. Include what works, untested operations, changes and credits. The
Firebreak guide has the install and its return to stock. Link the real thread
from the supported-device table once one is published; until then the
Firebreak guide is the installation entry.

The first release is `recovery-2026-12-17`, published on 2026-12-17: the
archive of that day with the other two artifacts. Firebreak's route ran on
one Laser on 2026-12-17 with those two and the recovery archive of
2026-12-16, and the archive of 2026-12-17 started on the same Laser in a
second run. The second is `recovery-2026-12-18`, published on 2026-12-18:
the archive of that day, with the fstab fixed, with the same two artifacts.
It ran on the same Laser from end to end before the release, and its three
files were fetched again from their URLs and hashed to their pins. No XDA
thread is claimed.
