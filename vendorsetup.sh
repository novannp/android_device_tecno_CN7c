# OrangeFox build vars for TECNO CN7c (FOX_* must live here, never in .mk files)
FDEVICE="CN7c"
CN7C_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ "$1" = "$FDEVICE" -o "$FOX_BUILD_DEVICE" = "$FDEVICE" ] || echo "$BASH_SOURCE" | grep -q "/$FDEVICE/"; then
    export FOX_BUILD_DEVICE="$FDEVICE"
    export FOX_AB_DEVICE=1
    export FOX_VIRTUAL_AB_DEVICE=1
    export FOX_VENDOR_BOOT_RECOVERY=1
    # keep stock platform ramdisk + dtb byte-for-byte, only swap the recovery ramdisk
# export FOX_REFERENCE_VENDOR_BOOT_IMAGE="$CN7C_DIR/prebuilt/vendor_boot.img"
    export FOX_MAINTAINER_PATCH_VERSION=1
    # CN7c uses Trustonic KeyMint 3.0
    export OF_DEFAULT_KEYMASTER_VERSION=3.0
    # Do NOT enable FOX_DRASTIC_SIZE_REDUCTION here: it auto-enables UPX
    # compression of executables, and the packed recovery binary fails on this
    # device (PROT_EXEC|PROT_WRITE failed).  The stock platform ramdisk plus the
    # full recovery ramdisk still fits in the 64 MB vendor_boot partition.
    # export FOX_DRASTIC_SIZE_REDUCTION=1
fi
