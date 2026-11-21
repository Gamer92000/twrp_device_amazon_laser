#!/bin/bash
# Build the ADB daemon Firebreak installs into rooted A: AOSP android-7.1.1_r58's static ARM32 adbd,
# from the 29 pinned projects in manifests/pinned.xml. Nothing here is built into a bundle directly:
# `python3 -m laser_twrp.adbd_prebuilt` packs what is to be published (RELEASING.md).
set -eo pipefail
ROOT=$(cd "$(dirname "$0")" && pwd)
REPOSITORY=$(cd "$ROOT/.." && pwd)
: "${ADBD_TREE:=$REPOSITORY/work/adbd}"
: "${JOBS:=4}"
PATCH="$ROOT/patches/system-core-adb-no-verity.patch"
mkdir -p "$ADBD_TREE"
# The manifest is this repository, at its committed HEAD: repo init clones it, so adbd/ must be committed first.
# Off the terminal: on one, repo init asks for a git identity, and this build has none to give.
# repo init's depth shallows the projects, which keeps the tree near 4 GB, and the manifest checkout with them;
# that one is this repository and is taken whole again at once, since made shallow it cannot follow a later commit.
if [ ! -f "$ADBD_TREE/.repo/manifest.xml" ]; then
 (cd "$ADBD_TREE" && repo init -u "$REPOSITORY" -m adbd/manifests/pinned.xml --depth=1 < /dev/null)
fi
if [ "$(git -C "$ADBD_TREE/.repo/manifests" rev-parse --is-shallow-repository)" = true ]; then
 git -C "$ADBD_TREE/.repo/manifests" fetch --unshallow --quiet
fi
(cd "$ADBD_TREE" && repo sync -c -j"$JOBS")
python3 "$ROOT/verify_sources.py" "$ADBD_TREE"
# adbd's remount and verity services are what link libfs_mgr, libfec and with them external/fec, the
# LGPL Reed-Solomon library. An Echo uses neither, so the daemon is built without them and holds
# permissively licensed code only. The revision adbd reports stays system/core's own commit.
# A rerun finds it applied; that check passes silently, where a failed forward check would print an error first.
if ! git -C "$ADBD_TREE/system/core" apply --reverse --check "$PATCH" 2>/dev/null; then
 git -C "$ADBD_TREE/system/core" apply "$PATCH"
fi
mkdir -p "$ADBD_TREE/.host-compat/lib" "$ADBD_TREE/.host-compat/bin"
SYSROOT="$ADBD_TREE/prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.15-4.8/sysroot"
for library in tinfo ncurses; do
 ln -sfn "$SYSROOT/usr/lib/lib${library}.so.5.9" "$ADBD_TREE/.host-compat/lib/lib${library}.so.5"
done
export LD_LIBRARY_PATH="$ADBD_TREE/.host-compat/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
# The 4.9 prebuilts' gcc, g++ and as are python scripts on a hard-coded /usr/bin/python, which Ubuntu does not ship.
for script in $(grep -rlI -m1 '^#! */usr/bin/python$' "$ADBD_TREE"/prebuilts/gcc/linux-x86/*/*-4.9 2>/dev/null); do
 sed -i '1s|^#! */usr/bin/python$|#!/usr/bin/env python|' "$script"
done
# The build packs every shared library it links a static executable against with relocation_packer, which
# lives in the SDK-sized prebuilts/misc; adbd embeds no shared library, so a no-op stands in for that host tool.
mkdir -p "$ADBD_TREE/prebuilts/misc/linux-x86/relocation_packer"
printf '#!/bin/sh\nexit 0\n' > "$ADBD_TREE/prebuilts/misc/linux-x86/relocation_packer/relocation_packer"
chmod 755 "$ADBD_TREE/prebuilts/misc/linux-x86/relocation_packer/relocation_packer"
# The build checks for JDK 8's tools.jar before it parses anything, though it compiles no Java for a daemon.
if [ -z "${JAVA_HOME:-}" ]; then
 for candidate in /usr/lib/jvm/java-8-openjdk* /usr/lib/jvm/java-1.8.0-*; do
  if [ -f "$candidate/lib/tools.jar" ]; then JAVA_HOME=$candidate; break; fi
 done
fi
[ -n "${JAVA_HOME:-}" ] && [ -f "$JAVA_HOME/lib/tools.jar" ] || {
 echo "Android 7.1's build needs JDK 8: set JAVA_HOME to it" >&2; exit 1; }
export JAVA_HOME
# It runs its own Python 2.7.5, a 32-bit binary.
export PATH="$JAVA_HOME/bin:$ADBD_TREE/prebuilts/python/linux-x86/2.7.5/bin:$ADBD_TREE/.host-compat/bin:$PATH"
python --version > /dev/null 2>&1 || {
 echo "Android 7.1's build runs its 32-bit Python 2.7.5; this host has no 32-bit loader (lib32-glibc, or libc6-i386)" >&2
 exit 1; }
cd "$ADBD_TREE"
source build/envsetup.sh
lunch aosp_arm-eng
make -j"$JOBS" adbd
printf '\nadbd built: %s\n' "$ADBD_TREE/out/target/product/generic/root/sbin/adbd"
