#!/bin/bash
# Pack a recovery-flashable zip. No payload.bin, no vendor_boot (OrangeFox stays).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
OUT="${OUT:-/home/builder/crdroid/out/target/product/CN7c}"
AVB="${AVB:-/home/builder/crdroid/out/host/linux-x86/bin/avbtool}"
STOCK="${STOCK:-/mnt/c/CN7c/firmware/SPFlash_CN7c-16.3.0.160SP03_OP005PF001M1}"
# Same name bacon uses: vendor/lineage/config/version.mk + LINEAGE_BUILD from lunch.
VER_MK="${ANDROID_BUILD_TOP:-/home/builder/crdroid}/vendor/lineage/config/version.mk"
MAJOR="$(sed -n 's/^PRODUCT_VERSION_MAJOR *= *//p' "$VER_MK")"
MINOR="$(sed -n 's/^PRODUCT_VERSION_MINOR *= *//p' "$VER_MK")"
CR_VERSION="$(sed -n 's/^CR_VERSION *:= *//p' "$VER_MK")"
DEVICE="${LINEAGE_BUILD:-CN7c}"
DEVICE="${DEVICE%%-*}"
DEST="${DEST:-$OUT/crDroidAndroid-${MAJOR}.${MINOR}-$(date +%Y%m%d)-${DEVICE}-v${CR_VERSION}-flashable.zip}"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

mkdir -p "$STAGE/META-INF/com/google/android"
cp "$ROOT/flashable/update-binary" "$STAGE/META-INF/com/google/android/update-binary"
cp "$ROOT/flashable/updater-script" "$STAGE/META-INF/com/google/android/updater-script"
chmod 755 "$STAGE/META-INF/com/google/android/update-binary"

ln -f "$OUT/boot.img" "$STAGE/boot.img"
ln -f "$OUT/init_boot.patched.img" "$STAGE/init_boot.img"
for img in system system_ext product vendor odm vendor_dlkm odm_dlkm system_dlkm; do
  ln -f "$OUT/${img}.img" "$STAGE/${img}.img"
done

# Top vbmeta keeps the stock image; only the flags byte is set (verity+verification off).
# Chained vbmeta_system/vendor stay stock. An empty generated vbmeta sticks on the Tecno logo.
python3 - "$STOCK" "$STAGE" << 'PY'
import shutil, sys
stock, stage = sys.argv[1], sys.argv[2]
data = bytearray(open(f"{stock}/vbmeta.img", "rb").read())
if data[:4] != b"AVB0":
    raise SystemExit("stock vbmeta is not AVB0")
data[123] |= 0x03
open(f"{stage}/vbmeta.img", "wb").write(data)
for name in ("vbmeta_system.img", "vbmeta_vendor.img"):
    shutil.copy(f"{stock}/{name}", f"{stage}/{name}")
PY

rm -f "$DEST"
( cd "$STAGE" && zip -0 -r "$DEST" META-INF \
  boot.img init_boot.img vbmeta.img vbmeta_system.img vbmeta_vendor.img \
  system.img system_ext.img product.img vendor.img odm.img \
  vendor_dlkm.img odm_dlkm.img system_dlkm.img )
ls -lh "$DEST"
echo PACK_OK
