# OrangeFox Device Tree — TECNO CAMON 50 Pro 5G (CN7c)

Device tree and tooling for **OrangeFox Recovery 16.0** on the
**TECNO CAMON 50 Pro 5G / CAMON 50 Ultra 5G**, codename **CN7c**
(MediaTek MT6878, Android 16, GKI 6.1).

> **Status: work in progress.**
> The last known-good recovery is the **overlay29** image (OrangeFox UI + ADB).
> A full OrangeFox `vendor_boot` build currently stops at the TECNO logo, and
> touch is not working yet. Use OrangeFox **HW GUI Control** as a workaround:
> Volume +/− to navigate, Power to select, hold Volume+ and Volume− together
> for 3 seconds to toggle it.

## Active version: OrangeFox 16.0

This repo targets **OrangeFox 16.0** (`fox_16.0`), lunch target
`twrp_CN7c-bp2a-eng`. The `12.1` images mentioned in the archived notes were
earlier experiments and are **not** the current target.

| | |
|---|---|
| Device | TECNO CAMON 50 Pro 5G / Ultra 5G (`TECNO-CN7c`, `CN7c-OP-M1`) |
| SoC | MediaTek MT6878 (Dimensity 7300/7400), arm64 only |
| Firmware | `CN7c-16.3.0.160SP03(OP005PF001M1)` |
| Android | 16 / API 36 / GKI `6.1.157-android14-11` |
| Recovery | **No `recovery` partition.** Recovery is the type-2 fragment in `vendor_boot` header v4 |
| Slots | A/B, Virtual A/B, dynamic partitions, FBEv2 + metadata encryption |
| Touch | FocalTech **FT3683G** (`focaltech_fts`), not Goodix |
| Display | 1208 × 2644, panel `vtdr6126a_*_cn7c` |

## Repository layout

```text
.
├── Android.mk / AndroidProducts.mk / device.mk
├── BoardConfig.mk                 # MT6878, vendor_boot v4, OrangeFox 16.0 flags
├── twrp_CN7c.mk                   # lunch product: twrp_CN7c
├── vendorsetup.sh                 # FOX_* variables (never put them in .mk)
├── recovery.fstab
├── prebuilt/
│   ├── kernel                     # stock GKI kernel used by vendor_boot
│   ├── dtb/mt6878.dtb
│   ├── modules.load.recovery      # stock display/DRM/module list
│   ├── stock/                     # put stock vendor_boot.img here (not committed)
│   └── modules/touch/             # put FocalTech .ko files here (not committed)
├── twrp/recovery/root/            # files injected into the recovery ramdisk
├── tools/
│   ├── build_overlay_lz4.py       # stock platform + Fox GUI overlay builder
│   ├── diag_recovery.sh           # diagnostic collector
│   ├── avb_fix.sh                 # AVB hash footer (algorithm NONE)
│   ├── extract_lp_partition.py    # extract logical partitions from super.img
│   ├── unpack_vendor_boot.py
│   └── prebuilt/                  # small shims used by the overlay builder
└── docs/
    ├── BUILD.md
    ├── FLASHING.md
    ├── OVERLAY.md
    ├── TOUCH_STATUS.md
    ├── KNOWN_ISSUES.md
    ├── UNLOCK.md
    └── archive/                   # original 2026-12-05 notes (historical)
```

## Quick build (OrangeFox 16.0)

Clone this repo into the device tree path of an OrangeFox 16.0 source tree:

```bash
mkdir -p ~/fox_16.0/device/tecno
git clone <this-repo> ~/fox_16.0/device/tecno/CN7c
cd ~/fox_16.0
source build/envsetup.sh
lunch twrp_CN7c-bp2a-eng
mka vendorbootimage -j$(nproc)
```

Output:

```text
out/target/product/CN7c/vendor_boot.img   # must be exactly 67108864 bytes
```

