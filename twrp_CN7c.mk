# TECNO CAMON 50 Pro/Ultra 5G (CN7c)
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/base.mk)
$(call inherit-product, vendor/twrp/config/common.mk)
$(call inherit-product, device/tecno/CN7c/device.mk)

PRODUCT_DEVICE := CN7c
PRODUCT_NAME := twrp_CN7c
PRODUCT_BRAND := TECNO
PRODUCT_MODEL := TECNO CN7c
PRODUCT_MANUFACTURER := TECNO
PRODUCT_RELEASE_NAME := CN7c
