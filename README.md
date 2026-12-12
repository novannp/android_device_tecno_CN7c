# TECNO CN7c (Camon 50 Pro 5G)

Device tree crDroid / Android 16 untuk TECNO CN7c, SoC MediaTek MT6878.
Maintainer: Vanz.

## Branch

| Branch | Isi |
| --- | --- |
| `common` | Hardware yang dipakai ulang: BoardConfig, fstab, overlay layar, prebuilt, `aosp_CN7c.mk`. Tidak ada GApps, maintainer, atau overlay Settings. |
| `crdroid-16` | Pohon build crDroid. File hardware yang sama, plus `lineage_CN7c.mk`, GApps, maintainer, dan overlay Settings. |
| `master` | Pohon recovery lama. Bukan untuk build ROM. |

ROM lain dimulai dari `common`:

```bash
git checkout common -b lineage-23
```

History `crdroid-16` terpisah dari `common`. Jangan rebase branch ini.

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
- Kamera stok `com.transsion.camera` dan `ImagingAiEngine` masuk `system_ext`. `TranssionCamera.apk` diletakkan manual di `prebuilt/camera/` dan tidak di-commit. `libpanorama.so` dan `libwideselfie.so` ada di `prebuilt/camera/lib/arm64-v8a/` dan disisipkan ke APK itu lewat `prebuilt/camera/pack-libs.sh`.

Perbaikan `libgui` (`BLASTBufferQueue::initialize`) dan prioritas notifikasi USB ada di pohon framework, bukan di repo ini. Asset kamera yang APK cari ada di `odm/etc/asset/camera` (image `odm` prebuilt).
