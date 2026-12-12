DEVICE_PATH := device/tecno/CN7c

$(call inherit-product, $(SRC_TARGET_DIR)/product/emulated_storage.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/generic_ramdisk.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/virtual_ab_ota/vabc_features.mk)

PRODUCT_SHIPPING_API_LEVEL := 34
# Stock vendor is VNDK 34; stock system_ext shipped com.android.vndk.v34
PRODUCT_EXTRA_VNDK_VERSIONS := 34
PRODUCT_USE_DYNAMIC_PARTITIONS := true
# tr_* Transsion partitions live in super; never rebuild super, flash per-partition instead
PRODUCT_BUILD_SUPER_PARTITION := false
PRODUCT_BUILD_VENDOR_BOOT_IMAGE := false
# Prebuilt boot, no recovery image. Without this, bacon's mv has an empty source.
# ROM install zip is package_flashable.sh, not a payload.bin OTA.
PRODUCT_BUILD_GENERIC_OTA_PACKAGE := false

PRODUCT_SOONG_NAMESPACES += $(DEVICE_PATH)
DEVICE_PACKAGE_OVERLAYS += $(DEVICE_PATH)/overlay

PRODUCT_PACKAGES += \
    update_engine \
    update_engine_sideload \
    update_verifier \
    TranssionCamera \
    ImagingAiEngine

PRODUCT_CHARACTERISTICS := nosdcard

# 128 keeps frame history above the buffer-queue resize that deadlocks libgui.
PRODUCT_PROPERTY_OVERRIDES += \
    persist.sys.usb.config=mtp,adb \
    ro.lib_gui.frame_event_history_size=128
