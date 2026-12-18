#!/bin/bash
set -eo pipefail
ROOT=$(cd "$(dirname "$0")" && pwd)
: "${TWRP_TREE:=$ROOT/work/twrp}"
: "${JOBS:=4}"
: "${STOCK_IMAGES:?Set STOCK_IMAGES to the extracted 8349 images directory}"
mkdir -p "$TWRP_TREE"
# Off the terminal: on one, repo init asks for a git identity, and this build has none to give.
# repo init's depth shallows the 226 projects, which keeps the tree at 26 GB, and the manifest checkout with them; that one is this repository and is taken whole again at once, since made shallow it cannot follow a later commit: repo sync rebases it onto that and needs the commit before the one it has.
if [ ! -f "$TWRP_TREE/.repo/manifest.xml" ]; then
 (cd "$TWRP_TREE" && repo init -u "$ROOT" -m manifests/pinned.xml --depth=1 < /dev/null)
fi
if [ "$(git -C "$TWRP_TREE/.repo/manifests" rev-parse --is-shallow-repository)" = true ]; then
 git -C "$TWRP_TREE/.repo/manifests" fetch --unshallow --quiet
fi
(cd "$TWRP_TREE" && repo sync -c -j"$JOBS")
python3 "$ROOT/verify_sources.py" "$TWRP_TREE"
for mapping in 'build/make:build-make.patch' 'build/soong:build-soong.patch' 'bootable/recovery:headless.patch' 'build/make:without-charger.patch' 'bootable/recovery:without-keymaster.patch' 'bootable/recovery:without-boot-hal.patch'; do
 target=${mapping%:*};patch=${mapping#*:}
 # A rerun finds it applied; that check passes silently, where a failed forward check would print an error first.
 if ! git -C "$TWRP_TREE/$target" apply --reverse --check "$ROOT/patches/$patch" 2>/dev/null; then
  git -C "$TWRP_TREE/$target" apply "$ROOT/patches/$patch"
 fi
done
mkdir -p "$TWRP_TREE/device/amazon/laser/prebuilts" "$TWRP_TREE/.host-compat/lib"
DEVICE_TREE="$TWRP_TREE/device/amazon/laser"
if [ "$ROOT" != "$(cd "$DEVICE_TREE" && pwd)" ]; then
 for file in AndroidProducts.mk BoardConfig.mk omni_laser.mk vendorsetup.sh; do
  cp -a "$ROOT/$file" "$DEVICE_TREE/$file"
 done
 cp -a "$ROOT/recovery/." "$DEVICE_TREE/recovery/"
fi
python3 - "$ROOT" "$TWRP_TREE" "$STOCK_IMAGES" <<'PY'
import sys
from pathlib import Path
root,tree,images=map(Path,sys.argv[1:]);sys.path.insert(0,str(root))
from laser_twrp.fit import Fit
from laser_twrp.images import verified, STOCK
boot=Fit(verified(images/'boot.img', STOCK['boot.img']))
(tree/'device/amazon/laser/prebuilts/zImage').write_bytes(boot.prop('/images/kernel-1','data'))
PY
for library in tinfo ncurses; do
 ln -sfn "$TWRP_TREE/prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.15-4.8/sysroot/usr/lib/lib${library}.so.5.9" "$TWRP_TREE/.host-compat/lib/lib${library}.so.5"
done
export LD_LIBRARY_PATH="$TWRP_TREE/.host-compat/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export LC_ALL=C
if [ ! -x "$TWRP_TREE/.host-compat/python2/bin/python2.7" ]; then
 curl -fL https://www.python.org/ftp/python/2.7.18/Python-2.7.18.tgz \
  -o "$TWRP_TREE/.host-compat/Python-2.7.18.tgz"
 (cd "$TWRP_TREE/.host-compat" && \
  echo 'da3080e3b488f648a3d7a4560ddee895284c3380b11d6de75edb986526b9a814  Python-2.7.18.tgz' | sha256sum -c - && \
  tar xzf Python-2.7.18.tgz && cd Python-2.7.18 && \
  CFLAGS="-O2 -std=gnu99" ./configure --prefix="$TWRP_TREE/.host-compat/python2" --without-ensurepip && \
  make -j"$JOBS" && make install)
fi
export PATH="$TWRP_TREE/.host-compat/python2/bin:$PATH"
python2.7 -c 'import zlib'
# The 4.9 prebuilts' gcc, g++ and as are python scripts on a hard-coded /usr/bin/python, which Ubuntu does not ship.
for script in $(grep -rlI -m1 '^#! */usr/bin/python$' "$TWRP_TREE"/prebuilts/gcc/linux-x86/*/*-4.9); do
 sed -i '1s|^#! */usr/bin/python$|#!/usr/bin/env python|' "$script"
done
cd "$TWRP_TREE"
source build/envsetup.sh
lunch omni_laser-eng
# The build stamps its builder into the ramdisk: ro.build.user, ro.build.host and the fingerprints name the account and the machine it ran on, so the make is told a fixed pair; BUILD_USER and BUILD_HOST set others.
mkdir -p "$TWRP_TREE/.host-compat/bin"
printf '#!/bin/sh\necho "%s"\n' "${BUILD_HOST:-buildhost}" > "$TWRP_TREE/.host-compat/bin/hostname"
chmod 755 "$TWRP_TREE/.host-compat/bin/hostname"
# TWRP installs its theme with {themeversion} in it, and the install step of its recovery module, which follows the theme's,
# replaces that with the version. In a build in place the theme's install runs again on every make and that step only when
# the module changes, so a rerun would carry the placeholder into the ramdisk and the recovery would read theme version 0.
# Removing the installed module makes the step run again.
TWRES="$ANDROID_PRODUCT_OUT/recovery/root/twres"
if grep -q '{themeversion}' "$TWRES/ui.xml" 2>/dev/null; then
 rm -f "$ANDROID_PRODUCT_OUT/recovery/root/sbin/recovery"
fi
PATH="$TWRP_TREE/.host-compat/bin:$PATH" USER="${BUILD_USER:-firebreak}" \
 make -j"$JOBS" "$ANDROID_PRODUCT_OUT/ramdisk-recovery.img" \
 "$ANDROID_PRODUCT_OUT/system/lib/libminuitwrp.so"
if grep -q '{themeversion}' "$TWRES/ui.xml"; then
 echo "TWRP left its theme version unsubstituted; remove $TWRP_TREE/out and build again" >&2
 exit 1
fi
printf '\nRecovery built. Run python3 -m laser_twrp.pack with artifacts from %s.\n' "$ANDROID_PRODUCT_OUT"
