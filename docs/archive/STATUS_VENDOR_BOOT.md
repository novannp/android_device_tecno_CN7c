# CN7c OrangeFox — status vendor_boot (arsip)

> **Arsip dari workspace asli (2026-12-05).** Repo ini aktif memakai **OrangeFox 16.0**.
> Bagian 12.1 di bawah adalah eksperimen historis, bukan target repo. Path
> `C:\CN7c\...` dan `~/fox_16.0` hanya konteks mesin build asli; lihat
> `README.md` dan `docs/BUILD.md` untuk versi repo.

> **Bingung mau mulai dari mana? Baca `LANGKAH_EKSEKUSI.md`.** File itu berisi
> urutan perintah siap copy-paste + label tempat eksekusi (Windows / WSL / HP).
> Dokumen ini (STATUS) hanya arsip analisa dan hasil uji.

## 2026-12-05 (malam) — touch driver yang benar: FocalTech FT3683G

**Temuan:** CN7c **bukan** Goodix. DTBO punya node `touch@0` dengan
`compatible = "focaltech,fts"`; driver aslinya ada di **odm_dlkm**:

- `/odm_dlkm/lib/modules/focaltech_ft3683g.ko` (531.880 B)
- `/odm_dlkm/lib/modules/adaptive-ts.ko` (345.440 B, dependency)

`gt9895.ko` / `gt9896s.ko` yang dibawa Fox adalah driver untuk varian lain;
keduanya tidak match dengan node `focaltech,fts`, jadi tidak akan pernah
membuat `/dev/input/event*` di CN7c.

Overlay30 (`OrangeFox-CN7c-vendor_boot-overlay30-touch-focal.img`,
MD5 `455833c39a3341c42dcbe30c7b3f3d4e`) membundel kedua modul FocalTech dan
meng-insmod sebelum GUI. **Hasil uji: HP hang, USB tidak enumerate** (tidak ada
adb/fastboot; Windows melihat `Unknown USB Device (Descriptor Request Failed)`).
Penyebab belum dipastikan — kemungkinan probe FocalTech di recovery (regulator /
SPI / firmware request) atau dependency `adaptive-ts`.

**Overlay29 adalah image terakhir yang terbukti hidup** (UI + ADB recovery).
Untuk sekarang: rollback ke stock dulu, jangan flash overlay30 lagi tanpa
perubahan. Rencana uji aman berikutnya: mount `/odm_dlkm`, load `adaptive-ts`
saja dulu; focaltech dimuat belakangan lewat service delayed + log, supaya
kalau probe hang tidak menghentikan init/adbd.

Update: **2026-12-05, sesi analisa 12.1**. **SELinux bukan penyebab logo.**  
`sepolicy-analyze ... permissive` menunjukkan domain `recovery` (juga `adbd`, `init`,
`logd`, `ueventd`) **permissive** di policy Fox 12.1. Jadi walaupun `/dev/dri/card0`
tidak punya label yang benar, `minuitwrp` **tetap diizinkan** membukanya. Dengan kata
lain `*-12.1-drmfix.img` hanya eksperimen label, **bukan fix**; jangan jadikan target
utama. Stock policy (`stock-recovery/sepolicy`) tidak punya domain permissive; stock
recovery memang enforcing, tetapi stock recovery berjalan.

Yang perlu dibuktikan berikutnya:
- apakah modul display/DRM benar-benar loaded (`/proc/modules`);
- apakah `/sys/class/drm/card0`, `/sys/class/graphics/fb0`, dan `/proc/fb` ada;
- apakah `gr_init()` gagal karena DRM **dan** fbdev tidak tersedia;
- delta X6870 yang masih mencurigakan: `TARGET_ARCH_VARIANT := armv8-a` /
  `TARGET_CPU_VARIANT_RUNTIME := generic` (CN7c: `armv8-2a-dotprod` / `cortex-a55`),
  `TW_INPUT_BLACKLIST := "tran-keys"`, dan modul touch yang dibundel.
- tes cepat `nomods-diag`: lewati loader modul TWRP yang berjalan **sebelum**
  `gui_init()`; kalau UI muncul, penyebabnya ada di tahap copy/modprobe modul,
  bukan SELinux/DRM.
- tes cepat `nodrm-diag`: hapus `/dev/dri` sebelum recovery; kalau UI muncul,
  backend DRM TWRP adalah penyebab, bukan SELinux/modul.
Belum ada bukti salah satu; jangan flash sebagai fix.

Image 12.1 baseline: `OrangeFox-CN7c-vendor_boot-12.1.img` (MD5 `d0d8b39eb26bbb0165481871303d5ffb`, recovery zstd 21.229.845 B).  
Image `OrangeFox-CN7c-vendor_boot-12.1-drmfix.img` (MD5 `8e286e22115d49233d2b596dff71970f`) = eksperimen label `/dev/dri`/`/dev/touch`; **tidak mengubah hasil karena recovery permissive**.  
Catatan: stock recovery juga `adbd shell` SIGABRT (`Could not set SELinux context for subprocess`); masalah terpisah, bukan khusus Fox.

Referensi: `C:\CN7c\twrp\REFERENSI_VENDOR_BOOT.md` + `C:\CN7c\twrp\REFERENSI_GITHUB_VENDOR_BOOT.md`.  
12.1 staging: `C:\CN7c\twrp\cn7c_12.1_tree`; build script `C:\CN7c\twrp\build_12.1.sh`.
Skrip label: `C:\CN7c\twrp\build_121_drmfix.py`; verifikasi: `C:\CN7c\twrp\_verify_drmfix.sh`.

## 0a. Image diagnostic 12.1 (dibuat, belum di-flash)

File: `C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1-diag.img`  
MD5 `0bc14447816a8cc2567201016d46e66a`; SHA256 `42219c5b8d11e6499ec9525f1329ca4554f14d553a324bcb54e13c6da3dfeded`  
67.108.864 B; platform + DTB stock byte-identik; recovery zstd **21.227.255 B**; AVB `Algorithm: NONE`; salt stock.

Isi tambahan: `system/bin/diag.sh` + service `diag` (`init.recovery.mt6878.rc`).
Service ini menulis `/tmp/diag.txt` (fallback `/diag.txt`) berisi `/proc/modules`,
`/sys/class/drm`, `/proc/fb`, `/dev/dri`, `/dev/input`, `/dev/block/by-name`,
`dmesg`, dan `logcat`. Tidak ada perubahan sepolicy/fix.

