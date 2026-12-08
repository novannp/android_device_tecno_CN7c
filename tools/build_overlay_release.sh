#!/bin/bash
# Known-good CN7c OrangeFox overlay (overlay104): decrypt + MTP + touch + BCB guard.
# Run inside the WSL build host.  Override FOX_TREE / STOCK_VB / OUT as needed.
set -e
HERE=$(cd "$(dirname "$0")/.." && pwd)
FOX_TREE=${FOX_TREE:-/home/builder/fox_16.0}
P=$HERE/tools/prebuilt

export CN7C_STOCK_VENDOR_BOOT=${STOCK_VB:-/mnt/c/CN7c/firmware/SPFlash_CN7c-16.3.0.160SP03_OP005PF001M1/vendor_boot.img}
export CN7C_FOX_VENDOR_BOOT=$FOX_TREE/out/target/product/CN7c/vendor_boot.img
export CN7C_OUT_VENDOR_BOOT=${OUT:-/mnt/c/CN7c/twrp/out/OrangeFox-CN7c-vendor_boot-release.img}
export CN7C_MKBOOTIMG=$FOX_TREE/system/tools/mkbootimg/mkbootimg.py
export CN7C_AVBTOOL=$FOX_TREE/external/avb/avbtool.py
export CN7C_AVB_FIX=$HERE/tools/avb_fix.sh
export CN7C_BCB_BOOTLOADER=$P/bcb_bootloader.bin
export CN7C_BCB_RECOVERY=$P/bcb_recovery.bin
export CN7C_PATCHED_SEPOLICY=$P/sepolicy_overlay36_patched13

export CN7C_DIAG=1 CN7C_EARLY_ADB=1 CN7C_FOX_KEYMASTER=1 CN7C_MOUNT_FIX=1 CN7C_PERMISSIVE=0
export CN7C_LOAD_TOUCH=1 CN7C_TOUCH_DELAY=1 CN7C_TOUCH_PRE_SLEEP=0 CN7C_TOUCH_BETWEEN_SLEEP=1
export CN7C_TOUCH_LOAD=adaptive-ts.ko,focaltech_ft3683g.ko
export CN7C_TOUCH_BUNDLE=adaptive-ts.ko,focaltech_ft3683g.ko
export CN7C_TOUCH_KO_DIR=${TOUCH_KO_DIR:-/mnt/c/CN7c/twrp/touch_modules_patched}
export CN7C_LOAD_GT9895=0
export CN7C_BINDER_RECO=1 CN7C_HIDL_NULLFIX=1 CN7C_FOX_SM=1 CN7C_BCB_GUARD=1
# Rebuilt with patches/bootable_recovery applied (ninja target .../system/bin/recovery).
export CN7C_FOX_RECOVERY_BIN=$FOX_TREE/out/target/product/CN7c/recovery/root/system/bin/recovery
# Diagnostics: logd.txt (vold/TWRP logs) and keystore2/HAL logs + crash dumps.
export CN7C_LOGSINK=$P/cn7c_logsink
export CN7C_CRASH_SHIM=$P/libcrashdump.so

cd "$HERE"
python3 tools/build_overlay_lz4.py
