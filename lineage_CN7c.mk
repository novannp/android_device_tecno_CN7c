WITH_GAPPS := false

$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/full_base_telephony.mk)
$(call inherit-product, device/tecno/CN7c/device.mk)
$(call inherit-product, vendor/lineage/config/common_full_phone.mk)

TARGET_BOOT_ANIMATION_RES := 1080

PRODUCT_NAME := lineage_CN7c
PRODUCT_DEVICE := CN7c
PRODUCT_MANUFACTURER := TECNO
PRODUCT_BRAND := TECNO
PRODUCT_MODEL := TECNO CN7c

PRODUCT_GMS_CLIENTID_BASE := android-transsion

PRODUCT_BUILD_PROP_OVERRIDES += \
    BuildDesc="vnd_cn7c_h788-user 16 BP2A.250605.031.A3 301600072 release-keys" \
    BuildFingerprint=TECNO/CN7c-OP-M1/TECNO-CN7c:16/BP2A.250605.031.A3/301600072:user/release-keys \
    DeviceName=TECNO-CN7c \
    DeviceProduct=CN7c-OP-M1

# Paksa build OTA package walau tidak ada recovery image (TARGET_NO_RECOVERY)
PRODUCT_BUILD_GENERIC_OTA_PACKAGE := true
