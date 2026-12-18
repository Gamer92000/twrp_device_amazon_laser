DEVICE_PATH := device/amazon/laser

TARGET_ARCH := arm
TARGET_ARCH_VARIANT := armv7-a-neon
TARGET_CPU_ABI := armeabi-v7a
TARGET_CPU_ABI2 := armeabi
TARGET_CPU_VARIANT := cortex-a7

TARGET_BOARD_PLATFORM := mt8512
TARGET_BOOTLOADER_BOARD_NAME := mt8512
TARGET_NO_BOOTLOADER := true
TARGET_PREBUILT_KERNEL := $(DEVICE_PATH)/prebuilts/zImage

# Kernel load/entry address, read directly from the stock boot FIT's
# /images/kernel-1 "load"/"entry" properties (0x40008000), confirmed from
# the real boot.img. Cannoli's tree carries the same address.
BOARD_KERNEL_BASE := 0x40008000
# Page size is not verified against hardware; carried over from cannoli's
# tree as a starting assumption. Confirm before flashing. There is no
# BOARD_FLASH_BLOCK_SIZE here: that setting is NAND-erase-block-specific
# and laser's real OTA payload confirms laser is eMMC, not NAND - it does
# not apply to this device at all.
BOARD_KERNEL_PAGESIZE := 4096
# Boot partition sizes, read from the one device surveyed in fastboot:
# `partition-size:boot_a`/`boot_b` = 0x1000000 = 16777216 bytes. The
# stock boot image itself is 10469376 bytes (0x9fc000, from the OTA
# payload manifest).
BOARD_BOOTIMAGE_PARTITION_SIZE := 16777216
# The dedicated `recovery` partition's size, read from the same survey
# (`partition-size:recovery` = 0x1000000): the same size as the boot
# slots, and larger than every repacked image built so far.
BOARD_RECOVERYIMAGE_PARTITION_SIZE := 16777216

RECOVERY_VARIANT := twrp
BOARD_BUILD_SYSTEM_ROOT_IMAGE := true
# Laser is A/B: its labels are system_a and system_b, with no plain system, and the
# fstab's slotselect has TWRP append the suffix of the slot it started from. TWRP reads
# that suffix, androidboot.slot_suffix on the kernel's command line, only as an A/B
# build: without this it names _b from whichever slot it started. An A/B build of TWRP
# also links android.hardware.boot@1.0, which none of its code for a slot calls and
# whose libraries this tree does not carry: patches/without-boot-hal.patch leaves it
# and bootctl out, which depends on them too.
AB_OTA_UPDATER := true
TARGET_USERIMAGES_USE_EXT4 := true
TARGET_RECOVERY_DEVICE_DIRS := $(DEVICE_PATH)
TARGET_RECOVERY_FSTAB := $(DEVICE_PATH)/recovery/root/etc/recovery.fstab

TW_THEME := portrait_mdpi
TW_EXCLUDE_TWRPAPP := true
TW_EXCLUDE_SUPERSU := true
TW_INCLUDE_BCBTOOL := true
TW_NO_LEGACY_PROPS := true
TW_INCLUDE_CRYPTO := false
# The stock U-Boot reads 12582912 bytes of the boot partition, and the stock kernel, its
# device tree and the FIT's frames take 7135463 of them, which leaves 5447449 for the
# ramdisk as Firebreak packs it. Built as Cannoli's ramdisk is, this one packed to 6945813
# bytes, so nano, bash, Python and MTP are left out here, and charger and keymaster's
# libraries by two of the patches build.sh applies.
TW_EXCLUDE_NANO := true
TW_EXCLUDE_BASH := true
TW_EXCLUDE_PYTHON := true
TW_EXCLUDE_MTP := true

ALLOW_MISSING_DEPENDENCIES := true
