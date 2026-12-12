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

Zip flashable. Namanya sama dengan keluaran `bacon`, di `out/target/product/CN7c/`:

```bash
./package_flashable.sh
```

Contoh: `crDroidAndroid-16.0-20261212-CN7c-v12.14.zip`. Tanggal dan `v12.14` ikut `vendor/lineage/config/version.mk`.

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

## Clear FRP (lockscreen minta PIN/akun Google lama setelah format data)

Gejala: setelah format data, SetupWizard minta PIN lama ("PIN salah" walau benar) atau akun Google yang pernah tersinkron, dan sign-in gagal "unknown error". Log menunjukkan `CONFIRM_FRP_CREDENTIAL` / `Creating FRP LSKF intent`.

Penyebab: flag FRP disimpan di partisi `frp` (di CN7c: `/dev/block/by-name/frp` -> `sdc6`, 1 MB), bukan di userdata. Format data tidak membersihkannya — memang begitu desain anti-theft-nya.

Cara clear (bootloader unlocked, adb root — bisa dari ROM yang sedang boot atau dari recovery):

```bash
adb shell "dd if=/dev/zero of=/dev/block/by-name/frp bs=4096; sync"
adb reboot
```

`dd` akan lapor `write error: No space left on device` di akhir — itu normal, artinya seluruh partisi sudah tertimpa nol. Setelah reboot, SetupWizard tidak minta kredensial lama lagi.

Catatan: ini hanya untuk perangkat sendiri dengan bootloader unlocked. Jangan sentuh partisi `nvram`/`preloader`.

## Menandatangani ulang APK sistem setelah dipatch

`zipalign`/`pack-libs.sh` menghapus signing block v2/v3. APK sistem (`framework-res.apk`, `Settings.apk`, `TranssionCamera.apk`) harus di-sign ulang dengan platform key atau PackageManager menolak scan-nya ("No APK Signature Scheme v2 signature") dan sistem bisa bootloop:

```bash
zipalign -f -p 4 in.apk aligned.apk
apksigner sign --key build/make/target/product/security/platform.pk8 \
  --cert build/make/target/product/security/platform.x509.pem \
  --out out.apk aligned.apk
```

`apksigner`/`zipalign` yang cocok ada di `out/host/linux-x86/bin` setelah build (butuh `java` dari `prebuilts/jdk/jdk21/linux-x86/bin` di PATH). Hasilnya v3-only, sama seperti APK sistem bawaan.

## Status bar & cutout

Nilai cutout di `overlay/frameworks/base/core/res/res/values/config.xml` diukur langsung dari panel (punch hole center x=604 y=80 px, diameter 60 px pada panel 1208x2644):

```
M 0,16.67 A 10,10 0 1,0 0,36.67 A 10,10 0 1,0 0,16.67 Z @dp
```

Cara ukur ulang kalau perlu: tampilkan pola garis berlabel per 5/20 px di area lubang (lihat `zip-stage/genpattern.ps1` menghasilkan PNG 1208x2644), catat garis y tepi atas/bawah lubang, center=(atas+bawah)/2, radius=(bawah-atas)/2, konversi ke dp dengan density 3.0.

Padding status bar (start 22dp, top 12dp, end 2dp) ada di `overlay/frameworks/base/packages/SystemUI/res/values/dimens.xml` — setara extra padding +18/+12/-2 di atas bawaan crDroid. Extra padding di crDroid Settings boleh dibiarkan nol.
