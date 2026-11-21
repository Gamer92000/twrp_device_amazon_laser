# Repository conventions

R0rt1z2's Amazon Echo repositories are the reference for this layout.
The comparison below was checked against his GitHub sources on 2026-11-13
and carried over from the Cannoli recovery repository.

| His example | Laser implementation |
| --- | --- |
| [`twrp_device_amazon_cronos`][cronos] and `twrp_device_amazon_biscuit` name device-specific recovery repos. | `twrp_device_amazon_laser` uses the same naming pattern. |
| Cronos has `AndroidProducts.mk`, `BoardConfig.mk`, `omni_cronos.mk`, `vendorsetup.sh` and `recovery/` at the repo root. | Laser has the corresponding files at its root, staged into `device/amazon/laser`. |
| Cronos selects `omni_cronos-eng` and `RECOVERY_VARIANT := twrp`. | Laser retains `omni_laser-eng` and its verified TWRP settings. |
| [`amonet`][amonet] keeps the unlock chain separate from recovery trees. | Firebreak installs and makes the loaders, the recovery image and the rooted system image itself; this repository builds TWRP and packs the adb daemon and the policy tool Firebreak downloads. |
| The amonet README lists devices, codenames and device-specific XDA installation links. | Both READMEs list the supported device/build. No Laser XDA thread or installation guide exists yet. |
| His [LineageOS release script][ota] uploads artifacts to GitHub Releases and tracks download metadata separately. | Source stays in Git; future release notes will identify source revisions, artifacts and checksums. No release is published by the build command. |

## Device-specific differences

The naming and root tree layout follow his example; hardware
configuration must remain Laser-specific. His Cronos tree targets
MT8163 with a screen and an amonet boot chain. Laser uses MT8512, eMMC
with an ext4 system and headless recovery. Copying Cronos partition
sizes, kernel offsets, display flags, `TW_AMONET` or installation
commands would be incorrect; even cannoli's NAND UBI settings do not
carry over, only its headless USB ADB approach does.

The tree includes no prebuilt kernel. Laser instead extracts its
hash-verified kernel from the stock OTA linked by FTVDB. `prebuilts/`
is ignored. The pinned manifest and offline packaging helpers remain
alongside our device tree because Laser needs a stock FIT with a
replacement ramdisk. This is an unofficial port; it is not maintained
or endorsed by R0rt1z2.

His LineageOS OTA script is evidence for separating releases from
source, not a compatible build or update implementation for Laser. Its
automatic upload and OTA behavior is not copied. The ramdisk names
`firebreak` on `buildhost` as its builder, so a published archive says
neither whose account nor which machine made it.

Each builder runs independently. `recovery.json` carries the build, size
and hash between them. Small FIT/CPIO and OTA helpers remain vendored so a
build does not require an installer checkout or a private Git package
dependency.

## Supporting references

[TeamWin's compilation FAQ][teamwin] describes minimal manifests and
device trees. Its [maintainer process][maintainer] requires a device
tree and working-device validation for official inclusion - Laser's
recovery has run on one unit, on 2026-12-17, and official inclusion is
not sought. The
[OmniROM compilation guide][omni] documents the source-manifest
approach.

Direct forum access returned 502 during the Cannoli review, so the
comparison uses his GitHub code and documentation. We are following his
observed example, not claiming an XDA-wide mandatory standard. See
[the release process](RELEASING.md) for future publication.

[cronos]: https://github.com/R0rt1z2/twrp_device_amazon_cronos/tree/20f00d86d36fc1e80a232c3b3e037755ccc14462
[amonet]: https://github.com/R0rt1z2/amonet/tree/d6179b8a2ba45fb641acc38b1cf3e848e8ff235d
[ota]: https://github.com/R0rt1z2/OTA/blob/e94ec6b117f534eaf2c799fe47d00076b9603cd9/scripts/release.sh
[teamwin]: https://twrp.me/faq/howtocompiletwrp.html
[maintainer]: https://twrp.me/faq/OfficialMaintainer.html
[omni]: https://github.com/omnirom/android_bootable_recovery/wiki/%5BDEV%5DHow-to-compile-TWRP-touch-recovery
