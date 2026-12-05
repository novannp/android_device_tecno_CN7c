# LANGKAH EKSEKUSI — CN7c OrangeFox (vendor_boot) (arsip)

> **Arsip dari workspace asli (2026-12-05).** Repo ini aktif memakai **OrangeFox 16.0**.
> Path `C:\CN7c\...` dan nama image `*-12.1*.img` adalah konteks historis.
> Untuk repo ini, mulai dari `README.md`, `docs/BUILD.md`, dan `docs/FLASHING.md`.

Panduan ini menggantikan STATUS untuk urusan "apa yang harus saya jalankan".
Setiap perintah punya label **DI MANA**. Jangan lompat urutan.

---

## 0. Peta tempat (baca sekali)

| Label | Tempat | Cara buka | Dipakai untuk |
|---|---|---|---|
| **WIN** | Windows CMD / PowerShell | `Win+R` → ketik `cmd` → Enter, lalu `cd /d C:\CN7c` | fastboot, adb, flash, ambil log |
| **WSL** | Ubuntu `twrp` | `wsl -d twrp` | build & repack image |
| **HP** | tombol fisik HP | — | paksa mati / masuk fastboot |

`fastboot` dan `adb` sudah ada di PATH:
`C:\Users\VanzBro\AppData\Local\Android\Sdk\platform-tools`.
Jangan pakai `adb.exe` dari folder scrcpy.

**3 aturan keras:**
1. Flash hanya partisi `vendor_boot_b`, file harus **67.108.864 byte**.
2. Jangan `fastboot boot`, jangan `fastboot flash recovery`, jangan `vendor_boot:recovery`.
3. Kalau layar berhenti di logo TECNO: jangan flash ulang berkali-kali → ke §2.

**Kenapa tidak perlu dump `boot_b` / `vendor_boot_b` dulu:**
Semua image Fox hanya mengganti *fragment recovery* di `vendor_boot`. Fragment
*platform* + kernel `boot_b` tetap stock, dan Android terbukti menyala dengan
kombinasi itu. Artinya pasangan kernel+modul sudah terbukti kompatibel. Dump
`vendor_boot_b` sekarang juga sudah tidak ada gunanya karena isinya sudah Fox.
Jadi langsung ke kontrol stock dan uji overlay.

---

## 1. Cek kondisi sekarang (WIN, 1 menit)

```text
cd /d C:\CN7c
fastboot devices
```

- **muncul serial** → HP di fastboot. Lanjut §2 (kalau layar logo) atau §3 (kalau mau kontrol stock).
- **kosong** → ke §5.

Kalau HP sedang menyala Android:

```text
adb devices
adb shell getprop sys.boot_completed
```

- hasil `1` → Android sehat. Langsung ke §3.

---

## 2. Kalau sekarang masih logo TECNO (HP + WIN, 5 menit)

**HP:**
1. Cabut USB.
2. Tahan **Power 15–20 detik** sampai layar mati.
3. Tahan **Power + Volume Down** sampai masuk fastboot.
4. Colok USB.

**WIN:**

```text
fastboot devices
fastboot getvar current-slot
fastboot flash misc C:\CN7c\UNTUK_TEKNISI\bcb_bootloader.bin
fastboot flash vendor_boot_b C:\CN7c\UNTUK_TEKNISI\vendor_boot_STOCK_16.3.0.160SP03.img
fastboot reboot
```

Tunggu 60–120 detik.
Kalau HP masuk fastboot lagi (normal, efek BCB `bootonce-bootloader`), jalankan
`fastboot reboot` **sekali lagi** sampai Android nyala.

Target: **Android menyala normal.** Kalau 2x masih gagal → §5.

> `bcb_bootloader.bin` = *mereset* BCB.
> `bcb_recovery.bin` = *memaksa* sekali boot ke recovery.

### 2b. Beda `bcb_recovery.bin` vs `bcb_bootloader.bin`

