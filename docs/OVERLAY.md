# Overlay recovery — the working path

## 1. Why an overlay?

A full OrangeFox `vendor_boot` replaces the stock `init` and starts the Fox
recovery binary early. On CN7c that currently stops at the TECNO logo. The
overlay keeps the parts that bring up the display and USB:

```text
fragment 0  stock platform ramdisk (LZ4, byte-identical)
fragment 1  stock recovery ramdisk + Fox GUI (LZ4)
            - stock init, rc, prop.default, sepolicy
            - stock display/DRM modules from modules.load.recovery
            - system/bin/recovery replaced with the Fox binary
            - Fox-only libraries, twres theme, optional touch modules
```

This is the path that produced the known-good **overlay29** image (OrangeFox
UI + ADB).

## 2. Inputs

| Input | Default | Notes |
|---|---|---|
| Stock `vendor_boot.img` | `prebuilt/stock/vendor_boot.img` | 64 MiB, stock `16.3.0.160SP03` |
| Fox `vendor_boot.img` | `out/vendor_boot.img` | output of `mka vendorbootimage` |
| `mkbootimg.py` | `~/fox_16.0/system/tools/mkbootimg/mkbootimg.py` | override with `CN7C_MKBOOTIMG` |
| `avbtool.py` | `~/fox_16.0/external/avb/avbtool.py` | override with `AVBTOOL` |
| `lz4` | from `PATH` | required by the builder |

Put the stock image here:

```bash
mkdir -p prebuilt/stock
cp /path/to/stock/vendor_boot.img prebuilt/stock/vendor_boot.img
```

## 3. Build the overlay

```bash
CN7C_FOX_VENDOR_BOOT=/path/to/fox_16.0/out/target/product/CN7c/vendor_boot.img \
CN7C_DIAG=1 \
python3 tools/build_overlay_lz4.py
```

Output:

```text
out/OrangeFox-CN7c-vendor_boot-overlay.img
```

The builder verifies:

- output is exactly `67,108,864` bytes;
- the stock platform fragment is byte-identical;
- the DTB is byte-identical;
- the recovery fragment is LZ4 and fits the budget;
- `system/bin/recovery` is the Fox ELF;
- Fox init/linker are **not** in the overlay;
- the stock rc does not force-start recovery;
- the optional diagnostic service is present.

## 4. Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `CN7C_STOCK_VENDOR_BOOT` | `prebuilt/stock/vendor_boot.img` | stock input |
| `CN7C_FOX_VENDOR_BOOT` | `out/vendor_boot.img` | Fox input |
| `CN7C_OUT_VENDOR_BOOT` | `out/OrangeFox-CN7c-vendor_boot-overlay.img` | output |
| `CN7C_DIAG` | `0` | add `diag` service and `diag.sh`; also enables early ADB by default |
| `CN7C_EARLY_ADB` | `1` when `CN7C_DIAG=1`, else `0` | force adbd/USB up from stock init |
| `CN7C_LOAD_TOUCH` | `0` | bundle/load FocalTech modules |
| `CN7C_TOUCH_BUNDLE` | both modules | comma-separated modules to copy |
| `CN7C_TOUCH_LOAD` | both modules | comma-separated modules to `insmod` before GUI |
| `CN7C_TOUCH_DELAY` | `0` | seconds after recovery starts before `insmod`; `>0` enables the delayed test path and early ADB |
| `CN7C_TOUCH_PRE_SLEEP` | `10` | extra pause after the pre-load snapshot, before `insmod` |
| `CN7C_TOUCH_KO_DIR` | `prebuilt/modules/touch` | where the `.ko` files live |
| `CN7C_LOAD_GT9895` | `0` | load Goodix (not used on CN7c) |
| `CN7C_BINDER_RECO` | `0` | patch the Fox libbinder Parcel header SYST to RECO (stock recovery header) |
| `CN7C_HIDL_NULLFIX` | `0` | `getAllHalInstanceNames()` returns empty instead of crashing without hwservicemanager |
| `CN7C_FOX_SM` | `0` | run the Fox servicemanager, KeyMint/gatekeeper/boot HAL on the Fox libbinder (stock SM lacks `getService2`, so keystore2 saw no KeyMint) |
| `CN7C_BCB_GUARD` | `0` | zero the misc BCB during the first 2 min (hard reset reaches Android, see FLASHING.md) |
| `CN7C_FOX_RECOVERY_BIN` | unset | use a rebuilt Fox `recovery` binary (`patches/bootable_recovery`) |
| `CN7C_LOGSINK` | unset | path to `cn7c_logsink`: owns `/dev/socket/logdw`, vold/TWRP logs in `/tmp/logd.txt` |
| `CN7C_CRASH_SHIM` | unset | path to `libcrashdump.so`: crash dumps `/tmp/crashdump.txt`, HAL logs `/tmp/ks_log.txt` |
| `CN7C_MKBOOTIMG` | Fox source path | `mkbootimg.py` |
| `CN7C_AVB_FIX` | `tools/avb_fix.sh` | AVB footer script |
| `CN7C_BCB_BOOTLOADER` | `tools/prebuilt/bcb_bootloader.bin` | recovery-failure BCB |

Known-good full recipe: `tools/build_overlay_release.sh` (decrypt, MTP, touch,
50 backup entries from `twrp.flags`, BCB guard).

## 5. Diagnostics

`CN7C_DIAG=1` adds:

- `/diag` (copy of the stock mksh, runs in the `recovery` domain);
- `/diag.sh` (the diagnostic collector);
- `/recwrap.sh` (starts the Fox recovery binary and captures its log);
- a `diag` init service and a `recwrap` init service.

After boot:

```bash
adb pull /tmp/diag.txt diag.txt
adb pull /tmp/recwrap.txt recwrap.txt
adb pull /tmp/recovery.log recovery.log
```

`adb shell` may fail with a SELinux subprocess error even on stock recovery.
`adb pull` still works. The diagnostic service writes the file without needing
a shell.

## 6. Touch staging

The overlay builder supports staging FocalTech modules. **Do not load
`adaptive-ts.ko` early** — overlay30/31 hung that way.

Copy the modules:

```bash
mkdir -p prebuilt/modules/touch
cp focaltech_ft3683g.ko adaptive-ts.ko prebuilt/modules/touch/
```

Bundle only (no early load):

```bash
CN7C_LOAD_TOUCH=1 \
CN7C_TOUCH_BUNDLE=adaptive-ts.ko \
CN7C_TOUCH_LOAD= \
CN7C_DIAG=1 \
python3 tools/build_overlay_lz4.py
```

Load both early (known to hang — only for controlled experiments):

```bash
CN7C_LOAD_TOUCH=1 \
CN7C_TOUCH_LOAD=adaptive-ts.ko,focaltech_ft3683g.ko \
CN7C_DIAG=1 \
python3 tools/build_overlay_lz4.py
```

See `docs/TOUCH_STATUS.md` for the full investigation.

## 7. Flash and verify

```bash
fastboot getvar current-slot
fastboot flash vendor_boot_b out/OrangeFox-CN7c-vendor_boot-overlay.img
fastboot reboot recovery
```

If it hangs, follow `docs/FLASHING.md` to restore stock. Do not flash
overlay30 or overlay31.

## 8. Notes on the Fox libraries

The Fox recovery binary needs its own C++ libraries (`libc++`, `libbase`,
etc.). The builder keeps those private under `/diaglib` and points only the
recovery process at them, so `adbd` and other platform binaries keep the stock
libraries. It also uses a patched `libcutils` and a small `libashmem_fix.so`
shim for the legacy ashmem symbols. These files are in `tools/prebuilt/`.
