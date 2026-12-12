# TECNO CN7c (Camon 50 Pro 5G)

Device tree crDroid / Android 16 untuk TECNO CN7c, SoC MediaTek MT6878.
Maintainer: Vanz.

Branch `crdroid-16` adalah pohon ROM ini. Branch `master` adalah pohon recovery lama dan tidak dipakai untuk build ini.

## Build

```bash
cd ~/crdroid
source build/envsetup.sh
lunch lineage_CN7c-bp4a-user
m bacon
```

GApps ikut lewat `WITH_GAPPS=true`. Sumbernya MindTheGapps cabang `baklava`, di-clone terpisah ke `vendor/gapps`:

```bash
git clone --depth 1 -b baklava https://github.com/MindTheGapps/vendor_gapps.git vendor/gapps
```

Zip flashable:

```bash
./package_flashable.sh
```

Zip itu tidak menulis `vendor_boot`. Recovery yang dipakai tetap OrangeFox overlay 127.

## Blob yang tidak ada di git

GitHub menolak file di atas 100 MB. Dua image ini harus diletakkan manual di `prebuilt/images/` sebelum build:

- `vendor.img`
- `odm.img`

`boot.img`, `vendor_boot.img`, `kernel`, dan image `*_dlkm` sudah ada di repo.

## Yang sudah diatur di tree

- Cutout punch-hole 28 dp, supaya status bar dan Quick Settings tidak tertutup kotak hitam.
- Menu refresh rate (peak, min, smooth display) dan peak default 144 Hz.
- USB default `mtp,adb`.
- `ro.lib_gui.frame_event_history_size=128` untuk menghindari deadlock `BLASTBufferQueue` saat boot animation.
- `ro.crdroid.maintainer=Vanz`.

Perbaikan `libgui` (`BLASTBufferQueue::initialize`) dan prioritas notifikasi USB ada di pohon framework, bukan di repo ini.
