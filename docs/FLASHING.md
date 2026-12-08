# Flashing and rollback — CN7c

## 1. Read this first

CN7c has **no `recovery` partition**. Recovery lives in the type-2 fragment of
`vendor_boot` (header v4). The kernel comes from the `boot` partition.

**Forbidden commands:**

```text
fastboot flash recovery ...
fastboot boot <file>.img
fastboot flash vendor_boot:recovery <file>
fastboot flash vendor_boot_b OrangeFox-*.zip
```

Do not flash PBRP or a recovery image for another device. Do not flash
`preloader`, `lk`, or `tee`.

## 2. Check the device and slot

```bash
fastboot devices
fastboot getvar current-slot
```

The original device usually boots slot `b`. Flash only the slot you are
testing and keep the other slot stock.

## 3. Flash a recovery image

The image must be **67,108,864 bytes** (64 MiB). Check before flashing:

```bash
# Linux/macOS
stat -c '%s' OrangeFox-CN7c-vendor_boot-overlay.img

# Windows PowerShell
(Get-Item .\OrangeFox-CN7c-vendor_boot-overlay.img).Length
```

Flash:

```bash
fastboot flash vendor_boot_b OrangeFox-CN7c-vendor_boot-overlay.img
fastboot reboot recovery
```

If `fastboot reboot recovery` returns to Android, use the BCB method below.

## 4. Enter recovery without buttons

From a booted Android with USB debugging:

```bash
adb devices
adb reboot recovery
```

This writes `boot-recovery` to the `misc` partition (BCB). It is the preferred
method when Android is healthy.

## 5. BCB files

Both files are only 1088 bytes and contain a text command for `misc`:

| File | Content | Use |
|---|---|---|
| `bcb_recovery.bin` | `boot-recovery` | Force the next boot into recovery |
| `bcb_bootloader.bin` | `bootonce-bootloader` | Ignored by CN7c LK; do not rely on it |
| `misc_zero1088.bin` | zeroed | Clear a stuck recovery BCB (next boot: Android) |

Tested LK behaviour (2026-12-08):

| misc BCB | plain reboot / hold Power lands in |
|---|---|
| `boot-recovery` | recovery (honoured) |
| `bootonce-bootloader` | Android (**ignored**) |
| zeroed | Android |

`fastboot reboot recovery` itself writes `boot-recovery` to misc, and
TWRP/OrangeFox only clears it after its GUI is up (`twrp.cpp`,
`Clear_Bootloader_Message`). A recovery that crashes earlier loops forever,
and with no Volume key combo, neither adb nor fastboot comes up. The only way
out is a BROM-level tool (heapbait). Clear misc with a zeroed BCB, not
`bcb_bootloader.bin`:

```bash
fastboot flash misc tools/prebuilt/misc_zero1088.bin
fastboot reboot
```

`CN7C_BCB_GUARD=1` adds a service that zeroes misc during the first two
minutes of recovery, so holding Power reaches Android. It only protects once
`on init` runs. The stock-init + Fox-ramdisk image
(`tools/build_pure_fox.py`) crashed before that and boot-looped; do not flash
it again without a fix.

`tools/prebuilt/bcb_bootloader.bin` is included. A matching
`bcb_recovery.bin` can be generated from the stock firmware or extracted from
the original workspace.

## 6. Rollback to stock

Stock `vendor_boot` for `CN7c-16.3.0.160SP03(OP005PF001M1)`:

- Size: `67,108,864` bytes
- MD5: `8916404acc2e4634d0ef290b700f8866`

```bash
fastboot flash misc bcb_bootloader.bin
fastboot flash vendor_boot_b stock/vendor_boot.img
fastboot reboot
```

If you are unsure which slot is active, write both:

```bash
fastboot flash vendor_boot_a stock/vendor_boot.img
fastboot flash vendor_boot_b stock/vendor_boot.img
```

## 7. If fastboot or ADB is missing

1. Unplug USB.
2. Hold **Power 15–20 seconds** until the screen goes off.
3. Hold **Power + Volume Down** and plug USB.
4. Wait for `fastboot devices`.
5. If fastboot still does not appear, hold **Volume Down** and plug USB to
   enter preloader/BROM mode. Do not flash anything until the device is
   visible.

In Windows Device Manager:

- `Android Bootloader Interface` = fastboot, good.
- `MediaTek USB Port` / `PreLoader` = BROM, not fastboot.
- `VID_3277&PID_0036` is usually a laptop webcam, not the phone.

## 8. After recovery boots

Take logs before installing anything:

```bash
adb devices
adb pull /tmp/diag.txt diag.txt
adb pull /tmp/recovery.log recovery.log
```

`adb shell` may fail with `Could not set SELinux context for subprocess` on
this device, even on stock recovery. `adb pull`, `adb push`, and `adb reboot`
still work. The diagnostic service writes `/tmp/diag.txt` without needing
`adb shell`.