```text
fastboot flash vendor_boot_b C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1-diag.img
fastboot reboot recovery
# tunggu logo TECNO ±30 detik, lalu dari Windows:
adb pull /tmp/diag.txt C:\CN7c\logs\diag.txt
adb pull /tmp/pre_dri.txt C:\CN7c\logs\pre_dri.txt
adb pull /tmp/pre_modules.txt C:\CN7c\logs\pre_modules.txt
adb pull /tmp/pre_fb.txt C:\CN7c\logs\pre_fb.txt
adb pull /tmp/pre_block.txt C:\CN7c\logs\pre_block.txt
# kalau /tmp tidak ada:
adb pull /diag.txt C:\CN7c\logs\diag.txt
```

Jangan pakai `fastboot boot`; jangan flash `recovery`; rollback stock tetap
`vendor_boot_STOCK_16.3.0.160SP03.img`.

## 0b. Image `nodrm-diag` (uji hipotesis DRM TWRP)

File: `C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1-nodrm-diag.img`  
MD5 `200219c492d83cd10463d9a7acbdcd3a`; SHA256 `8c6e211477c3a3e04d1d6c6f2f7af1eb9fd6ed463537623a7ead3962f2b47440`  
67.108.864 B; platform + DTB stock byte-identik; recovery zstd **21.229.650 B**; AVB `Algorithm: NONE`; salt stock.

Sebelum `recovery` start, `init.recovery.mt6878.rc` menunggu `/dev/dri/card0`
maks 5 detik, mencatat `/dev/dri` + `/dev/graphics`/`/dev/fb0` ke
`/tmp/pre_dri.txt` dan `/tmp/pre_fb.txt`, mencatat `/dev/block/by-name` +
`/dev/block/mapper` ke `/tmp/pre_block.txt`, mencatat `/proc/modules` ke
`/tmp/pre_modules.txt`, membuat symlink `/dev/graphics/fb0` → `/dev/fb0` bila
perlu, lalu **`rm -rf /dev/dri`**. Dengan node DRM hilang, `minuitwrp` harus
jatuh ke backend **fbdev**. Ini menguji apakah hang ada di jalur DRM TWRP, bukan
di SELinux/modul. `diag.sh` tetap menulis `/tmp/diag.txt` (kedua snapshot).

Cara pakai sama seperti 0a; ganti nama file. Kalau UI OrangeFox muncul, berarti
DRM TWRP bermasalah dan fbdev adalah workaround; kalau tetap logo, ambil
`/tmp/diag.txt` + `/tmp/pre_dri.txt` + `/tmp/pre_modules.txt`.

Stock recovery membawa `librecovery_ui.so` yang berisi string `/dev/dri/%s`,
`renderD%d`, `/dev/graphics/fb0`, dan `cannot open fb0`; jadi Android 16 stock
punya backend DRM **dan** fbdev. Ini alasan `nodrm-diag` layak diuji: kalau
`/dev/graphics/fb0` ada, Fox harus bisa memakai fbdev saat `/dev/dri` dihapus.

## 0c. Image `nomods-diag` (uji loader modul TWRP sebelum UI)

File: `C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1-nomods-diag.img`  
MD5 `de55ce3a9b7a13f66c987638037f5881`; SHA256 `0d3acfd8432b726f0c78997feab2f54fd9c292f5df671ac058f73e45563ed256`  
67.108.864 B; platform + DTB stock byte-identik; recovery zstd **21.230.369 B**; AVB `Algorithm: NONE`; salt stock.

Ini kandidat yang **lebih dulu** diuji daripada `nodrm`. Alasannya bukan tampilan:
`twrp.cpp` memanggil `PartitionManager.Process_Fstab()` lebih dahulu, dan
`partitionmanager.cpp` memanggil `KernelModuleLoader::Load_Vendor_Modules()`
**sebelum** `gui_init()`. Di CN7c, `BoardConfig.mk` memasang:

```make
TW_LOAD_VENDOR_BOOT_MODULES := true
TW_LOAD_VENDOR_MODULES := "$(prebuilt/modules.load.recovery) tui-common.ko gt9895.ko gt9896s.ko"
```

Stock init sudah memuat 247 modul dari `/lib/modules/modules.load.recovery`
(display/DRM/panel ikut). TWRP lalu menyalin **semua 253 `.ko`** dari
`/lib/modules` ke `/tmp`, mencoba mount `/vendor` + `/vendor_dlkm`, lalu
modprobe daftar itu. `gt9895.ko`, `gt9896s.ko`, dan `tui-common.ko` **tidak ada
di `/lib/modules` ramdisk** dan tidak ada di `modules.load.recovery` stock; jika
ada, mereka hanya bisa berasal dari `/vendor_dlkm`. Tahap copy/mount/modprobe
ini terjadi sebelum layar digambar, jadi modul atau mount vendor yang macet
bisa membuat recovery berhenti di logo.

`nomods-diag` hanya menambahkan satu baris di `init.recovery.mt6878.rc`:

```text
on init
    setprop twrp.modules.loaded true
```

`Load_Vendor_Modules()` langsung `return true` bila properti ini sudah true,
jadi salinan 32 MB modul + modprobe TWRP dilewati. Display tetap dimuat oleh
init stock. Konsekuensi: **touch kemungkinan belum aktif** (modul touch tidak
dimuat); UI harus tetap muncul. Ini murni uji hipotesis, bukan fix.

Cara pakai sama seperti 0a; ganti nama file. Ambil `/tmp/diag.txt` (di dalamnya
ada `getprop`, `/proc/modules`, DRM/fb, `/tmp/pre_block.txt`, **`/tmp/recovery.log`**
yang menunjukkan tahap terakhir TWRP, serta `wchan`/`stack`/`fd` proses
`recovery`). Kalau UI muncul: penyebab ada di loader modul TWRP; langkah
berikutnya membatasi daftar modul/menunda modul touch, bukan menghapus DRM.
Kalau tetap logo: baca `/tmp/recovery.log`; kalau berhenti sebelum
`Attempting to load modules`, lanjut ke `nodrm-diag`, kalau berhenti sesudahnya
fokus ke modul/mount vendor.

## 0d. Image `forceadb-diag` (akses ADB saat logo)

