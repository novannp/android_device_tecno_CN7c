#!/bin/bash
# Stock APK has extractNativeLibs=false, so added libs must be stored and 16K-aligned.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
ZIPALIGN="${ZIPALIGN:-/home/builder/crdroid/out/host/linux-x86/bin/zipalign}"
APK="$ROOT/TranssionCamera.apk"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
cp "$APK" "$STAGE/cam.apk"
mkdir -p "$STAGE/lib/arm64-v8a"
cp "$ROOT/lib/arm64-v8a/libpanorama.so" "$ROOT/lib/arm64-v8a/libwideselfie.so" "$STAGE/lib/arm64-v8a/"
zip -d "$STAGE/cam.apk" \
  lib/arm64-v8a/libpanorama.so \
  lib/arm64-v8a/libwideselfie.so >/dev/null 2>&1 || true
( cd "$STAGE" && zip -0 -X cam.apk lib/arm64-v8a/libpanorama.so lib/arm64-v8a/libwideselfie.so )
"$ZIPALIGN" -p -f 16 "$STAGE/cam.apk" "$STAGE/aligned.apk"
"$ZIPALIGN" -c -p 16 "$STAGE/aligned.apk"
cp "$STAGE/aligned.apk" "$APK"
echo PACK_OK
