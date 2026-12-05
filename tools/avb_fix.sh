#!/bin/bash
# Rebuild the AVB hash footer of a modified CN7c vendor_boot.img.
# The stock footer uses algorithm NONE (hash only), so anyone can regenerate it.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IN=${1:-"$SCRIPT_DIR/../out/OrangeFox-CN7c-vendor_boot.img"}
OUT=${2:-"$SCRIPT_DIR/../out/OrangeFox-CN7c-vendor_boot-avb.img"}
AVB=${AVBTOOL:-"$HOME/fox_16.0/external/avb/avbtool.py"}
if [ ! -f "$AVB" ]; then
    echo "avbtool not found: $AVB" >&2
    echo "Set AVBTOOL=/path/to/avbtool.py" >&2
    exit 1
fi
PART=67108864
SALT=195961dc7e50ea8122d83462191f3ffe5e9bd4b5a6c575d471fe68480beb85ad
FP='transsion/tssi/tssi:14/UP1A.231005.007/301600037:user/release-keys'
WORK=/tmp/vb_avb_fix.img

python3 - "$IN" "$WORK" <<'EOF'
import struct, sys
src, dst = sys.argv[1], sys.argv[2]
d = open(src, 'rb').read()
f = d[-64:]
if f[:4] == b'AVBf':
    orig = struct.unpack_from('>Q', f, 12)[0]
    print(f'stripping old footer: content size {orig} (0x{orig:x})')
    d = d[:orig]
open(dst, 'wb').write(d)
EOF

# add_hash_footer modifies --image in place; --output only saves the vbmeta blob
python3 "$AVB" add_hash_footer \
  --image "$WORK" \
  --partition_name vendor_boot \
  --partition_size "$PART" \
  --salt "$SALT" \
  --algorithm NONE \
  --hash_algorithm sha256 \
  --prop "com.android.build.vendor_boot.fingerprint:$FP" \
  --output /tmp/vb_avb_fix_vbmeta.img

cp "$WORK" "$OUT"
python3 "$AVB" info_image --image "$OUT" | head -20
ls -l "$OUT"
sha256sum "$OUT"