File: `C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1-forceadb-diag.img`  
MD5 `9673ee0d475115fbeb21779e370dd41e`; SHA256 `16119687e7eed8462164613096919a23c9d6096803dd9a6f3d42db89d4b2a4ad`  
67.108.864 B; platform + DTB stock byte-identik; recovery zstd **21.232.198 B**; AVB `Algorithm: NONE`; salt stock.

Hasil uji 2026-12-05: `nomods-diag` **tetap logo dan ADB tidak terdeteksi**;
`nodrm-diag` juga **tetap logo dan ADB tidak terdeteksi**; `forceadb-diag` juga
**tetap logo dan ADB tidak terdeteksi**. Karena tanpa ADB tidak ada log, image
ini menambah service `forceadb`:

```text
service forceadb /system/bin/sh -c "sleep 15; setprop sys.usb.config none; sleep 1; setprop service.adb.root 1; setprop sys.usb.config adb"
```

Service berjalan 15 detik setelah boot, me-reset lalu menyalakan ulang USB/adbd
**tanpa bergantung pada `/system/bin/recovery`**. Module loader dan DRM TWRP
tidak diubah. Kalau ADB muncul, langsung ambil `/tmp/diag.txt`; kalau tetap
tidak muncul, periksa slot aktif dan uji stock recovery sebagai kontrol.

```text
C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1-forceadb-diag.img
```

## 0e. Audit device tree 12.1 (2026-12-05)

Bug nyata yang ditemukan, belum semuanya fix:

- `recovery.fstab` dan `twrp.flags` masih berlabel **X6870**, bukan CN7c.
  `twrp.flags` memasang `slotselect` pada `/logo`, `/modem`, `/init_boot`,
  `/vendor_boot`, `/dtbo`, `/vbmeta`; fstab stock CN7c hanya memakai
  `slotselect` pada `/boot`, `/vbmeta_system`, `/vbmeta_vendor` (dan logical
  `system*`). Ini bisa membuat TWRP memetakan partisi ke node `_a/_b` yang
  salah.
- `BOARD_MAIN_PARTITION_LIST` tidak memuat `system_dlkm`, padahal
  `recovery.fstab` CN7c memuat `system_dlkm` dan stock `super` memilikinya.
- `twrp.flags` `/usb_otg` masih hard-code `/dev/block/sdd1` + `sde1`; stock
  memakai `voldmanaged` xhci.
- `recovery.fstab` `/data` belum memuat flag stock `fsverity`.
- `init.recovery.mt6878.rc` Fox tidak menjalankan stock
  `mtk_plpath_utils` dan tidak meng-import `init.recovery.project.rc`
  (file import itu memang tidak ada).
- `TW_LOAD_VENDOR_MODULES` menyertakan `gt9895.ko`, `gt9896s.ko`,
  `tui-common.ko` yang tidak ada di ramdisk `/lib/modules`.

Catatan penting: **tidak satu pun di atas menjelaskan ADB yang tidak muncul
sama sekali**. `adbd` dijalankan oleh init, bukan oleh TWRP/gui; `recovery.fstab`
baru diproses setelah init. Jadi no-ADB tetap harus diisolasi dengan cek slot
dan stock recovery sebelum build berikutnya.

Delta init yang ditemukan: rc stock `init.recovery.mt6878.rc` meng-import
`/init.recovery.project.rc` (file itu tidak ada di fragment mana pun) dan
`on boot exec ... /system/bin/mtk_plpath_utils`. Fox rc menghilangkan exec itu.
`mtk_plpath_utils` hanya membuat symlink preloader/lk (`pl_a/pl_b`,
`bootloader1/2`), **bukan display**, jadi bukan kandidat utama; bisa ditambahkan
nanti untuk pemetaan partisi.

Ringkas hasil build:
- Binary Fox baru: `BGRA_8888`, `TW_NO_SCREEN_BLANK`, `TW_FRAMERATE=60`, `TW_LOAD_VENDOR_BOOT_MODULES=true`.
- `system/bin/recovery` memuat daftar modul stock (`mtk_disp_notify.ko`, `gt9895.ko`, `opsMediator.ko`, dll).
- Repack: platform + DTB stock **byte-identik**, recovery fragment **zstd 23.341.997 B** (budget 36.827.136 B), AVB `Algorithm: NONE`, total **67.108.864 B**.

| | |
|---|---|
| HP | TECNO CAMON 50 Pro 5G, `TECNO-CN7c` / `CN7c-OP-M1` |
| SoC | MediaTek MT6878 (Dimensity 7300/7400), arm64 only |
| Firmware | `CN7c-16.3.0.160SP03(OP005PF001M1)` |
| Android | 16 / API 36 / GKI `6.1.157-android14-11` |
| Serial fastboot | `<redacted>` |
| USB fastboot | MediaTek `0E8D:201C` |
| Slot yang dipakai | biasanya `b` (`fastboot getvar current-slot`) |
| WSL | distro `twrp`, user `builder`, `C:\CN7c` = `/mnt/c/CN7c` |
| Source Fox | `~/fox_16.0` (branch 16.0), lunch `twrp_CN7c-bp2a-eng` |
| Tree | `/home/builder/fox_16.0/device/tecno/CN7c` |
| Unlock | `C:\CN7c\twrp\PANDUAN_UNLOCK.md` |
| Build dari nol | `C:\CN7c\twrp\PANDUAN_ORANGEFOX.md` |

