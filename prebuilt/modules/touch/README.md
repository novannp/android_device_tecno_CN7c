# FocalTech touch modules

CN7c uses a **FocalTech FT3683G** touch controller, not Goodix. The real
modules are in the stock **`odm_dlkm`** partition:

```text
lib/modules/focaltech_ft3683g.ko
lib/modules/adaptive-ts.ko
```

Put them here (not committed):

```text
prebuilt/modules/touch/focaltech_ft3683g.ko
prebuilt/modules/touch/adaptive-ts.ko
```

## Extract from stock

The `odm_dlkm` partition is a logical partition inside `super.img`. Use the
helper:

```bash
python3 tools/extract_lp_partition.py /path/to/super.img odm_dlkm odm_dlkm.img
```

Then mount/extract the EROFS image (on Linux):

```bash
mkdir -p /tmp/odm_dlkm
sudo mount -o loop,ro odm_dlkm.img /tmp/odm_dlkm
cp /tmp/odm_dlkm/lib/modules/focaltech_ft3683g.ko .
cp /tmp/odm_dlkm/lib/modules/adaptive-ts.ko .
sudo umount /tmp/odm_dlkm
```

If `mount` is not available, use an EROFS extractor such as `fsck.erofs
--extract` or `erofsfuse`.

## Warning

Loading `adaptive-ts.ko` during early recovery init is known to hang CN7c.
Overlay30 (both modules) and overlay31 (`adaptive-ts.ko` only) both failed
with no ADB/fastboot. Do not load it from `init.recovery.mt6878.rc` or from
the early `recwrap` path.

Read `docs/TOUCH_STATUS.md` before testing. The current workaround is HW GUI
Control (Volume +/− and Power).
