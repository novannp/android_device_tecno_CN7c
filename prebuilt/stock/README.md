# Stock vendor_boot.img

Put the stock `vendor_boot.img` here:

```text
prebuilt/stock/vendor_boot.img
```

It is **not committed** (64 MiB, proprietary). The overlay builder uses it as
the source of the byte-identical stock platform ramdisk and DTB.

## Required stock image

| | |
|---|---|
| Firmware | `CN7c-16.3.0.160SP03(OP005PF001M1)` |
| File | `vendor_boot.img` from the SP Flash/firmware package |
| Size | `67,108,864` bytes |
| MD5 | `8916404acc2e4634d0ef290b700f8866` |

Typical source in the original workspace:

```text
C:\CN7c\firmware\SPFlash_CN7c-16.3.0.160SP03_OP005PF001M1\vendor_boot.img
C:\CN7c\UNTUK_TEKNISI\vendor_boot_STOCK_16.3.0.160SP03.img
```

Verify before using:

```bash
stat -c '%s' prebuilt/stock/vendor_boot.img
md5sum prebuilt/stock/vendor_boot.img
```

## BCB files

The stock recovery BCB files are only 1088 bytes. `tools/prebuilt/` includes
`bcb_bootloader.bin` (clears a stuck recovery and boots fastboot once). Keep a
`bcb_recovery.bin` (forces one recovery boot) from the original workspace or
generate it from the stock firmware.

Never commit the full stock `vendor_boot.img` to a public repository.
