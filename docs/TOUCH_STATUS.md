# Touch status — FocalTech FT3683G

## 1. Hardware

CN7c does **not** use Goodix. The DTBO has a `touch@0` node with:

```text
compatible = "focaltech,fts"
spi-max-frequency = <0xe4e1c0>
focaltech,display-coords = <0x00 0x00 0x4b7f 0xa53f>
iovdd-gpio  = 0xbd
irq-gpio    = 0x07
reset-gpio  = 0x06
```

The real driver lives in the stock **`odm_dlkm`** partition:

| Module | Size | Role |
|---|---:|---|
| `focaltech_ft3683g.ko` | 531,880 B | FocalTech FT3683G driver |
| `adaptive-ts.ko` | 345,440 B | Transsion adaptive touch wrapper / dependency |

`focaltech_ft3683g.ko` imports these symbols from `adaptive-ts.ko`:

```text
register_ts_controller
unregister_ts_controller
tran_thp_device_init
tran_thp_device_exit
tran_ts_trace_touchscreen_report
```

`adaptive-ts.ko` in turn depends on modules already present in the stock
`modules.load.recovery` list:

```text
tnek.ko
transsion_tranlog.ko
opsMediator.ko
mtk_disp_notify.ko
```

## 2. What was tested

| Image | Modules loaded before GUI | Result |
|---|---|---|
| overlay29 | none (stock display/DRM only) | **Works**: OrangeFox UI + ADB. `/dev/input/event0/1/2` only (gpio-keys, pmic-keys, kpd). No touch. |
| overlay30 | `adaptive-ts.ko` + `focaltech_ft3683g.ko` | **Hangs**, USB does not enumerate (`Unknown USB Device (Device Descriptor Request Failed)`). |
| overlay31 | `adaptive-ts.ko` only | **Hangs** the same way. |

Conclusion: **`adaptive-ts.ko` is the prime suspect.** Loading it during early
recovery init is enough to hang the device, even without the FocalTech driver.
The Goodix `gt9895.ko` / `gt9896s.ko` modules are unrelated; they do not match
the `focaltech,fts` node and never create a touch input device on CN7c.

The current `BoardConfig.mk` therefore loads only the stock
`prebuilt/modules.load.recovery` list. It does **not** load Goodix or FocalTech
modules.

## 3. Current workaround: HW GUI Control

Until touch works, use OrangeFox's hardware GUI control:

- **Volume + / Volume −**: move selection.
- **Power**: select.
- **Hold Volume+ and Volume− together for 3 seconds**: toggle HW GUI Control.

This is the same workaround documented at
<https://wiki.orangefox.tech/guides/recovery_no_touch>.

## 4. Next experiments (not yet proven)

Do not flash overlay30 or overlay31 again. The next tests should avoid loading
`adaptive-ts.ko` before the GUI is up.

1. **Bundle but do not load** `adaptive-ts.ko`:

   ```bash
   CN7C_LOAD_TOUCH=1 \
   CN7C_TOUCH_BUNDLE=adaptive-ts.ko \
   CN7C_TOUCH_LOAD= \
   python3 tools/build_overlay_lz4.py
   ```

   This only copies the module into the ramdisk. It can then be loaded later
   from a delayed service or a manual shell if ADB is available.

2. **Delayed load after GUI** with logging. Add a service that waits until
   `/tmp/recovery.log` shows the GUI is up, then runs:

   ```sh
   insmod /vendor/lib/modules/adaptive-ts.ko
   insmod /vendor/lib/modules/focaltech_ft3683g.ko
   ```

   Capture `dmesg` before and after. If the kernel hangs, the last lines in
   the log identify the failing probe.

3. **Stub `adaptive-ts` symbols** and load only `focaltech_ft3683g.ko`.
   This requires matching the kernel's `modversions` CRCs, so it is not a
   simple `EXPORT_SYMBOL` stub. Parse the `__versions` section of
   `focaltech_ft3683g.ko` first.

4. **Binary-patch `focaltech_ft3683g.ko`** to remove or no-op the calls into
   `adaptive-ts`, then provide a minimal stub module. This is the most
   invasive option and should only be attempted after the delayed-load test.

5. **Build a generic FocalTech driver** from the kernel source. The current
   OrangeFox kernel tree is prebuilt-only (no `drivers/input/touchscreen`
   source), so this requires a matching MT6878/GKI source tree.

## 5. How to obtain the modules

From the stock firmware's `super.img`, extract the `odm_dlkm` logical
partition, mount/extract the EROFS image, and copy:

```text
lib/modules/focaltech_ft3683g.ko
lib/modules/adaptive-ts.ko
```

Place them in `prebuilt/modules/touch/` (not committed). See
`prebuilt/modules/touch/README.md` and `tools/extract_lp_partition.py`.

## 6. Important warnings

- The module vermagic must match the running kernel:
  `6.1.157-android14-11-g96f885be21ae SMP preempt mod_unload modversions aarch64`.
- Do not load `adaptive-ts.ko` from `init.recovery.mt6878.rc` or from the
  early `recwrap` path. That is exactly what hung overlay30/31.
- Keep overlay29 or the stock `vendor_boot` available for rollback.
