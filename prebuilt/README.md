# prebuilt/

Files required by the CN7c device tree and the overlay builder.

| Path | Committed | Purpose |
|---|---|---|
| `kernel` | yes | Stock GKI kernel used by the `vendor_boot` image |
| `dtb/mt6878.dtb` | yes | Stock MT6878 DTB |
| `modules.load.recovery` | yes | Stock display/DRM/module load list |
| `stock/vendor_boot.img` | **no** | Stock 64 MiB `vendor_boot` input for the overlay builder |
| `modules/touch/*.ko` | **no** | FocalTech FT3683G modules, extracted from stock `odm_dlkm` |

The stock `vendor_boot.img` and the FocalTech modules are intentionally not
committed. See `stock/README.md` and `modules/touch/README.md`.

The kernel and DTB are from the stock `CN7c-16.3.0.160SP03(OP005PF001M1)`
firmware. Keep the firmware package and a stock `vendor_boot.img` backup
outside Git.
