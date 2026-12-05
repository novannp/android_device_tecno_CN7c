# Build OrangeFox 16.0 for CN7c

This guide assumes a Linux build host (native Ubuntu or WSL2 Ubuntu 22.04).
The original build environment used WSL distro `twrp`, user `builder`, with the
source at `~/fox_16.0`.

## 1. Requirements

- Ubuntu 22.04 x86_64 (native or WSL2).
- 16 GB RAM minimum; 32 GB recommended. Use `-j4` or `-j8` if the build is
  killed for running out of memory.
- 250 GB free disk for a full OrangeFox 16.0 sync + build.
- `git`, `repo`, `python3`, `lz4`, `cpio`, `zip`, `unzip`, `openjdk-17-jdk`,
  `build-essential`, `bc`, `bison`, `flex`, `libssl-dev`, `libncurses-dev`.
- Android platform tools (`adb`, `fastboot`) on the host for flashing.

## 2. Sync OrangeFox 16.0

Use the official OrangeFox manifest and the `fox_16.0` branch:

```bash
mkdir -p ~/fox_16.0
cd ~/fox_16.0
repo init -u https://gitlab.com/OrangeFox/Manifest.git -b fox_16.0
repo sync -j$(nproc)
```

The exact manifest URL/branch can change; check
<https://wiki.orangefox.tech/dev/building> if the sync fails.

## 3. Add the device tree

```bash
mkdir -p ~/fox_16.0/device/tecno
git clone <this-repo> ~/fox_16.0/device/tecno/CN7c
```

The tree expects these optional local files (not committed):

```text
device/tecno/CN7c/prebuilt/stock/vendor_boot.img   # stock 16.3.0.160SP03
device/tecno/CN7c/prebuilt/modules/touch/*.ko      # FocalTech, only for touch tests
```

See `prebuilt/stock/README.md` and `prebuilt/modules/touch/README.md`.

## 4. Configure and build

```bash
cd ~/fox_16.0
source build/envsetup.sh
lunch twrp_CN7c-bp2a-eng
mka vendorbootimage -j$(nproc)
```

- Lunch target: `twrp_CN7c-bp2a-eng` (Android 16 release branch).
- Build target: `vendorbootimage`, **not** `recovery`.
- Output: `out/target/product/CN7c/vendor_boot.img`.
- The image must be exactly **67,108,864 bytes**.

Check:

```bash
stat -c '%s' out/target/product/CN7c/vendor_boot.img
```

If the build stops early:

```bash
# low RAM
mka vendorbootimage -j4

# show the failing command
mka vendorbootimage -j1 2>&1 | tee build.log
```

## 5. Important tree rules

- `FOX_*` and `OF_*` variables belong in `vendorsetup.sh` or the environment,
  **never** in `.mk` files.
- Do not set `FOX_VERSION`; OrangeFox 16.0 uses
  `FOX_MAINTAINER_PATCH_VERSION`.
- `FOX_DRASTIC_SIZE_REDUCTION` is intentionally disabled: UPX-packed
  `recovery` fails on this device with `PROT_EXEC|PROT_WRITE failed`.
- `FOX_REFERENCE_VENDOR_BOOT_IMAGE` is commented out by default. The overlay
  builder (`tools/build_overlay_lz4.py`) is the tested path for keeping the
  stock platform ramdisk and DTB. If you want a full-Fox reference image, set
  it to `prebuilt/stock/vendor_boot.img` and rebuild, but expect the current
  full-Fox image to hang at the TECNO logo.
- `TW_LOAD_VENDOR_MODULES` loads the stock `prebuilt/modules.load.recovery`
  list only. Do **not** add Goodix `gt9895.ko` / `gt9896s.ko`: CN7c uses
  FocalTech FT3683G and those modules do not match the DT node.
- Loading `adaptive-ts.ko` during early recovery init is known to hang. See
  `docs/TOUCH_STATUS.md`.

## 6. Build output and next step

```text
out/target/product/CN7c/vendor_boot.img
out/target/product/CN7c/OrangeFox-*.zip
```

The zip contains `vendor_ramdisk_recovery.cpio`; do not flash the zip to this
device. Flash the full `vendor_boot.img` to `vendor_boot_b`, or use the overlay
builder. See `docs/FLASHING.md`.

## 7. Why the full image may hang

The full OrangeFox ramdisk replaces the stock `init` and starts the Fox
recovery binary before the display/DRM stack is ready. On CN7c this stops at
the TECNO logo. The tested workaround is the overlay builder: keep the stock
platform ramdisk, stock init/rc/sepolicy, and only replace the GUI binary and
Fox libraries. See `docs/OVERLAY.md`.