`FOX_*` variables belong in `vendorsetup.sh`, not in `.mk` files. Do **not**
set `FOX_VERSION`; use `FOX_MAINTAINER_PATCH_VERSION` instead. See
[`docs/BUILD.md`](docs/BUILD.md) for the full setup and requirements.

## Known-good overlay (recommended path)

The full Fox `vendor_boot` currently hangs at the TECNO logo. The working
recovery is built by keeping the **stock platform ramdisk + stock recovery
init/rc/sepolicy** and overlaying the Fox GUI:

```bash
cp /path/to/stock/vendor_boot.img prebuilt/stock/vendor_boot.img
CN7C_FOX_VENDOR_BOOT=/path/to/fox_16.0/out/target/product/CN7c/vendor_boot.img \
CN7C_DIAG=1 \
python3 tools/build_overlay_lz4.py
```

Output: `out/OrangeFox-CN7c-vendor_boot-overlay.img` (67,108,864 bytes).
See [`docs/OVERLAY.md`](docs/OVERLAY.md) for all environment variables and
the touch-module staging options.

## Flash safely

This device has **no recovery partition**. Never flash `recovery`, never use
`fastboot boot`, and never use `vendor_boot:recovery`.

```bash
fastboot getvar current-slot
fastboot flash vendor_boot_b <image>
fastboot reboot recovery
```

Keep the other slot stock as a fallback. If recovery hangs at the TECNO logo:

1. Unplug USB.
2. Hold **Power 15–20 seconds** until the screen goes off.
3. Hold **Power + Volume Down** until fastboot appears.
4. Plug USB and restore the stock `vendor_boot` (see
   [`docs/FLASHING.md`](docs/FLASHING.md)).

Stock `vendor_boot` for `16.3.0.160SP03`:
MD5 `8916404acc2e4634d0ef290b700f8866`.

## Touch status

CN7c uses **FocalTech FT3683G**, not Goodix. The real modules live in
`odm_dlkm`:

- `focaltech_ft3683g.ko`
- `adaptive-ts.ko` (dependency/wrapper)

Loading `adaptive-ts.ko` during early recovery init is known to hang the
device (tested in overlay30 and overlay31). The Goodix `gt9895.ko` /
`gt9896s.ko` modules do not match the DT node and are not loaded by this tree.

Read [`docs/TOUCH_STATUS.md`](docs/TOUCH_STATUS.md) before adding touch
modules. The safe workaround today is HW GUI Control.

## What is not in this repo

- Stock `vendor_boot.img` (64 MiB) — put it in `prebuilt/stock/`.
- FocalTech touch modules — extract from stock `odm_dlkm` into
  `prebuilt/modules/touch/`.
- `super.img`, firmware packages, backups, and built images — keep them out
  of Git (see `.gitignore`).
- Proprietary TEE/KeyMint/Trustonic blobs are included only as required
  recovery runtime files. See [`NOTICE`](NOTICE).

## Documentation

- [`docs/BUILD.md`](docs/BUILD.md) — build OrangeFox 16.0 from scratch.
- [`docs/FLASHING.md`](docs/FLASHING.md) — slots, BCB, rollback, forbidden commands.
- [`docs/OVERLAY.md`](docs/OVERLAY.md) — the working overlay approach.
- [`docs/TOUCH_STATUS.md`](docs/TOUCH_STATUS.md) — FocalTech investigation and workaround.
- [`docs/KNOWN_ISSUES.md`](docs/KNOWN_ISSUES.md) — current limitations.
- [`docs/UNLOCK.md`](docs/UNLOCK.md) — bootloader unlock notes.
- [`docs/archive/`](docs/archive/) — original 2026-12-05 status/flashing notes.

## Credits

- OrangeFox Recovery Project and TeamWin Recovery Project.
- The `infinix-x6870-recovery` tree (MT6878 / vendor_boot-as-recovery) as a
  reference recipe.
- FocalTech/Transsion stock kernel modules and firmware.