Saudara SoC (resep yang ditiru): [hiddenruins/infinix-x6870-recovery](https://github.com/hiddenruins/infinix-x6870-recovery) — Infinix Note 50s, MT6878, Android 16, `vendor_boot-as-recovery`, OrangeFox **12.1**.

---

## 0. Image uji BGRA (2026-12-05) — siap flash

File: `C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-bgra.img`  
MD5: `7471805cb9e03ab07a934a2646d19112`  
Ukuran: `67.108.864 B`

Isi: Fox 16.0 hasil rebuild dengan `BGRA_8888`, `TW_NO_SCREEN_BLANK`, `TW_FRAMERATE=60`, dan `TW_LOAD_VENDOR_BOOT_MODULES=true` (daftar 247 modul stock + `gt9895.ko gt9896s.ko tui-common.ko`). Platform + DTB stock byte-identik; fragment recovery zstd 23.341.997 B; AVB `Algorithm: NONE`.

Flash ke slot aktif (cek dulu, biasanya `b`):

```text
fastboot getvar current-slot
fastboot flash vendor_boot_b C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-bgra.img
fastboot reboot
```

Tunggu 30–60 detik. Kalau muncul Android, jalankan:

```text
adb reboot recovery
```

Kalau ingin memaksa masuk recovery tanpa menunggu Android (atau Android tidak muncul):

```text
fastboot flash misc C:\CN7c\UNTUK_TEKNISI\bcb_recovery.bin
fastboot reboot
```

Catatan: `bcb_bootloader.bin` berisi `bootonce-bootloader` — itu untuk **mereset** BCB, bukan memaksa recovery. `bcb_recovery.bin` berisi `boot-recovery`.

Kalau UI OrangeFox muncul, **jangan install apa pun dulu**. Ambil log:

```text
adb devices
adb shell cat /tmp/recovery.log > C:\CN7c\twrp\out\recovery_bgra.log
adb shell dmesg > C:\CN7c\twrp\out\dmesg_bgra.log
```

Kalau masih logo TECNO: cabut USB, tahan Power 15–20 detik, lalu Power + Volume Down ke fastboot, dan rollback §1.

**Jangan** `fastboot flash recovery`, `fastboot boot`, atau `fastboot flash vendor_boot:recovery`.

---

## 1. Rollback kalau stuck logo

Tombol, **bukan** reboot biasa. Logo TECNO + BCB recovery = restart ikut recovery.

1. Cabut USB.
2. Tahan **Power 15–20 detik** sampai layar mati.
3. Tahan **Power + Volume Down** sampai fastboot.
4. Colok USB, `fastboot devices` harus muncul serial.

```text
fastboot flash misc C:\CN7c\UNTUK_TEKNISI\bcb_bootloader.bin
fastboot flash vendor_boot_b C:\CN7c\UNTUK_TEKNISI\vendor_boot_STOCK_16.3.0.160SP03.img
fastboot reboot
```

`bcb_bootloader.bin` = `bootonce-bootloader`, jadi ini **mereset** BCB (bukan memaksa recovery). Setelah `fastboot reboot`, HP bisa masuk fastboot sekali; jalankan `fastboot reboot` lagi untuk masuk Android. Untuk memaksa recovery, pakai `bcb_recovery.bin`.

Kalau ragu slot, tulis keduanya:

```text
fastboot flash vendor_boot_a C:\CN7c\UNTUK_TEKNISI\vendor_boot_STOCK_16.3.0.160SP03.img
fastboot flash vendor_boot_b C:\CN7c\UNTUK_TEKNISI\vendor_boot_STOCK_16.3.0.160SP03.img
```

Stock yang sama (MD5 `8916404acc2e4634d0ef290b700f8866`):

`C:\CN7c\firmware\SPFlash_CN7c-16.3.0.160SP03_OP005PF001M1\vendor_boot.img`

SP Flash Tool (hanya `vendor_boot_b`): `C:\CN7c\UNTUK_TEKNISI\1_SPFlash_vendor_boot_b_saja\`

Kalau fastboot 2–3 kali gagal: HP mati, tahan **Volume Down**, colok USB (preloader). Jangan flash sebelum device kelihatan.

VID_3277&PID_0036 di Device Manager = webcam laptop, **bukan** HP.

---

## 2. Layout boot (wajib dipahami)

CN7c **tidak punya** partisi `recovery`. Recovery hidup di `vendor_boot` header **v4**, fragment type 2.

```
boot.img          kernel GKI (dipakai Android dan recovery)
vendor_boot.img   64 MiB = 67108864 B
  fragment 0  type=1 platform   LZ4  29943637 B   781 file, 248 .ko
  fragment 1  type=2 recovery   LZ4   3917606 B   135 file (overlay)
  dtb                         328212 B
  AVB hash footer             Algorithm NONE
```

Offset `mkbootimg` (dari stock, `--format mkbootimg`):

```text
--header_version 4 --pagesize 0x00001000
--base 0x00000000 --kernel_offset 0x40000000
--ramdisk_offset 0x66f00000 --tags_offset 0x47c80000 --dtb_offset 0x47c80000
--vendor_cmdline bootopt=64S3,32N2,64N2
```

Budget fragment recovery setelah header 4096 + platform align 4K + DTB align 4K:

**36 827 136 B (~35.1 MiB)**

Kernel `CONFIG_RD_LZ4=y` `CONFIG_RD_GZIP=y` `CONFIG_RD_ZSTD=y`. Stock pakai **LZ4 legacy** (`02 21 4c 18`). Zstd (`28 b5 2f fd`) **bisa** di-decompress kernel (tes: Android tetap boot dengan fragment recovery zstd).

AVB (`twrp\avb_fix.sh`):

```
salt         195961dc7e50ea8122d83462191f3ffe5e9bd4b5a6c575d471fe68480beb85ad
fingerprint  transsion/tssi/tssi:14/UP1A.231005.007/301600037:user/release-keys
algorithm    NONE
partition    vendor_boot 67108864
```

### Alur boot

| Mode | Yang dimuat | Init | Binary recovery |
|---|---|---|---|
| Android (`fastboot reboot`) | fragment 0 saja | init platform | tidak |
| Recovery (`adb reboot recovery`) | fragment 0 + fragment 1 (Fox penuh) | init Fox (menimpa init platform) | `system/bin/recovery` Fox |

Untuk image BGRA, fragment 1 = ramdisk Fox penuh, bukan overlay stock. Init/rc Fox yang dipakai; `init.recovery.mt6878.rc` hanya USB.

Platform sudah punya:

- `system/bin/init` (2 399 800 B)
- `system/bin/recovery` **stock** (2 279 560 B)
- `import /init.recovery.${ro.hardware}.rc` (`ro.hardware=mt6878`)
- `service recovery /system/bin/recovery` + `class_start default`

Overlay stock **tidak** `start recovery`. Hanya:

```
on init → sys.usb.configfs=1, controller 11201000.usb0
on boot → mtk_plpath_utils
```

`init` di overlay stock = symlink 16 B ke `/system/bin/init`.

Display: `lib/modules/modules.load.recovery` (panel `vtdr6126a_*_cn7c.ko`, `mtk_disp_notify.ko`, `opsMediator.ko`, DRM MTK).  
Touch Goodix `gt9895.ko` / `gt9896s.ko` **tidak** di vendor_boot (ada di vendor/odm_dlkm).

`adb reboot recovery` menulis BCB `boot-recovery` di `misc`. `bcb_bootloader.bin` berisi `bootonce-bootloader` untuk **mereset** BCB; `bcb_recovery.bin` berisi `boot-recovery` untuk memaksa recovery.

Virtual A/B, dynamic partitions, super 16198402048 B, FBEv2 + metadata, Trustonic KeyMint 3.

---

## 3. Yang sudah ditest di HP

| Image | Isi | Android | Recovery |
|---|---|---|---|
| Stock | platform + overlay stock | OK | recovery stock OK |
| `*-zstd.img` | platform stock + ramdisk Fox **penuh** zstd | OK (`fastboot reboot`) | **stuck logo TECNO**; restart ikut stuck (BCB) |
| `*-overlay.img` | platform stock + overlay stock + Fox 4.4 MB + twres, LZ4 | (BCB sering langsung recovery) | **stuck logo** |
| `*-foxinit.img` | platform stock + Fox penuh, rc tanpa insmod, zstd | | **stuck logo** |
| `*-bgra.img` | Fox penuh **BGRA + modul stock**, zstd | OK | **stuck logo TECNO** (diuji 2026-12-05) |
| `*-overlay2.img` | platform stock + **init/rc/sepolicy stock** + binary/lib Fox BGRA + twres + modul Goodix, LZ4 | belum diuji | **belum diuji** (isolasi init) |

Kesimpulan:

- Platform ramdisk byte-identical + packing + AVB + **zstd kernel OK**.
- Hang = userspace recovery (init / minui / DRM), bukan overflow 64 MiB.
- Logo TECNO = splash LK. Framebuffer belum diambil DRM/minui.
- **BGRA + modul stock ternyata belum cukup** — tetap stuck logo. Jadi hipotesis display/pixel-format saja tidak menjawab.
- Langkah berikutnya: **overlay2** (init stock + binary/lib Fox) untuk memisahkan masalah init Fox dari binary/minui/DRM.

**Jangan flash** `OrangeFox-R12.0_1-Unofficial-CN7c.img` atau `~/fox_16.0/out/target/product/CN7c/vendor_boot.img` mentah: platform AOSP kosong (~3.5 MB, 29 file) → Android juga rusak.

---

## 4. Diagnosa

1. **Ramdisk Fox penuh** menimpa `/init` dan `system/bin/init`. `init.recovery.mt6878.rc` lama `insmod` Goodix di `on boot` **sebelum** DRM. X6870: jangan insmod touch di rc — TWRP load modul **sesudah** `tnek` / `opsMediator` / `mtk_disp_notify`.
2. **Overlay lama** (init stock + binary Fox 4.4 MB, tanpa lib Fox) tetap hang. Binary Fox 16 lama dikompilasi **RGBX_8888** dan **tanpa** `TW_LOAD_VENDOR_BOOT_MODULES`. Build BGRA 2026-12-05 sudah **BGRA_8888** + load `modules.load.recovery` sebelum `gui_init()` — **tetap stuck logo**. Berarti bukan cuma soal pixel format/modul; kandidat berikut: init/rc/sepolicy Fox 16 atau binary/minui/DRM itu sendiri. **Overlay2** (init stock + binary **dan** lib Fox) memisahkan keduanya.
3. **`FOX_REFERENCE_VENDOR_BOOT_IMAGE` + magiskboot LZ4** overflow: recovery Fox 37.5 MB + platform 29.9 MB = ~71 MB > 64 MiB. magiskboot gagal splice → output platform AOSP kosong. Perbaikan: post-repack sendiri (`repack_vendor_boot.sh`), recovery **zstd -19** (Fox penuh 77 MB cpio → ~26.2 MB, muat).
4. **`fastboot flash vendor_boot:recovery`** tidak jalan. CN7c fastbootd tidak support `fetch` (`Unable to get max-fetch-size`). Flash **seluruh** `vendor_boot` hasil repack.
5. Hybrid lama `OrangeFox-CN7c-vendor_boot.img` sempat masuk `adb recovery` tapi UI stock: fragment recovery ELF 1.3 MB **bukan** Fox 4.4 MB. `adb shell` abort SELinux `setcon u:r:shell:s0`.
6. PBRP-CL6 = Camon 30 4G (`mt6789`), ada partisi recovery. **Bukan** CN7c. Jangan flash. PBRP tidak punya jalur `FOX_REFERENCE` / installer vendor_boot Fox 16.

Kompresi (Fox penuh + platform stock):

| Format recovery | Ukuran | Muat 64 MiB? |
|---|---|---|
| LZ4 | ~37.5 MB → total ~71 MB | tidak |
| gzip -9 (X6870) | masih over | tidak |
| **zstd -19** | **~26.2 MB → total ~58 MB** | **ya** |

---

## 5. Resep X6870 vs CN7c

| | X6870 (jalan) | CN7c sekarang |
|---|---|---|
| Manifest | OrangeFox **12.1** | OrangeFox **16.0** |
| Pixel | `BGRA_8888` | `BGRA_8888` — **sudah di-build** |
| Modul | `TW_LOAD_VENDOR_BOOT_MODULES` + daftar `modules.load.recovery` + touch di akhir | `TW_LOAD_VENDOR_BOOT_MODULES` + daftar stock + touch — **sudah di-build** |
| Init rc | USB only, **tanpa** insmod | tree sudah USB only |
| Kernel di vendor_boot | `TARGET_NO_KERNEL := true` | masih `TARGET_PREBUILT_KERNEL` (belum diubah) |
| `BOARD_USES_GENERIC_KERNEL_IMAGE` | `true` | tidak diset |
| `BOARD_MOVE_GSI_AVB_KEYS_TO_VENDOR_BOOT` | `true` | tidak diset |
| `BOARD_EXCLUDE_KERNEL_FROM_RECOVERY_IMAGE` | tidak diset | `true` (pengganti sebagian di 16.0) |
| Packing | skrip repack, platform+DTB stock, recovery zstd | `repack_vendor_boot.sh` sudah port; **image BGRA sudah dibuat** |
| Slot B | kosong di X6870 | CN7c slot B **hidup** — tes di `_b`, A stock |

Catatan: tiga flag yang tidak diset itu **tidak** mengubah isi fragment recovery secara langsung; fragment Fox CN7c sudah terbentuk dan berisi binary/lib lengkap. Jadi bukan penyebab utama, tapi tetap pembeda dari resep 12.1 yang terbukti.

---

## 6. Patch tree (sudah di-build 2026-12-05)

WSL `/home/builder/fox_16.0/device/tecno/CN7c/`:

| File | Isi sekarang |
|---|---|
| `BoardConfig.mk` | `BGRA_8888`, `TW_NO_SCREEN_BLANK`, `TW_FRAMERATE := 60`, `TW_LOAD_VENDOR_BOOT_MODULES := true`, `TW_LOAD_VENDOR_MODULES` = `prebuilt/modules.load.recovery` + `tui-common.ko gt9895.ko gt9896s.ko` |
| `vendorsetup.sh` | `FOX_VENDOR_BOOT_RECOVERY=1`, `FOX_AB_DEVICE=1`, `FOX_VIRTUAL_AB_DEVICE=1`, `FOX_DRASTIC_SIZE_REDUCTION=1`, **`FOX_REFERENCE` dikomentari** |
| `twrp/recovery/root/init.recovery.mt6878.rc` | USB only |
| `prebuilt/modules.load.recovery` | 247 baris dari platform stock |

Mirror Windows: `C:\CN7c\twrp\make_tree.sh` (generator tree; `rm -rf` tree WSL kalau dijalankan ulang).  
Salinan modul: `C:\CN7c\twrp\prebuilt_modules.load.recovery`.

Lunch yang dipakai: `twrp_CN7c-bp2a-eng` (bukan `twrp_CN7c-eng`).  
`FOX_*` hanya di `vendorsetup.sh`, jangan di `.mk`.  
`FOX_VERSION` tidak boleh di-set (R11.3+). Pakai `FOX_MAINTAINER_PATCH_VERSION`.

Build 2026-12-05 03:06: `mka vendorbootimage -j12` **selesai** dalam 40:41. `vendor_boot.img` baru + `OrangeFox-R12.0_1-Unofficial-CN7c.zip` dibuat. Binary `system/bin/recovery` sekarang memuat `mtk_disp_notify.ko`, `gt9895.ko`, `opsMediator.ko`, dll. `libminuitwrp.so` memuat `RECOVERY_BGRA`. Log: `C:\CN7c\twrp\out\build_bgra.log`.

---

## 7. Katalog `C:\CN7c\twrp\out\`

Semua `vendor_boot*.img` 67108864 B. **Jangan flash `*-12.1-drmfix.img` sebagai fix**: domain `recovery` permissive, jadi label `/dev/dri` tidak memblokir. Target berikutnya adalah image **diagnostic** (`/proc/modules`, `/sys/class/drm`, `/proc/fb`, `dmesg`) yang belum dibuat.

| File | Flash? | Isi singkat |
|---|---|---|
| `OrangeFox-CN7c-vendor_boot-12.1-forceadb-diag.img` | **ya, kalau ADB tidak muncul saat logo** | Baseline 12.1 + service `forceadb` (reset USB/adbd 15 dtk setelah boot) + service `diag`; module loader/DRM tidak diubah; platform/DTB stock; zstd 21,232,198 B. MD5 `9673ee0d475115fbeb21779e370dd41e` |
| `OrangeFox-CN7c-vendor_boot-12.1-nomods-diag.img` | **sudah diuji; gagal** | Baseline 12.1 + `setprop twrp.modules.loaded true` (lewati copy/modprobe 253 modul TWRP sebelum UI) + service `diag`; platform/DTB stock; zstd 21,230,369 B. MD5 `de55ce3a9b7a13f66c987638037f5881` | Baseline 12.1 + `setprop twrp.modules.loaded true` (lewati copy/modprobe 253 modul TWRP sebelum UI) + service `diag`; platform/DTB stock; zstd 21,230,369 B. MD5 `de55ce3a9b7a13f66c987638037f5881` |
| `OrangeFox-CN7c-vendor_boot-12.1-nodrm-diag.img` | **sudah diuji; gagal** | Baseline 12.1 + hapus `/dev/dri` sebelum recovery (tunggu card0 maks 5 dtk, symlink fb0 bila perlu) + service `diag`; platform/DTB stock; zstd 21,229,650 B. MD5 `200219c492d83cd10463d9a7acbdcd3a`; hasil tetap logo + ADB tidak terdeteksi |
| `OrangeFox-CN7c-vendor_boot-12.1-diag.img` | **ya, untuk ambil log** | Baseline 12.1 + service `diag` yang menulis `/tmp/diag.txt` (termasuk `/tmp/recovery.log` + state proses); platform/DTB stock; zstd 21,227,255 B. MD5 `0bc14447816a8cc2567201016d46e66a` |
| `OrangeFox-CN7c-vendor_boot-12.1-drmfix.img` | **jangan sebagai fix** | Hanya tambah label `/dev/dri`→`graphics_device`, `/dev/touch`→`input_device`; domain recovery permissive, jadi tidak mengubah hasil. MD5 `8e286e22115d49233d2b596dff71970f` |
| `OrangeFox-CN7c-vendor_boot-12.1.img` | arsip | Fox 12.1 tanpa patch label; recovery zstd 21,229,845 B. MD5 `d0d8b39eb26bbb0165481871303d5ffb` |
| `OrangeFox-CN7c-vendor_boot-overlay2.img` | ya, hanya jalur 16.0 | platform/DTB stock + init/rc/sepolicy stock + binary/lib Fox BGRA + twres + modul, LZ4 20.3 MB. MD5 `b6aafe671313984b3be92aa2fa1cdc9f` |
| `OrangeFox-CN7c-vendor_boot-overlay3-adb.img` | **debug, hanya kalau overlay2 hang + adb mati** | overlay2 + `on boot setprop sys.usb.config adb` (paksa adbd dari init stock), LZ4 20.3 MB. MD5 `b1d6c5506cd370d909c265b2c5701b33` |
| `OrangeFox-CN7c-vendor_boot-bgra.img` | sudah diuji | Fox 16 BGRA + modul stock, platform/DTB stock, zstd 23.3 MB — **tetap stuck logo** |
| `OrangeFox-CN7c-vendor_boot-zstd.img` | jangan | Fox penuh zstd. Android OK, recovery hang |
| `OrangeFox-CN7c-vendor_boot-overlay.img` | jangan | Overlay LZ4 + Fox 4.4 MB. Recovery hang |
| `OrangeFox-CN7c-vendor_boot-foxinit.img` | jangan | Fox init, tanpa insmod. Recovery hang |
| `OrangeFox-CN7c-vendor_boot.img` | jangan | Hybrid lama; binary recovery sering **bukan** Fox |
| `OrangeFox-CN7c-vendor_boot-hybrid.img` | jangan | sama keluarga hybrid |
| `OrangeFox-CN7c-vendor_boot-hybrid-min.img` | jangan | overlay minim |
| `OrangeFox-CN7c-vendor_boot-avb.img` | jangan | fragment recovery LZ4 oversize vs budget |
| `OrangeFox-CN7c-vendor_boot-usb.img` | jangan | percobaan USB |
| `OrangeFox-CN7c-vendor_boot-fixed.img` / `-fixed2.img` | jangan | trim/keep-init, tidak lolos UI Fox |
| `OrangeFox-CN7c-vendor_boot-trimmed.img` | jangan | platform AOSP 3.5 MB |
| `OrangeFox-CN7c-vendor_boot-unpacked*.img` | jangan | platform AOSP 3.5 MB |
| `build_nov26_*.img` | jangan | build 26 Nov, platform AOSP |
| `OrangeFox-R12.0_1-Unofficial-CN7c.img` (kalau ada) | **jangan** | platform AOSP kosong |
| `vendor_ramdisk_recovery.cpio` | jangan | cpio Fox; tidak di-flash langsung |
| `vbmeta_disabled.img` | jangan kecuali diputuskan nanti | 12288 B |
| `vbmeta_STOCK_padded_8M.img` | cadangan | 8 MiB padded |
| `vbmeta_b_stock_backup.img` | rusak | 0 byte |

Target berikutnya: flash **`-12.1-nomods-diag.img`** lebih dulu (uji loader modul TWRP sebelum UI), lalu `adb pull /tmp/diag.txt`. Kalau UI muncul, lanjut membatasi daftar modul; kalau tetap logo, baca `/tmp/recovery.log` dan lanjut ke `-12.1-nodrm-diag.img`. Jangan flash `-12.1-drmfix.img` sebagai fix; jangan flash `-12.1.img` tanpa rencana log.

---

## 8. Skrip (yang dipakai, bukan inspect sekali-pakai)

| Skrip | Fungsi | Cara |
|---|---|---|
| `repack_vendor_boot.sh` | Platform+DTB stock + fragment recovery (zstd -19 default), AVB | lihat §9 |
| `repack_bgra.sh` | Repack `out/.../vendor_boot.img` → `OrangeFox-CN7c-vendor_boot-bgra.img` + verifikasi | `wsl -d twrp -- bash /mnt/c/CN7c/twrp/repack_bgra.sh` |
| `verify_bgra.sh` | Cek 64 MiB, platform/DTB stock, zstd, string modul/BGRA | `wsl -d twrp -- bash /mnt/c/CN7c/twrp/verify_bgra.sh <img>` |
| `build_121_diag.py` | Baseline 12.1 + `diag.sh` + service `diag`; repack zstd/AVB | `wsl -d twrp -- bash -lc "python3 /mnt/c/CN7c/twrp/build_121_diag.py"`; `CN7C_NOMODS=1` untuk `nomods-diag`, `CN7C_NODRM=1` untuk `nodrm-diag` |
| `_verify_diag.sh` | Cek 64 MiB, isi cpio `diag.sh`/rc, AVB NONE | `wsl -d twrp -- bash /mnt/c/CN7c/twrp/_verify_diag.sh` |
| `_verify_nomods_diag.sh` | Cek varian `nomods-diag`, setprop `twrp.modules.loaded`, AVB NONE | `wsl -d twrp -- bash /mnt/c/CN7c/twrp/_verify_nomods_diag.sh` |
| `_verify_nodrm_diag.sh` | Cek varian `nodrm-diag`, `exec` rm `/dev/dri`, AVB NONE | `wsl -d twrp -- bash /mnt/c/CN7c/twrp/_verify_nodrm_diag.sh` |
| `diag_recovery.sh` | Skrip collector yang dimasukkan ke image diagnostic | dibaca oleh `build_121_diag.py` |
| `build_121_drmfix.py` | **Eksperimen label**, bukan fix | `wsl -d twrp -- bash -lc "python3 /mnt/c/CN7c/twrp/build_121_drmfix.py"` |
| `_verify_drmfix.sh` | Cek 64 MiB, platform/DTB stock, line `/dev/dri`, AVB NONE | `wsl -d twrp -- bash /mnt/c/CN7c/twrp/_verify_drmfix.sh` |
| `_drm_link_check.sh` | Cek libminuitwrp: DRM statically linked, no missing NEEDED | `wsl -d twrp -- bash /mnt/c/CN7c/twrp/_drm_link_check.sh` |
| `build_overlay_lz4.py` | Overlay stock + Fox GUI LZ4 | sudah dijalankan → `*-overlay.img` (versi 1) dan `*-overlay2.img` (versi 2, binary + lib Fox) |
| `_verify_overlay2.sh` | Cek overlay2: platform/DTB stock, init stock, binary/lib Fox, sepolicy stock, NEEDED libs | `wsl -d twrp -- bash /mnt/c/CN7c/twrp/_verify_overlay2.sh` |
| `build_foxinit_zstd.py` | Fox penuh, rc tanpa insmod, zstd | sudah → `*-foxinit.img` |
| `avb_fix.sh` | Footer AVB NONE + salt stock | dipanggil repack |
| `patch_tree_and_build.sh` | Patch tree (idempotent) + `mka vendorbootimage` | **selesai 2026-12-05** |
| `make_tree.sh` | Generate tree dari dump stock | `wsl -d twrp -- bash /mnt/c/CN7c/twrp/make_tree.sh` |
| `unpack_vendor_boot.py` | Unpack header v4 di Windows | `python unpack_vendor_boot.py <img> <out>` |
| `repack_bootable.py` | Hybrid lama (init stock + start recovery + insmod) | **jangan** jadi jalur utama |

Inspect (boleh dihapus nanti): `inspect_fox_*.sh`, `inspect_overlay.sh`, `inspect_plat_init.sh`, `inspect_stock_vb.sh`.

Jalankan skrip bash lewat WSL, CRLF dibuang:

```text
wsl -d twrp -- bash -lc "sed -i 's/\r$//' /mnt/c/CN7c/twrp/<skrip>.sh; bash /mnt/c/CN7c/twrp/<skrip>.sh"
```

---

## 9. Lanjut sesi (urutan lengkap)

Prasyarat: HP **stock**, BCB bersih, `fastboot reboot` = Android.

### 9.1 Rebuild binary Fox (BGRA + modul) — **SELESAI 2026-12-05**

Build sudah selesai; tidak perlu diulang kecuali ada perubahan tree. Log: `C:\CN7c\twrp\out\build_bgra.log`. Kalau perlu rebuild:

```text
wsl -d twrp -- bash /mnt/c/CN7c/twrp/patch_tree_and_build.sh
```

Jangan `exec mka` — `mka` fungsi `envsetup.sh`.

### 9.2 Repack — **SELESAI 2026-12-05**

Hasil: `C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-bgra.img` (67.108.864 B, MD5 `7471805cb9e03ab07a934a2646d19112`). Verifikasi: platform+DTB stock byte-identik, recovery zstd 23.341.997 B, AVB NONE. Kalau perlu repack ulang:

```text
wsl -d twrp -- bash /mnt/c/CN7c/twrp/repack_bgra.sh
```

### 9.3 Flash tes — BGRA sudah diuji, lanjut overlay2

BGRA sudah diuji 2026-12-05: Android OK, recovery **tetap stuck logo**. Jangan ulang BGRA.

Tes berikutnya **overlay2** (init stock + binary/lib Fox):

```text
fastboot getvar current-slot
fastboot flash vendor_boot_b C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-overlay2.img
fastboot reboot
```

Android harus nyala. Baru:

```text
adb reboot recovery
```

Kalau Android tidak muncul atau ingin paksa recovery:

```text
fastboot flash misc C:\CN7c\UNTUK_TEKNISI\bcb_recovery.bin
fastboot reboot
```

Kalau logo: Power + Vol Down, rollback §1.

Kalau UI Fox muncul: **jangan install apa pun**; ambil log dulu:

```text
adb shell cat /tmp/recovery.log > C:\CN7c\twrp\out\recovery_overlay2.log
adb shell dmesg > C:\CN7c\twrp\out\dmesg_overlay2.log
adb shell logcat -d > C:\CN7c\twrp\out\logcat_overlay2.log
```

### 9.4 Kalau overlay2 masih logo

Urutan, jangan lompat:

1. Cek `adb devices`. Kalau terdeteksi, ambil `/tmp/recovery.log`, `dmesg`, `logcat -d` — init stock seharusnya sudah menyalakan adbd.
2. Kalau adb mati: flash **overlay3** yang sudah siap — `OrangeFox-CN7c-vendor_boot-overlay3-adb.img` (MD5 `b1d6c5506cd370d909c265b2c5701b33`) = overlay2 + `on boot setprop sys.usb.config adb`, supaya adbd hidup walau binary Fox hang. Varian lain: `androidboot.selinux=permissive`.
3. Kalau overlay2 boot: masalah di **init/rc/sepolicy Fox 16.0**, bukan binary. Opsi: pertahankan init stock, atau port init/rc 12.1.
4. Kalau overlay2 hang dan adb mati: port ke **OrangeFox 12.1** dengan resep X6870 (lihat `REFERENSI_VENDOR_BOOT.md` §7.4): sync `fox_12.1`, salin tree CN7c, tambah `TARGET_NO_KERNEL := true`, `BOARD_USES_GENERIC_KERNEL_IMAGE := true`, `BOARD_MOVE_GSI_AVB_KEYS_TO_VENDOR_BOOT := true`, build `vendorbootimage`, repack.
5. Jangan PBRP-CL6. Jangan `fastboot boot recovery.img`. Jangan flash zip OrangeFox ke kedua slot tanpa cek ukuran.

---

## 10. Perintah flash yang benar vs yang salah

Benar:

```text
fastboot flash vendor_boot_b C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-overlay2.img
```

Salah:

```text
fastboot flash recovery ...
fastboot boot recovery.img
fastboot flash vendor_boot:recovery vendor_ramdisk_recovery.cpio
fastboot flash vendor_boot_b C:\CN7c\twrp\out\OrangeFox-R12.0_1-Unofficial-CN7c.img
```

GitHub Actions (Action-OFRP-Builder) **bisa** untuk fox_12.1. fox_16.0 manifest penuh hampir pasti habis disk di runner gratis. CI realistis = self-hosted di WSL `twrp`. `BUILD_TARGET` harus `vendorboot`, bukan `recovery`. Lunch A16 = `twrp_CN7c-bp2a-eng`.

---

## 11. Path penting

```
C:\CN7c\twrp\STATUS_VENDOR_BOOT.md
C:\CN7c\twrp\REFERENSI_VENDOR_BOOT.md
C:\CN7c\twrp\PANDUAN_ORANGEFOX.md
C:\CN7c\twrp\PANDUAN_UNLOCK.md
C:\CN7c\twrp\make_tree.sh
C:\CN7c\twrp\repack_vendor_boot.sh
C:\CN7c\twrp\repack_bgra.sh
C:\CN7c\twrp\verify_bgra.sh
C:\CN7c\twrp\patch_tree_and_build.sh
C:\CN7c\twrp\avb_fix.sh
C:\CN7c\twrp\out\
C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1-diag.img
C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1-forceadb-diag.img
C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1-nomods-diag.img
C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1-nodrm-diag.img
C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1-drmfix.img
C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-12.1.img
C:\CN7c\twrp\build_121_diag.py
C:\CN7c\twrp\diag_recovery.sh
C:\CN7c\twrp\_verify_nomods_diag.sh
C:\CN7c\twrp\_verify_nodrm_diag.sh
C:\CN7c\twrp\cn7c_12.1_tree\sepolicy\file_contexts
C:\CN7c\twrp\build_121_drmfix.py
C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-overlay2.img
C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-overlay3-adb.img
C:\CN7c\twrp\out\OrangeFox-CN7c-vendor_boot-bgra.img
C:\CN7c\firmware\SPFlash_CN7c-16.3.0.160SP03_OP005PF001M1\vendor_boot.img
C:\CN7c\firmware\SPFlash_CN7c-16.3.0.160SP03_OP005PF001M1\boot.img
C:\CN7c\UNTUK_TEKNISI\vendor_boot_STOCK_16.3.0.160SP03.img
C:\CN7c\UNTUK_TEKNISI\bcb_bootloader.bin
C:\CN7c\UNTUK_TEKNISI\bcb_recovery.bin
C:\CN7c\UNTUK_TEKNISI\1_SPFlash_vendor_boot_b_saja\

\\wsl$\twrp\home\builder\fox_16.0\
\\wsl$\twrp\home\builder\fox_16.0\device\tecno\CN7c\
\\wsl$\twrp\home\builder\fox_16.0\out\target\product\CN7c\
```