Keduanya **bukan** image recovery. Ukurannya cuma **1088 byte**, isinya teks
perintah untuk partisi `misc`:

| File | Isi teks | Artinya | Pakai kapan |
|---|---|---|---|
| `bcb_recovery.bin` | `boot-recovery` | "reboot berikutnya, masuk recovery" | sesudah flash image recovery, ingin langsung lihat recovery |
| `bcb_bootloader.bin` | `bootonce-bootloader` | "reboot berikutnya, masuk fastboot, lalu hapus perintah" | untuk **keluar** dari loop recovery / kembali normal |

Cara mengingat:

- **Mau masuk recovery** → `bcb_recovery.bin`.
- **Mau keluar dari recovery / balik Android** → `bcb_bootloader.bin`.

Kenapa perlu `bcb_bootloader.bin`: perintah `boot-recovery` baru dihapus oleh
recovery setelah recovery jalan. Kalau recovery **hang di logo**, perintahnya
tidak terhapus, jadi setiap restart akan masuk recovery lagi. `bcb_bootloader.bin`
adalah tombol "bersihkan perintah" itu.

Efek samping `bcb_bootloader.bin`: HP masuk **fastboot sekali**. Setelah itu
jalankan `fastboot reboot` lagi → Android.

`fastboot erase misc` juga menghapus perintah, tapi tidak dipakai di panduan ini
karena `bcb_bootloader.bin` sudah terbukti aman di HP ini.

---

## 3. Kontrol stock — WAJIB (WIN, 5 menit)

Tujuan: membuktikan recovery **stock** + ADB jalan di slot `b`. Ini pembanding
sebelum menyalahkan Fox.

**WIN:**

```text
fastboot flash misc C:\CN7c\UNTUK_TEKNISI\bcb_recovery.bin
fastboot reboot
```

Tunggu 30–60 detik (layar recovery stock TECNO). Lalu:

```text
adb devices
adb get-state
```

Catat hasilnya:

| Hasil | Arti |
|---|---|
| `recovery` | Stock recovery + ADB **OK** → lanjut §4 |
| `device` | ADB OK juga → lanjut §4 |
| kosong | Coba `adb kill-server` lalu `adb devices` sekali lagi |
| `unauthorized` | Coba `adb kill-server`, cabut-colok USB |
| tetap kosong | **ADB hilang bahkan di stock** → akar masalah bukan Fox, lapor hasil ini |
| `SIGABRT / Could not set SELinux context` | ADB terdeteksi tapi shell rusak; catat, lanjut §4 |

Simpan catatan:

```text
mkdir C:\CN7c\logs
notepad C:\CN7c\logs\hasil_kontrol.txt
```

Keluar dari recovery stock: `adb reboot`, atau tahan Power.

---

## 4. Uji overlay2 — tes paling penting (WIN, 10 menit)

Tujuan memisahkan dua kandidat:
**init/rc/sepolicy Fox** vs **binary/lib/minui/DRM Fox**.
overlay2 = init + rc + sepolicy **stock**, binary + lib + theme **Fox**.

**WIN:**

```text
fastboot flash vendor_boot_b C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-overlay2.img
fastboot reboot
```

1. Tunggu Android nyala (maks 3 menit). Cek `adb devices`.
2. Masuk recovery tanpa tombol:
   ```text
   adb reboot recovery
   ```
3. Tunggu 45 detik. Cek layar + `adb devices`.

### Hasil dan artinya

| Yang terjadi | Kesimpulan | Lanjut |
|---|---|---|
| **UI OrangeFox muncul** | Masalahnya di **init/rc/sepolicy Fox**, bukan binary | §4b lalu §6 |
| **Logo, tapi `adb devices` = `recovery`** | ADB hidup (init stock). Masalah di binary/minui/DRM | §4b |
| **Logo, `adb devices` kosong** | Init stock pun tidak menyalakan adbd | flash overlay4 di bawah |

Kalau logo + ADB mati, flash overlay4 (isi: `setenforce 0` + `sys.usb.config adb`
di awal boot):

