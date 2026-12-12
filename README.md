# TECNO CN7c

Device tree bersama untuk TECNO Camon 50 Pro 5G (CN7c, MediaTek MT6878).
Branch ini tidak mengikat satu custom ROM.

## Branch

| Branch | Isi |
| --- | --- |
| `common` | Hardware, partisi, overlay layar, fstab, prebuilt. Dipakai ulang oleh ROM lain. |
| `crdroid-16` | `common` plus makefile, overlay, dan GApps khusus crDroid. |
| `master` | Pohon recovery lama. Bukan untuk build ROM. |

ROM baru dimulai dari `common`, lalu branch sendiri. Contoh: `git checkout common -b lineage-23`.

## Build AOSP

```bash
source build/envsetup.sh
lunch aosp_CN7c-bp4a-user
```

## Blob di luar git

GitHub menolak file di atas 100 MB. Taruh manual di `prebuilt/images/`:

- `vendor.img`
- `odm.img`
- `prebuilt/camera/TranssionCamera.apk` (kamera stok, di atas 100 MB)

## Perangkat

- Layar 1208x2644, cutout punch-hole 28 dp, backlight sysfs maksimal 5119.
- Refresh rate sampai 144 Hz.
- USB default `mtp,adb`.
- `ro.lib_gui.frame_event_history_size=128` menghindari deadlock `BLASTBufferQueue` di libgui Android 16.
- Zip dari `package_flashable.sh` tidak menulis `vendor_boot`.
- Kamera stok `com.transsion.camera` plus `ImagingAiEngine` masuk `system_ext`. Asset yang APK pakai ada di `odm/etc/asset/camera`. `libpanorama.so` dan `libwideselfie.so` ada di `prebuilt/camera/lib/arm64-v8a/` dan disisipkan ke APK lewat `prebuilt/camera/pack-libs.sh`.
