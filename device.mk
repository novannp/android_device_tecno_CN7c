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

# Debuggable ROM: adb root on USB without confirmation, logcat early.
# ro.debuggable / ro.adb.secure are already set by the userdebug build;
# overriding them here makes gen_build_prop fail with duplicate sysprops.
# 128 keeps frame history above the buffer-queue resize that deadlocks libgui.
PRODUCT_PROPERTY_OVERRIDES += \
    persist.sys.usb.config=mtp,adb \
    service.adb.root=1 \
    persist.logd.size=4M \
    logd.size=4M \
    ro.lib_gui.frame_event_history_size=128 \
    ro.crdroid.maintainer=Vanz \
    debug.hwui.renderer=skiavk

# The TEE has no factory keybox (/mnt/vendor/persist/keybox is empty), so key
# attestation has to come from remote provisioning. Without these keystore2
# reports ATTESTATION_KEYS_NOT_PROVISIONED and "RKP is disabled, no default URL".
PRODUCT_PRODUCT_PROPERTIES += \
    remote_provisioning.enable_rkpd=true \
    remote_provisioning.hostname=remoteprovisioning.googleapis.com

# MindTheGapps baklava. Product image grows, so the flashable zip must resize product.
ifeq ($(WITH_GAPPS),true)
$(call inherit-product, vendor/gapps/arm64/arm64-vendor.mk)
endif

# system_ext/product are a few hundred KB larger than the stock logical
# partitions on this device.  Drop the heavy optional apps so the images fit
# without re-packing them with a different mkfs.erofs.
PRODUCT_PACKAGES -= \
    AxSandbox \
    GameSpace \
    OmniStyle \
    AxQuickLook