```text
fastboot flash vendor_boot_b C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-overlay4-permissive.img
fastboot reboot
```

Android harusnya tetap nyala (fragment recovery tidak dipakai Android), lalu
paksa recovery:

```text
adb reboot recovery
```

Kalau Android tidak mau nyala / tidak ada ADB, pakai BCB seperti §3.

### 4b. Ambil log (WIN)

```text
mkdir C:\CN7c\logs
adb pull /tmp/recovery.log C:\CN7c\logs\recovery_overlay.log
```

Kalau file `/tmp/recovery.log` tidak ada / `adb pull` gagal:

```text
adb exec-out dmesg > C:\CN7c\logs\dmesg_overlay.txt
adb exec-out "cat /proc/modules" > C:\CN7c\logs\modules_overlay.txt
adb exec-out "cat /proc/fb" > C:\CN7c\logs\fb_overlay.txt
adb exec-out "ls -l /sys/class/drm /dev/dri /dev/graphics" > C:\CN7c\logs\drm_overlay.txt
adb exec-out getprop > C:\CN7c\logs\getprop_overlay.txt
```

Kalau `adb shell/exec-out` error `SIGABRT`: **berhenti di sini**, jangan flash
varian lain. Laporkan: hasil §3, hasil §4, dan apakah folder `C:\CN7c\logs` berisi file.

### 4c. Setelah flash `overlay4-permissive.img` — urutan tepat

overlay4 = init + rc + sepolicy **stock** + binary/lib/theme **Fox** +
`setenforce 0` + `sys.usb.config adb` di awal boot. Tujuannya: memaksa ADB hidup
walau binary Fox hang, dan mematikan SELinux sebagai variabel.

**Langkah 1 — flash (WIN):**

```text
cd /d C:\CN7c
fastboot flash vendor_boot_b C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-overlay4-permissive.img
```

**Langkah 2 — masuk ke recovery (pilih satu, urut dari yang paling gampang):**

Cara A — coba tanpa `misc` dulu:
```text
fastboot reboot recovery
```

Cara B — kalau Cara A balik ke Android, pakai BCB:
```text
fastboot flash misc C:\CN7c\UNTUK_TEKNISI\bcb_recovery.bin
fastboot reboot
```

Kalau setelah reboot HP langsung masuk recovery, itu normal — lanjut Langkah 3.

**Kalau nanti mau balik ke Android dari kondisi hang:**
```text
fastboot flash misc C:\CN7c\UNTUK_TEKNISI\bcb_bootloader.bin
fastboot reboot
```
Kalau yang muncul fastboot, jalankan `fastboot reboot` sekali lagi.

**Langkah 3 — tunggu 60–90 detik, lalu cek ADB (WIN):**

```text
adb devices
adb get-state
```

- `recovery` atau `device` → lanjut Langkah 4.
- `unauthorized` → `adb kill-server` lalu `adb devices`; overlay4 sudah set
  `ro.adb.secure=0`, jadi seharusnya tidak muncul.
- kosong → tunggu 30 detik lagi, cek `adb devices`. Kalau tetap kosong → lihat
  tabel hasil di bawah (baris "ADB tetap mati").

**Langkah 4 — ambil "paket bukti" (WIN):**

```text
mkdir C:\CN7c\logs\overlay4
adb shell getenforce > C:\CN7c\logs\overlay4\getenforce.txt
adb shell getprop > C:\CN7c\logs\overlay4\getprop.txt
adb shell "cat /proc/modules" > C:\CN7c\logs\overlay4\modules.txt
adb shell "cat /proc/fb" > C:\CN7c\logs\overlay4\fb.txt
adb shell "ls -l /dev/dri /dev/graphics /sys/class/drm" > C:\CN7c\logs\overlay4\drm.txt
adb shell "ls -l /dev/input" > C:\CN7c\logs\overlay4\input.txt
adb shell "ps -A" > C:\CN7c\logs\overlay4\ps.txt
adb shell "pidof recovery" > C:\CN7c\logs\overlay4\pid_recovery.txt
adb shell "for p in $(pidof recovery); do echo PID=$p; cat /proc/$p/wchan; cat /proc/$p/stack; done" > C:\CN7c\logs\overlay4\recovery_wchan.txt
adb shell "cat /tmp/recovery.log" > C:\CN7c\logs\overlay4\recovery.log
adb shell dmesg > C:\CN7c\logs\overlay4\dmesg.txt
adb shell "logcat -d" > C:\CN7c\logs\overlay4\logcat.txt
adb exec-out screencap -p > C:\CN7c\logs\overlay4\screen.png
```

