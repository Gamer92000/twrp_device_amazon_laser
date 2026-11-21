$(call inherit-product, $(SRC_TARGET_DIR)/product/aosp_base.mk)
$(call inherit-product-if-exists, vendor/omni/config/common.mk)

PRODUCT_DEVICE := laser
PRODUCT_NAME := omni_laser
PRODUCT_BRAND := Amazon
PRODUCT_MANUFACTURER := Amazon
# Stock build.prop (read directly from the extracted system image of the
# real 8349 OTA): ro.product.model=AEOLS, ro.product.device=laser,
# ro.product.name=laser_mt8512, ro.mtk_emmc_support=1. FTVDB's page titles
# distinguish laser ("Echo - 4th Gen (2020)", no "Dot") from the Echo Dot
# 4th gen (brownie): laser is the full-size Echo despite the shared
# MT8512 SoC and NS6575/8349 build label.
PRODUCT_MODEL := Echo (4th Gen)
PRODUCT_MAKEFILES := \
    $(LOCAL_DIR)/omni_laser.mk
