# Known issues and TODO

This tree is a work in progress. The items below are real limitations, not
guarantees that a full build will boot.

## 1. Full OrangeFox vendor_boot hangs at the TECNO logo

The 16.0 full-Fox image (BGRA build, stock display modules) still stops at the
TECNO logo. Android boots fine because only the recovery fragment is used in
recovery mode. The tested workaround is the overlay path in
`docs/OVERLAY.md`, which keeps the stock platform ramdisk, stock init/rc/
sepolicy, and only overlays the Fox GUI.

Do not flash a full-Fox `vendor_boot` and assume it works; keep stock
`vendor_boot` ready for rollback.

## 2. Touch is not working

CN7c uses FocalTech FT3683G. Loading `adaptive-ts.ko` during early recovery
init hangs the device (overlay30 and overlay31). The current tree loads no
touch module; use HW GUI Control.

See `docs/TOUCH_STATUS.md` for the full investigation and next experiments.

## 3. `twrp.flags` is still X6870-era

`twrp/recovery/root/system/etc/twrp.flags` applies `slotselect` to partitions
that the stock CN7c fstab does not suffix, including:

```text
/logo
/init_boot
/vendor_boot
/dtbo
/vbmeta
```

The stock fstab uses `slotselect` on `/boot`, `/vbmeta_system`,
`/vbmeta_vendor`, and logical `system*` partitions. Review this before using
the tree for daily backups/flashing. The current overlay29 image works, so do
not change it blindly; compare against the stock `recovery.fstab` first.

## 4. `recovery.fstab` `/data` flags

The CN7c stock `/data` entry includes `fsverity`; the tree's
`recovery.fstab` may not. Add it if data mounting or verification behaves
unexpectedly.

## 5. `init.recovery.mt6878.rc` does not run `mtk_plpath_utils`

The stock rc runs `mtk_plpath_utils` on boot to create preloader/LK symlinks
(`pl_a/pl_b`, `bootloader1/2`). The Fox rc does not. This does not explain the
logo hang, but it can affect partition mapping. Add the exec only after
testing.

## 6. `adb shell` fails in recovery

`adb shell` / `adb exec-out` can abort with:

```text
Could not set SELinux context for subprocess
libc: Fatal signal 6 (SIGABRT) ... (adbd)
```

This happens on stock recovery too. `adb pull`, `adb push`, `adb reboot`, and
`adb devices` still work. Use the `diag` service (`CN7C_DIAG=1`) to collect
logs without a shell.

## 7. Proprietary blobs

The recovery runtime contains Trustonic TEE/KeyMint/Gatekeeper binaries and
libraries extracted from the stock firmware. They are included only because
recovery needs them. They are not covered by the repository's original
scripts. See `NOTICE`.

## 8. Do not use the 12.1 archive images as the current target

`docs/archive/` contains the original 2026-12-05 notes. The active target is
OrangeFox **16.0**. The `*-12.1*.img` names are historical experiments and
must not be mixed with the 16.0 tree.

## 9. Ramdisk size limit (boot-loops Android too)

LK loads every `vendor_boot` ramdisk fragment plus the `init_boot` ramdisk
into its `mb_ramdisk` reservation, in Android *and* recovery mode. Going past
~64 MiB total boot-loops at the TECNO logo with no adb, even for a plain
`fastboot reboot`:

| image | vendor + init_boot ramdisk | result |
|---|---|---|
| overlay106 / release | 65.94 MB | boots |
| overlay107–109 | 67.15 MB | boot-loop |
| pure.img | 68.32 MB | boot-loop |
| overlay110 | 63.78 MB | boots, fastbootd works |

`build_overlay_lz4.py` now drops recovery-fragment files that are identical
to the platform fragment and fails the build above 64 MiB − 512 KiB.

## 10. fastbootd

Stock fastbootd's libbinder needs `ashmem_create_region`, which the renamed
stock libcutils no longer exports, so it exited 1 at link time. The overlay
runs the Fox fastbootd through a wrapper (`LD_PRELOAD=libashmem_fix.so`,
extra libs in `/fbdlib`) and starts the stock health HAL only then. Keep
fastbootd-only libs out of `/diaglib`: the Fox GUI uses that path too.
