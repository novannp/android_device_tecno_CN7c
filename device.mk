LOCAL_PATH := device/tecno/CN7c

$(call inherit-product, $(SRC_TARGET_DIR)/product/emulated_storage.mk)
# Virtual A/B with compressed snapshots (ro.virtual_ab.compression.enabled=true on stock)
$(call inherit-product, $(SRC_TARGET_DIR)/product/virtual_ab_ota/compression.mk)

AB_OTA_UPDATER := true
AB_OTA_PARTITIONS += boot init_boot vendor_boot dtbo vbmeta vbmeta_system vbmeta_vendor \
    system system_ext product vendor odm vendor_dlkm odm_dlkm system_dlkm

PRODUCT_PACKAGES += \
    update_engine \
    update_engine_sideload \
    update_verifier \
    fastbootd \
    android.hardware.fastboot-service.example_recovery

PRODUCT_USE_DYNAMIC_PARTITIONS := true
PRODUCT_SHIPPING_API_LEVEL := 31
PRODUCT_SOONG_NAMESPACES += $(LOCAL_PATH)