Kalau ada perintah yang error, biarkan; yang penting file lain tetap terkumpul.
`screen.png` boleh kosong/gagal di recovery — tidak masalah.

**Langkah 5 — baca hasilnya:**

| Kondisi | Arti | Tindakan berikut |
|---|---|---|
| **UI OrangeFox muncul** | Dengan init stock + permissive, Fox binary bisa jalan | Jangan install apa pun. Cek sentuh, ambil screenshot, lalu lapor. Berikutnya kita pilih: pertahankan init stock (butuh policy) atau perbaiki init Fox |
| **Logo, tapi `adb get-state` = `recovery`** | ADB hidup; yang gagal hanya tampilan/minui | Buka `recovery.log`, lihat 30 baris terakhir: berhenti sebelum/sesudah `gui_init`? Kirim file `C:\CN7c\logs\overlay4\` |
| **Logo, `pidof recovery` kosong** | Binary Fox mati/crash | Lihat `dmesg.txt` cari `segfault`/`tombstone`; lihat `recovery.log` |
| **Logo, `pidof recovery` ada tapi `wchan` bukan 0** | Binary hang (menunggu event/driver) | Catat isi `wchan`; ini biasanya nunggu DRM/fb atau mount |
| **`getenforce` = `Permissive` tapi UI tetap tidak muncul** | SELinux bukan penyebab | Fokus ke DRM/minui, bukan policy |
| **ADB tetap mati** | `on boot`/adbd tidak tercapai, atau USB controller tidak siap | Cek `dmesg` tidak bisa; rollback §7, lalu coba `overlay3-adb.img` sekali. Kalau sama, hentikan percobaan flash dan lapor |

**Langkah 6 — keluar / rollback:**

- Kalau UI muncul dan ingin ke Android: `adb reboot`.
- Kalau hang: HP → Power 15–20 detik → Power + Volume Down → fastboot, lalu §7.
- **Jangan jadikan overlay4 pemakaian harian**: `setenforce 0` hanya untuk
  diagnosa. Jangan flash zip/backup restore dari sumber tidak dipercaya saat
  permissive.

**Jangan lakukan setelah overlay4:**
- jangan `fastboot boot`, jangan flash `recovery`, jangan `fastboot -w`;
- jangan format data / wipe apa pun sebelum log terkumpul;
- jangan flash varian lain sebelum `adb devices`/layar dicatat.

### 4d. Kalau `adb devices` = `recovery` tapi `adb shell` gagal

Gejalanya:

```text
adbd F ... shell_service.cpp:380] Could not set SELinux context for subprocess
libc: Fatal signal 6 (SIGABRT) ... (adbd)
```

Ini **bukan** kerusakan yang dibuat Fox. Recovery stock CN7c mengalami bug yang
sama: adbd tidak bisa membuat subprocess shell dengan policy stock. Artinya
`adb shell`, `adb exec-out`, dan `adb logcat` **tidak bisa dipakai** di image
berbasis policy stock — termasuk overlay2/overlay4.

Yang **masih bisa**: `adb pull`, `adb push`, `adb reboot`, `adb devices`,
`adb get-state` (layanan file/sync tidak membuat subprocess shell).

Urutan yang benar:

1. Ambil file yang mungkin sudah dibuat TWRP:
   ```text
   adb pull /tmp/recovery.log C:\CN7c\logs\overlay4\recovery_pull.log
   adb pull /tmp C:\CN7c\logs\overlay4\tmp
   adb pull /sys/fs/pstore C:\CN7c\logs\overlay4\pstore
   ```
2. Kalau file tidak ada/kosong, flash **overlay5-diag** (sudah dibuat):
   ```text
   fastboot flash vendor_boot_b C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-overlay5-diag.img
   fastboot reboot recovery
   ```
   overlay5 = overlay4 + perintah permissive yang benar
   (`write /sys/fs/selinux/enforce 0`, bukan `setenforce` yang bukan builtin init)
   + service `diag` yang menulis `/tmp/diag.txt` **tanpa butuh adb shell**.
3. Setelah boot, tunggu 60–90 detik, lalu:
   ```text
   adb pull /tmp/diag.txt C:\CN7c\logs\overlay5\diag.txt
   adb pull /diag.txt C:\CN7c\logs\overlay5\diag_root.txt
   ```
   Kalau `getenforce` sekarang `Permissive`, coba juga `adb shell getprop`.
4. Kirim isi `diag.txt` (atau file-nya). Dari situ kelihatan apakah
   `/dev/dri`, `/proc/fb`, modul display, dan `/tmp/recovery.log` ada.

Catatan: `pidof recovery` kosong pada percobaan tadi **tidak bisa dipercaya**,
karena perintah itu sendiri yang membuat adbd SIGABRT.

---

## 5. Kalau fastboot / ADB tidak terdeteksi (WIN)

1. Ganti kabel USB (harus kabel data), pakai port USB 2.0 di belakang PC.
2. Device Manager lihat:
   - `Android Bootloader Interface` = mode fastboot, bagus.
   - `MediaTek USB Port` / `PreLoader` = mode BROM, bukan fastboot.
   - `VID_3277&PID_0036` = **webcam laptop**, bukan HP.
3. HP mati total: tahan **Volume Down**, colok USB → preloader.
4. Cek dari WSL: `wsl -d twrp -- bash -lc "lsusb"`.
5. Jangan flash apa pun sebelum `fastboot devices` menampilkan serial.

---

## 6. Build OrangeFox 12.1 (WSL, 40–60 menit)

Jalankan **hanya** kalau §4 membuktikan init/rc/sepolicy Fox bermasalah, atau
overlay2/overlay4 sudah dicoba dan tetap gagal.

**WSL:**

```text
wsl -d twrp
cd /mnt/c/CN7c/twrp
sed -i 's/\r$//' build_12.1.sh
bash build_12.1.sh
```

Yang dilakukan skrip: salin tree `cn7c_12.1_tree` → `~/fox_12.1/device/tecno/CN7c`,
`lunch twrp_CN7c-eng`, `mka adbd vendorbootimage`, lalu repack dengan platform +
DTB stock dan AVB `NONE`.

- Log build: `/home/builder/build_12.1.log`
- Output: `C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1.img`

Selesai build, cek dari **WIN**:

```text
powershell -NoProfile -Command "Get-FileHash C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1.img -Algorithm MD5"
powershell -NoProfile -Command "(Get-Item C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1.img).Length"
```

Harus **67108864**. Kalau beda, jangan flash.

Flash (WIN):

```text
fastboot flash vendor_boot_b C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1.img
fastboot reboot
```

Lalu `adb reboot recovery` (atau BCB §3).

### 6b. Perbaikan tree 12.1 yang masih warisan X6870

Kerjakan **setelah** kontrol stock/overlay, sebelum build final. Ini tidak
menjelaskan logo hang, tapi wajib benar sebelum dipakai harian.

| File | Perbaikan |
|---|---|
| `cn7c_12.1_tree\BoardConfig.mk` | tambah `system_dlkm` ke `BOARD_MAIN_PARTITION_LIST` |
| `cn7c_12.1_tree\recovery\root\system\etc\recovery.fstab` | samakan `slotselect` dengan fstab stock; tambah `fsverity` di `/data` |
| `cn7c_12.1_tree\recovery\root\system\etc\twrp.flags` | buang `slotselect` dari partisi yang di stock tanpa suffix; ganti `/usb_otg` hard-code dengan `voldmanaged` xhci |
| `cn7c_12.1_tree\recovery\root\init.recovery.mt6878.rc` | tambah import/exec `mtk_plpath_utils` bila perlu |

Jangan ubah `TARGET_NO_KERNEL`, `BOARD_USES_GENERIC_KERNEL_IMAGE`, atau
`BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE` — sudah benar.

---

## 7. Rollback darurat (kapan saja)

**HP:** cabut USB → Power 15–20 detik → Power + Volume Down → colok USB.

**WIN:**

```text
fastboot flash misc C:\CN7c\UNTUK_TEKNISI\bcb_bootloader.bin
fastboot flash vendor_boot_b C:\CN7c\UNTUK_TEKNISI\vendor_boot_STOCK_16.3.0.160SP03.img
fastboot reboot
```

Kalau ragu slot:

```text
fastboot flash vendor_boot_a C:\CN7c\UNTUK_TEKNISI\vendor_boot_STOCK_16.3.0.160SP03.img
fastboot flash vendor_boot_b C:\CN7c\UNTUK_TEKNISI\vendor_boot_STOCK_16.3.0.160SP03.img
```

Semua file stock itu identik (MD5 `8916404acc2e4634d0ef290b700f8866`):
`UNTUK_TEKNISI\vendor_boot_STOCK_16.3.0.160SP03.img`,
`UNTUK_TEKNISI\1_SPFlash_vendor_boot_b_saja\vendor_boot_b.img`,
`firmware\SPFlash_CN7c-16.3.0.160SP03_OP005PF001M1\vendor_boot.img`.

---

## 8. Larangan (jangan dilakukan)

```text
fastboot flash recovery ...
fastboot boot <file>.img
fastboot flash vendor_boot:recovery <file>
fastboot flash vendor_boot_b C:\CN7c\twrp\out\OrangeFox-R12.0_1-Unofficial-CN7c.zip
```

Jangan juga flash `OrangeFox-R12.0_1-Unofficial-CN7c.img` mentah atau
`~/fox_16.0/out/target/product/CN7c/vendor_boot.img` mentah (platform AOSP kosong).
Jangan flash PBRP-CL6 (itu Camon 30, bukan CN7c).

---

## 9. Copy-paste cepat per lokasi

### WIN — kontrol stock
```text
cd /d C:\CN7c
fastboot devices
fastboot getvar current-slot
fastboot flash misc C:\CN7c\UNTUK_TEKNISI\bcb_recovery.bin
fastboot reboot
adb devices
adb get-state
```

### WIN — uji overlay2
```text
cd /d C:\CN7c
fastboot flash vendor_boot_b C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-overlay2.img
fastboot reboot
adb devices
adb reboot recovery
adb devices
```

### WIN — rollback
```text
cd /d C:\CN7c
fastboot flash misc C:\CN7c\UNTUK_TEKNISI\bcb_bootloader.bin
fastboot flash vendor_boot_b C:\CN7c\UNTUK_TEKNISI\vendor_boot_STOCK_16.3.0.160SP03.img
fastboot reboot
```

### WSL — build 12.1
```text
wsl -d twrp -- bash -lc "cd /mnt/c/CN7c/twrp && sed -i 's/\r$//' build_12.1.sh && bash build_12.1.sh"
```

---

## 10. Checklist

- [ ] §1 fastboot terdeteksi
- [ ] §2/§7 Android stock nyala
- [ ] §3 hasil kontrol stock dicatat di `C:\CN7c\logs\hasil_kontrol.txt`
- [ ] §4 overlay2 diuji, hasil dicatat
- [ ] §4b log diambil (kalau ADB hidup)
- [ ] baru boleh build/flash Fox berikutnya
