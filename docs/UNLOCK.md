# Unlock bootloader TECNO CN7c (mandiri)

**Unlock MENGHAPUS SEMUA DATA.** Backup sudah ada di `Documents\DroidVault Backups\TECNO CN7c_2026-11-26_0039`.
Jalankan perintah di PowerShell / Terminal (adb & fastboot sudah ada di PATH).

## 0. Syarat
- OEM unlocking = ON (Developer options) ✅ sudah
- USB debugging = ON
- Baterai > 50%, kabel langsung ke laptop

## 1. Pasang driver fastboot (sekali saja)
HP di mode fastboot terdeteksi sebagai "Android" (kuning, kode 28) karena driver Google tidak mengenal ID MediaTek `0E8D:201C`.

1. `adb reboot bootloader` → HP masuk layar fastboot
2. Device Manager (`devmgmt.msc`) → klik kanan **Android** → **Update driver**
3. **Browse my computer** → **Let me pick…** → **Show All Devices** → Next
4. **Have Disk…** → Browse →
   `C:\Users\VanzBro\AppData\Local\Android\Sdk\extras\google\usb_driver\android_winusb.inf` → OK
5. Pilih **Android Bootloader Interface** → Next → **Yes** pada peringatan

> HP reboot sendiri kalau lama tidak ada perintah. Tidak apa-apa: ulangi `adb reboot bootloader`, lanjutkan dari langkah yang tertinggal.

## 2. Cek koneksi
```
fastboot devices
```
Harus muncul: `<serial>    fastboot`
```
fastboot getvar unlocked
fastboot getvar current-slot
```
Harus: `unlocked: no` dan `current-slot: b` (atau a)

## 3. Unlock
```
fastboot flashing unlock
```
- Layar HP menampilkan peringatan unlock → **baca petunjuk di layar**
  (umumnya **Volume Up = setuju**, Volume Down = batal) → tekan sesuai petunjuk
- Jika perintah ditolak (`unknown command`/`not allowed`), coba: `fastboot oem unlock`
  — lalu berhenti & tanya dulu kalau keduanya gagal, jangan coba perintah lain

Cek hasil:
```
fastboot getvar unlocked      → unlocked: yes
fastboot reboot
```

## 4. Setelah unlock
- Boot pertama: muncul peringatan **"Orange State / device is unlocked"** (normal setiap boot) → tunggu / tekan Power
- HP ter-reset: setup awal, **jangan restore apa pun dulu**
- Aktifkan lagi Developer options (ketuk Build number 7x) + **USB debugging**, izinkan PC ini
- Jalankan **`C:\CN7c\twrp\ambil_stock_image.bat`** → simpan stock `vendor_boot/boot/init_boot/dtbo` (a & b)
  — wajib sebelum flash recovery apa pun

## JANGAN
- `fastboot flashing lock` / `oem lock` selama ada image non-stock → hardbrick
- flash `preloader`, `lk`, `tee`
- `fastboot erase` / `format` partisi apa pun selain yang diminta
