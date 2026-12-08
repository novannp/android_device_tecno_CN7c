#!/bin/bash
set -x
export CN7C_STOCK_VENDOR_BOOT=/mnt/c/CN7c/firmware/SPFlash_CN7c-16.3.0.160SP03_OP005PF001M1/vendor_boot.img
export CN7C_FOX_VENDOR_BOOT=/home/builder/fox_16.0/out/target/product/CN7c/vendor_boot.img
export CN7C_OUT_VENDOR_BOOT=/mnt/c/CN7c/twrp/out/OrangeFox-CN7c-vendor_boot-overlay82-tee.img
export CN7C_MKBOOTIMG=/home/builder/fox_16.0/system/tools/mkbootimg/mkbootimg.py
export CN7C_AVB_FIX=/mnt/c/CN7c/android_device_tecno_CN7c/tools/avb_fix.sh
export CN7C_BCB_BOOTLOADER=/mnt/c/CN7c/android_device_tecno_CN7c/tools/prebuilt/bcb_bootloader.bin
export CN7C_BCB_RECOVERY=/mnt/c/CN7c/android_device_tecno_CN7c/tools/prebuilt/bcb_recovery.bin
export CN7C_AVBTOOL=/home/builder/fox_16.0/external/avb/avbtool.py
export CN7C_DIAG=1
export CN7C_FOX_KEYMASTER=1
export CN7C_MOUNT_FIX=1
export CN7C_PATCHED_SEPOLICY=/tmp/overlay36_patched13
export CN7C_PERMISSIVE=0
export CN7C_LOAD_TOUCH=1
export CN7C_TOUCH_DELAY=1
export CN7C_TOUCH_PRE_SLEEP=0
export CN7C_TOUCH_BETWEEN_SLEEP=1
export CN7C_TOUCH_LOAD=adaptive-ts.ko,focaltech_ft3683g.ko
export CN7C_TOUCH_BUNDLE=adaptive-ts.ko,focaltech_ft3683g.ko
export CN7C_TOUCH_KO_DIR=/mnt/c/CN7c/twrp/touch_modules_patched
export CN7C_EARLY_ADB=1
export CN7C_LOAD_GT9895=0

cd /mnt/c/CN7c/android_device_tecno_CN7c
python3 tools/build_overlay_lz4.py 2>&1 | tee /mnt/c/CN7c/tmp_build82.log
