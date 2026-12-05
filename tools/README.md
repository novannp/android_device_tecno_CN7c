# tools/

Helper scripts for CN7c `vendor_boot` recovery work.

| Script | Purpose |
|---|---|
| `build_overlay_lz4.py` | Build stock platform + stock recovery + Fox GUI overlay |
| `diag_recovery.sh` | Diagnostic collector injected by `CN7C_DIAG=1` |
| `avb_fix.sh` | Rebuild the AVB hash footer (algorithm NONE, stock salt) |
| `extract_lp_partition.py` | Extract a logical partition from a sparse `super.img` |
| `unpack_vendor_boot.py` | Unpack a `vendor_boot` header v4 image |
| `prebuilt/` | Small shims and BCB file used by the builder |

## Dependencies

- Python 3.8+
- `lz4` (CLI)
- `mkbootimg.py` from the OrangeFox source tree
- `avbtool.py` from the OrangeFox source tree
- `adb` / `fastboot` on the host for testing

The builder defaults to the original build paths, but every path can be
overridden with an environment variable:

```bash
export CN7C_MKBOOTIMG=~/fox_16.0/system/tools/mkbootimg/mkbootimg.py
export AVBTOOL=~/fox_16.0/external/avb/avbtool.py
```

## Build the overlay

```bash
cp /path/to/stock/vendor_boot.img prebuilt/stock/vendor_boot.img
CN7C_FOX_VENDOR_BOOT=/path/to/fox_16.0/out/target/product/CN7c/vendor_boot.img \
CN7C_DIAG=1 \
python3 tools/build_overlay_lz4.py
```

Output:

```text
out/OrangeFox-CN7c-vendor_boot-overlay.img
```

## Build with FocalTech modules (controlled test)

Bundle only, do not load early:

```bash
CN7C_LOAD_TOUCH=1 \
CN7C_TOUCH_BUNDLE=adaptive-ts.ko \
CN7C_TOUCH_LOAD= \
CN7C_DIAG=1 \
python3 tools/build_overlay_lz4.py
```

Load early (known to hang — do not flash casually):

```bash
CN7C_LOAD_TOUCH=1 \
CN7C_TOUCH_LOAD=adaptive-ts.ko,focaltech_ft3683g.ko \
CN7C_DIAG=1 \
python3 tools/build_overlay_lz4.py
```

See `docs/OVERLAY.md` and `docs/TOUCH_STATUS.md`.

## Extract a logical partition

```bash
python3 tools/extract_lp_partition.py super.img odm_dlkm odm_dlkm.img
```

## Unpack a vendor_boot image

```bash
python3 tools/unpack_vendor_boot.py vendor_boot.img unpacked
```

## AVB footer

`avb_fix.sh` strips an old footer and adds a new hash footer using the stock
CN7c salt and fingerprint:

```bash
AVBTOOL=~/fox_16.0/external/avb/avbtool.py \
bash tools/avb_fix.sh input.img output.img
```
