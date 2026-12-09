#!/usr/bin/env python3
"""CN7c OrangeFox overlay: keep stock recovery ramdisk + stock init.

The zstd full-Fox image hung on `adb reboot recovery` because the Fox ramdisk
replaces /init. Android boot was fine (`fastboot reboot`) — only recovery
fragment is loaded in recovery mode.

This rebuilds vendor_boot as:
  fragment 0  stock platform ramdisk (LZ4, byte-identical)
  fragment 1  stock recovery overlay + Fox GUI (LZ4)
              - keep stock init, rc, prop.default, sepolicy
              - override system/bin/recovery with Fox
              - add twres/, Fox-only .so, Goodix .ko
"""
import os
import re
import struct
import subprocess
import sys
import tempfile

STOCK = os.environ.get(
    "CN7C_STOCK_VENDOR_BOOT",
    "/mnt/c/CN7c/firmware/SPFlash_CN7c-16.3.0.160SP03_OP005PF001M1/vendor_boot.img",
)
FOX = os.environ.get(
    "CN7C_FOX_VENDOR_BOOT",
    "/home/builder/fox_16.0/out/target/product/CN7c/vendor_boot.img",
)
STOCK_INIT_BOOT = os.environ.get(
    "CN7C_STOCK_INIT_BOOT", os.path.join(os.path.dirname(STOCK), "init_boot.img"))
# LK loads every vendor ramdisk fragment plus the init_boot ramdisk into the
# mb_ramdisk reservation in both Android and recovery mode ("ramdisk_map_sz
# cannot overrun mb_ramdisk.size" in lk.img).  Overlays 107-109 and pure.img
# went ~40 KB-1.2 MB past 64 MiB and boot-looped before any kernel log.
MB_RAMDISK = 64 * 1024 * 1024
MB_RAMDISK_MARGIN = 512 * 1024
WIN_OUT = os.environ.get(
    "CN7C_OUT_VENDOR_BOOT",
    "/mnt/c/CN7c/twrp/out/OrangeFox-CN7c-vendor_boot-overlay.img",
)
# Debug fallback: force adbd up from the stock init even if the Fox binary hangs.
EARLY_ADB = os.environ.get("CN7C_EARLY_ADB", "0") == "1"
# Extra diagnostic service (runs diag_recovery.sh from init, no adb shell needed).
DIAG = os.environ.get("CN7C_DIAG", "0") == "1"
# CN7c uses a FocalTech FT3683G panel (odm_dlkm), not the Goodix driver that
# the Fox vendor_boot carries.  When enabled, bundle the real modules and load
# them before the GUI starts.
LOAD_TOUCH = os.environ.get("CN7C_LOAD_TOUCH", "0") == "1"
LOAD_GT9895 = os.environ.get("CN7C_LOAD_GT9895", "1") == "1"
TOUCH_DIR = os.environ.get(
    "CN7C_TOUCH_KO_DIR", "/mnt/c/CN7c/twrp/touch_modules")
TOUCH_MODULES = ("adaptive-ts.ko", "focaltech_ft3683g.ko")
# Which modules to copy into the recovery ramdisk.  Default: all.
# Example: CN7C_TOUCH_BUNDLE=adaptive-ts.ko
TOUCH_BUNDLE = tuple(
    x.strip() for x in os.environ.get("CN7C_TOUCH_BUNDLE", "").split(",")
    if x.strip()) or TOUCH_MODULES
# Which bundled modules to insmod before recovery starts.  Default: all.
# Example for a staged test: CN7C_TOUCH_LOAD=adaptive-ts.ko
TOUCH_LOAD = tuple(
    x.strip() for x in os.environ.get("CN7C_TOUCH_LOAD", "").split(",")
    if x.strip()) or TOUCH_MODULES
DIAG_SH = "/mnt/c/CN7c/twrp/diag_recovery.sh"

# metadata encryption is dm-default-key v2 on CN7c (Android 14, FBEv2).  OrangeFox
# reads ro.crypto.dm_default_key.options_format.version from the mounted /vendor
# build.prop; when it is missing it falls back to the v1 key layout, which cannot
# read /metadata/vold/metadata_encryption ("Unable to decrypt metadata encryption").
CRYPTO_V2 = os.environ.get("CN7C_CRYPTO_V2", "0") == "1"
crypto_v2_lines = b""
if CRYPTO_V2:
    crypto_v2_lines = (
        b"if [ -x /system/bin/resetprop ]; then\n"
        b"  /system/bin/resetprop -n ro.crypto.dm_default_key.options_format.version 2 2>&1 || true\n"
        b"  /system/bin/resetprop -n ro.crypto.volume.metadata.method dm-default-key 2>&1 || true\n"
        b"  /system/bin/resetprop -n ro.crypto.volume.options aes-256-xts:aes-256-cts 2>&1 || true\n"
        b"  echo \"crypto props: dm_default_key=$(/system/bin/getprop ro.crypto.dm_default_key.options_format.version)\"\n"
        b"fi\n"
    )

# Fox libbinder writes/expects Parcel header SYST; the stock recovery
# servicemanager (and the KeyMint that registers with it) use RECO.  The
# mismatch makes keystore2 crash, so metadata decryption never happens.
BINDER_RECO = os.environ.get("CN7C_BINDER_RECO", "0") == "1"
BINDER_HDR_PATCH = (
    (0x528a6a81, 0x528869e1), (0x72aa6b21, 0x72aa48a1),
    (0x528a6a97, 0x528869f7), (0x72aa6b37, 0x72aa48b7),
    (0x528a6a83, 0x528869e3), (0x72aa6b23, 0x72aa48a3),
)


def binder_reco(data):
    for old, new in BINDER_HDR_PATCH:
        o, n = struct.pack("<I", old), struct.pack("<I", new)
        if data.count(o) != 1:
            raise SystemExit("FAIL libbinder header insn %08x" % old)
        data = data.replace(o, n)
    return data


# Recovery has no hwservicemanager, so defaultServiceManager1_2() is null and
# getAllHalInstanceNames() (keystore2 shared-secret HIDL lookup) derefs it.
# Return an empty list instead; CN7c only has AIDL KeyMint.
HIDL_NULLFIX = os.environ.get("CN7C_HIDL_NULLFIX", "0") == "1"


def hidl_nullfix(data):
    def w(off):
        return struct.unpack_from("<I", data, off)[0]

    def b(src, dst):
        return 0x14000000 | (((dst - src) >> 2) & 0x3FFFFFF)

    site, cont, ret, cave = 0x46E70, 0x46E78, 0x46F04, 0x97140
    if (w(site), w(site + 4), w(ret)) != (0xF94003F5, 0x910023E0, 0xF94016C8):
        raise SystemExit("FAIL libhidlbase getAllHalInstanceNames layout")
    if data[cave:cave + 20] != b"\0" * 20:
        raise SystemExit("FAIL libhidlbase cave not empty")
    phoff, = struct.unpack_from("<Q", data, 0x20)
    phnum, = struct.unpack_from("<H", data, 0x38)
    for i in range(phnum):
        ph = phoff + i * 56
        typ, flags, off = struct.unpack_from("<IIQ", data, ph)
        filesz, memsz = struct.unpack_from("<QQ", data, ph + 32)
        if typ == 1 and flags & 1:
            break
    else:
        raise SystemExit("FAIL libhidlbase RX segment")
    if off + filesz > cave or off + filesz < cave - 0x100:
        raise SystemExit("FAIL libhidlbase cave outside RX tail")
    code = [
        0xF94003F5,                                   # ldr x21, [sp]
        0xB4000000 | (3 << 5) | 21,                   # cbz x21, +12
        0x910023E0,                                   # add x0, sp, #8
        b(cave + 12, cont),
        b(cave + 16, ret),
    ]
    data = bytearray(data)
    struct.pack_into("<5I", data, cave, *code)
    struct.pack_into("<I", data, site, b(site, cave))
    new_sz = cave + 20 - off
    struct.pack_into("<QQ", data, ph + 32, new_sz, new_sz)
    return bytes(data)


# LK writes boot-recovery to misc on `fastboot reboot recovery`, and TWRP only
# clears it once the GUI is up.  A recovery that hangs or crashes before that
# reboots into itself forever (CN7c has no fastboot key combo).  LK ignores
# bootonce-bootloader, so the guard zeroes the BCB for the first two minutes;
# a hard reset (hold Power) then boots Android.
BCB_GUARD = os.environ.get("CN7C_BCB_GUARD", "0") == "1"
# Guard test only: never start the Fox GUI, so nothing but the guard clears misc.
NO_GUI_TEST = os.environ.get("CN7C_NO_GUI_TEST", "0") == "1"
BCB_GUARD_SH = b"""#!/system/bin/sh
# Only boot-recovery can loop; boot-fastboot etc. must survive for TWRP to read.
i=0
while [ $i -lt 60 ]; do
  if [ -e /dev/block/by-name/misc ]; then
    cmd=$(/system/bin/toybox head -c 13 /dev/block/by-name/misc 2>/dev/null)
    # init's `reboot fastboot` writes boot-recovery + "recovery\\n--fastboot".
    args=$(/system/bin/toybox dd if=/dev/block/by-name/misc bs=1 skip=64 count=32 2>/dev/null)
    case "$args" in *--fastboot*) cmd=fastboot ;; esac
    if [ "$cmd" = "boot-recovery" ]; then
      /system/bin/toybox dd if=/dev/zero of=/dev/block/by-name/misc bs=1088 count=1 conv=fsync 2>>/tmp/bcbguard.txt
      echo "$i cleared rc=$?" >> /tmp/bcbguard.txt
    else
      echo "$i keep '$cmd'" >> /tmp/bcbguard.txt
    fi
  else
    echo "$i no misc" >> /tmp/bcbguard.txt
  fi
  /system/bin/toybox sleep 2
  i=$((i+1))
done
echo done >> /tmp/bcbguard.txt
"""
BCB_GUARD_RC = (
    b"\non init\n    start cn7c-bcbguard\n"
    b"\nservice cn7c-bcbguard /system/bin/sh /bcbguard.sh\n"
    b"    user root\n    group root\n    oneshot\n    disabled\n"
    b"    seclabel u:r:recovery:s0\n"
)


def bcb_guard_entries(ino):
    return [
        {"ino": ino, "mode": 0o100755, "uid": 0, "gid": 0, "nlink": 1,
         "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
         "name": "bcbguard.sh", "data": BCB_GUARD_SH},
        {"ino": ino + 1, "mode": 0o100644, "uid": 0, "gid": 0, "nlink": 1,
         "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
         "name": "bcb_bootloader.bin", "data": open(BCB_BOOTLOADER, "rb").read()},
    ]


# The stock recovery servicemanager predates getService2/checkService2, so
# every Fox-libbinder call after getService lands on the wrong transaction
# (keystore2's getDeclaredInstances hits getUpdatableNames and sees no
# KeyMint).  Run the Fox servicemanager and give the Trustonic HALs the Fox
# libbinder too, so every binder process speaks the same IServiceManager.
FOX_SM = os.environ.get("CN7C_FOX_SM", "0") == "1"
FOX_SM_ROOTS = (
    "system/bin/servicemanager",
    "vendor/bin/hw/android.hardware.security.keymint@3.0-service.trustonic",
    "vendor/bin/hw/android.hardware.gatekeeper-service.trustonic",
)
# Stock fastbootd's libbinder needs ashmem_create_region, which the renamed
# libcutils lacks, so it fails to link (exit 1).  Its extra Fox libs live in
# /fbdlib, not /diaglib: overlay107 put health-V4-ndk in /diaglib, the GUI
# picked it up and never came up.  Health HAL only starts with fastbootd.
FASTBOOTD_WRAPPER = (b"#!/system/bin/sh\n"
                     b"/system/bin/setprop ctl.stop vendor.health-default\n"
                     b"/system/bin/setprop ctl.start cn7c-health\n"
                     b"export LD_LIBRARY_PATH=/fbdlib:/diaglib\n"
                     b"export LD_PRELOAD=/diaglib/libashmem_fix.so\n"
                     b"exec /system/bin/fastbootd_fox \"$@\" >>/tmp/fastbootd.txt 2>&1\n")


def fox_sm_rc(rc):
    old = b"service cn7c-servicemanager /system/bin/servicemanager\n"
    if rc.count(old) != 1:
        raise SystemExit("FAIL cn7c-servicemanager service line")
    rc = rc.replace(old, b"service cn7c-servicemanager /system/bin/servicemanager_fox\n"
                         b"    setenv LD_LIBRARY_PATH /diaglib\n")
    for svc in (b"service keymint-trustonic ", b"service gatekeeper-trustonic "):
        start = rc.index(svc)
        lib = b"    setenv LD_LIBRARY_PATH /vendor/lib64\n"
        i = rc.index(lib, start)
        if i > rc.index(b"\n\n", start):
            raise SystemExit(f"FAIL {svc!r} LD_LIBRARY_PATH")
        rc = rc[:i] + b"    setenv LD_LIBRARY_PATH /diaglib:/vendor/lib64\n" + rc[i + len(lib):]
    # The stock boot HAL registered with the stock servicemanager, which recwrap
    # replaces; re-register it through the Fox libbinder.  vold's checkpoint
    # check waits for IBootControl before metadata decryption.
    rc += (b"\nservice cn7c-bootctl /system/bin/hw/android.hardware.boot-service.mtk_recovery\n"
           b"    user root\n    group root\n"
           b"    setenv LD_LIBRARY_PATH /diaglib\n"
           b"    setenv LD_PRELOAD /diaglib/libashmem_fix.so\n"
           b"    seclabel u:r:recovery:s0\n    stdio_to_kmsg\n    disabled\n")
    # Same for the stock health HAL (fastbootd and the battery UI need it).
    rc += (b"\nservice cn7c-health /system/bin/hw/android.hardware.health-service.example_recovery\n"
           b"    user system\n    group system\n"
           b"    capabilities WAKE_ALARM BLOCK_SUSPEND\n"
           b"    setenv LD_LIBRARY_PATH /diaglib\n"
           b"    setenv LD_PRELOAD /diaglib/libashmem_fix.so\n"
           b"    seclabel u:r:recovery:s0\n    stdio_to_kmsg\n    disabled\n")
    return rc


# The Fox recovery binary links liblog statically, so its vold logging only
# reaches a logd socket.  Recovery has no logd: own /dev/socket/logdw and dump
# them as text to /tmp/logd.txt (tools/crashdump/logsink.c).
LOGSINK = os.environ.get("CN7C_LOGSINK", "")
LOGSINK_RC = (
    b"\non init\n    start cn7c-logsink\n"
    b"\nservice cn7c-logsink /logsink\n"
    b"    socket logdw dgram+passcred 0222 root root\n"
    b"    user root\n    group root\n    disabled\n"
    b"    seclabel u:r:recovery:s0\n"
)


# The stock recovery USB rc only knows adb/sideload/fastboot.  Once /data is
# decrypted TWRP switches sys.usb.config to mtp,adb, which unbinds the gadget
# and never rebinds it (USB dies, adb included).  The GKI kernel has no f_mtp,
# so TWRP's FunctionFS MTP server (/dev/usb-ffs/mtp) is used.
MTP_RC = b"""
on fs
    mkdir /config/usb_gadget/g1/functions/ffs.mtp
    mkdir /dev/usb-ffs/mtp 0770 mtp mtp
    mount functionfs mtp /dev/usb-ffs/mtp rmode=0770,fmode=0660,uid=1024,gid=1024,no_disconnect=1

on property:sys.usb.config=mtp,adb && property:sys.usb.configfs=1
    start adbd

on property:sys.usb.config=mtp,adb && property:sys.usb.ffs.ready=1 && property:sys.usb.ffs.mtp.ready=1 && property:sys.usb.configfs=1
    write /config/usb_gadget/g1/UDC "none"
    rm /config/usb_gadget/g1/configs/b.1/f1
    rm /config/usb_gadget/g1/configs/b.1/f2
    write /config/usb_gadget/g1/idProduct 0x4EE2
    write /config/usb_gadget/g1/configs/b.1/strings/0x409/configuration "mtp_adb"
    symlink /config/usb_gadget/g1/functions/ffs.mtp /config/usb_gadget/g1/configs/b.1/f1
    symlink /config/usb_gadget/g1/functions/ffs.adb /config/usb_gadget/g1/configs/b.1/f2
    write /config/usb_gadget/g1/UDC ${sys.usb.controller}
    setprop sys.usb.state ${sys.usb.config}

on property:sys.usb.config=mtp && property:sys.usb.ffs.mtp.ready=1 && property:sys.usb.configfs=1
    write /config/usb_gadget/g1/UDC "none"
    rm /config/usb_gadget/g1/configs/b.1/f1
    rm /config/usb_gadget/g1/configs/b.1/f2
    write /config/usb_gadget/g1/idProduct 0x4EE1
    write /config/usb_gadget/g1/configs/b.1/strings/0x409/configuration "mtp"
    symlink /config/usb_gadget/g1/functions/ffs.mtp /config/usb_gadget/g1/configs/b.1/f1
    write /config/usb_gadget/g1/UDC ${sys.usb.controller}
    setprop sys.usb.state ${sys.usb.config}

on property:sys.usb.config=none && property:sys.usb.configfs=1
    rm /config/usb_gadget/g1/configs/b.1/f2
"""


# Diagnostic SIGSEGV handler preloaded into keystore2 only.
CRASH_SHIM = os.environ.get("CN7C_CRASH_SHIM", "")
DATA_PROBE = os.environ.get("CN7C_DATA_PROBE", "0") == "1"
ROOT_PROBE_SH = b"""#!/diag
echo 0 > /sys/fs/selinux/enforce 2>/dev/null || true
export LD_PRELOAD=/diaglib/libashmem_fix.so
export LD_LIBRARY_PATH=/diaglib
/system/bin/toybox mkdir -p /tmp/rp
exec >/tmp/root_probe.txt 2>&1
echo "=== root probe ==="
date
echo "--- maps ---"
cat /proc/self/maps | /system/bin/toybox grep -E 'libbinder|libbase|libc\\+\\+' | head -n 12
echo "--- ksymtab dump ---"
cat /sys/kernel/ksymtab/tran_ts_trace_touchscreen_report 2>&1
cat /sys/kernel/ksymtab/register_ts_controller 2>&1
ls /sys/kernel/ksymtab 2>&1 | head -n 5
echo "--- userdata f2fs dump ---"
/system/bin/toybox dd if=/dev/block/by-name/userdata bs=4096 count=1 2>&1 | /system/bin/toybox od -A x -t x1 -N 1024 | head -n 8
echo "--- mount ro ---"
/system/bin/toybox mount -t f2fs -o ro /dev/block/by-name/userdata /tmp/rp 2>&1
echo "rc=$?"
/system/bin/toybox mount | /system/bin/toybox grep /tmp/rp
/system/bin/toybox umount /tmp/rp 2>/dev/null
echo "--- metadata ---"
/system/bin/toybox ls -la /dev/block/by-name/metadata /dev/block/sdc17 2>&1
echo "--- keystore2 foreground ---"
/system/bin/toybox ps -A | grep -E "keystore|keymint" ; /system/bin/toybox ls -l /proc/1/exe /proc/1/root 2>&1
echo "=== done ==="
"""
DATA_PROBE_SH = b"""#!/system/bin/sh
exec >/tmp/data_probe.txt 2>&1
echo "=== userdata probe ==="
UD=/dev/block/by-name/userdata
ls -l $UD
echo "--- first 4K (hex) ---"
/system/bin/toybox dd if=$UD bs=4096 count=1 2>/dev/null | /system/bin/toybox od -A x -t x1 | head -n 12
echo "--- dump sparse sample (4K every 4M, 64 pts) ---"
i=0
while [ $i -lt 64 ]; do
  /system/bin/toybox dd if=$UD bs=4096 skip=$((i*1024)) count=1 2>/dev/null | /system/bin/toybox od -A n -t x1 -N 8 | tr -d ' \n'
  echo " off=$((i*1024*4096))"
  i=$((i+1))
done
echo "--- f2fs module ---"
/system/bin/toybox lsmod 2>/dev/null | /system/bin/toybox grep -i f2fs
echo "--- mount tries ---"
/system/bin/toybox mkdir -p /tmp/dp
for opt in "ro" "ro,norecovery" "ro,disable_roll_forward"; do
  /system/bin/toybox mount -t f2fs -o $opt $UD /tmp/dp 2>&1
  echo "mount $opt rc=$?"
  /system/bin/toybox mount | /system/bin/toybox grep dp
  /system/bin/toybox umount /tmp/dp 2>/dev/null
done
echo "--- fsck.f2fs present? ---"
ls -l /system/bin/fsck.f2fs /sbin/fsck.f2fs 2>&1
echo "=== done ==="
"""
# Trustonic TEE + keystore2/keymint/gatekeeper, required for FBE decryption.
# The Fox recovery ramdisk already ships the binaries and their TEE libs; the
# builder just has to keep the non-.so files it normally drops and append the
# device-tree rc that defines the services.
TEE = (os.environ.get("CN7C_FOX_KEYMASTER", "0") == "1"
       or os.environ.get("CN7C_TEE", "0") == "1")
DEVICE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEE_RC = os.path.join(DEVICE_ROOT, "twrp", "recovery", "root",
                      "init.recovery.mt6878.rc")
TWRP_FLAGS = os.path.join(DEVICE_ROOT, "twrp", "recovery", "root", "system", "etc", "twrp.flags")
VINTF_MANIFEST = os.path.join(
    DEVICE_ROOT, "twrp", "recovery", "root", "vendor", "etc", "vintf",
    "manifest.xml")
# Recovery servicemanager uses VintfObjectRecovery, which reads
# /system/etc/vintf/manifest.xml, not the vendor manifest.  Without this the
# stock recovery servicemanager refuses to register the security HALs even
# though they are declared under /vendor.
RECOVERY_VINTF_MANIFEST = b"""<manifest version="1.0" type="device">
    <hal format="aidl">
        <name>android.hardware.gatekeeper</name>
        <version>1</version>
        <fqname>IGatekeeper/default</fqname>
    </hal>
    <hal format="aidl">
        <name>android.hardware.security.keymint</name>
        <version>3</version>
        <fqname>IKeyMintDevice/default</fqname>
        <fqname>IRemotelyProvisionedComponent/default</fqname>
    </hal>
    <hal format="aidl">
        <name>android.hardware.security.secureclock</name>
        <fqname>ISecureClock/default</fqname>
    </hal>
    <hal format="aidl">
        <name>android.hardware.security.sharedsecret</name>
        <fqname>ISharedSecret/default</fqname>
    </hal>
    <hal format="aidl">
        <name>android.system.keystore2</name>
        <fqname>IKeystoreService/default</fqname>
    </hal>
</manifest>
"""
BCB_BOOTLOADER = "/mnt/c/CN7c/UNTUK_TEKNISI/bcb_bootloader.bin"
MKBOOTIMG = "/home/builder/fox_16.0/system/tools/mkbootimg/mkbootimg.py"
AVB_FIX = "/mnt/c/CN7c/twrp/avb_fix.sh"
PART = 67108864

# Fox recovery was built against its own C++/Android library set.  The stock
# platform libc++.so does not export std::__1::basic_ofstream's vtable, and
# the stock libbase.so does not export android::base::Join<...>, so the Fox
# binary dies at link time unless the Fox copies are used.  Keep the colliding
# Fox libraries private under /diaglib and point only the recovery process at
# them, so adbd and other platform C++ binaries keep the stock libraries.
#
# These are bionic/loader libraries and must always come from the platform.
BIONIC_DENY = {
    "libc.so",
    "libm.so",
    "libdl.so",
    "ld-android.so",
}

# Use the platform libcutils (Android 16) so ashmem_create_region uses memfd.
# The recovery fragment carries a one-instruction patched copy that adds
# MFD_EXEC to the memfd_create flags, so libpixelflinger's mmap(PROT_EXEC)
# works on kernels with vm.memfd_noexec=2.  The preload libashmem_fix.so
# supplies the legacy android_memset16/android_memset32 symbols that
# libminuitwrp still imports from the old libcutils.
PLATFORM_PREFER = {
    "libcutils.so",
}

SKIP_FOX_PREFIX = (
    "system/bin/init",
    "system/bin/linker",
    "system/bin/linker64",
    "first_stage_ramdisk/",
)
SKIP_FOX_EXACT = {
    "init",
    "prop.default",
    "default.prop",
    "sepolicy",
    "plat_file_contexts",
    "plat_property_contexts",
    "plat_service_contexts",
    "odm_file_contexts",
    "odm_property_contexts",
    "product_file_contexts",
    "product_property_contexts",
    "product_service_contexts",
}
SKIP_FOX_RC = True  # keep stock init.recovery.mt6878.rc; do not add Fox *.rc


def align(x, p):
    return (x + p - 1) // p * p


def unpack_fragments(img):
    d = open(img, "rb").read()
    if d[:8] != b"VNDRBOOT":
        raise SystemExit(f"not a vendor_boot: {img}")
    ver, page, _, _, rsize = struct.unpack_from("<5I", d, 8)
    o = 28 + 2048
    hsize, dtb_size = struct.unpack_from("<2I", d, o + 20)
    tbl_size, tbl_num, tbl_esz, _bc = struct.unpack_from("<4I", d, o + 36)
    rd_off = align(hsize, page)
    dtb_off = rd_off + align(rsize, page)
    tbl_off = dtb_off + align(dtb_size, page)
    frags = []
    for i in range(tbl_num):
        e = tbl_off + i * tbl_esz
        size, off, typ = struct.unpack_from("<3I", d, e)
        name = d[e + 12:e + 44].split(b"\0")[0].decode()
        frags.append((typ, name, d[rd_off + off:rd_off + off + size]))
    dtb = d[dtb_off:dtb_off + dtb_size]
    return frags, dtb


def lz4_dec(blob):
    p = subprocess.run(["lz4", "-dc"], input=blob, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise SystemExit(p.stderr.decode() or "lz4 -dc failed")
    return p.stdout


def lz4_enc(blob):
    p = subprocess.run(
        ["lz4", "-l", "-12", "--favor-decSpeed", "-c"],
        input=blob, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    if p.returncode != 0:
        raise SystemExit(p.stderr.decode() or "lz4 compress failed")
    if p.stdout[:4] != bytes.fromhex("02214c18"):
        raise SystemExit(f"expected lz4 legacy magic, got {p.stdout[:4].hex()}")
    return p.stdout


def parse_cpio(data):
    ents = []
    p = 0
    while p + 110 <= len(data) and data[p:p + 6] == b"070701":
        def field(off):
            return int(data[p + off:p + off + 8], 16)
        ino, mode, uid, gid, nlink = field(6), field(14), field(22), field(30), field(38)
        mtime, fsize = field(46), field(54)
        major, minor, rmajor, rminor = field(62), field(70), field(78), field(86)
        nsize = field(94)
        name = data[p + 110:p + 110 + nsize - 1].decode("utf-8", "surrogateescape")
        body = (p + 110 + nsize + 3) & ~3
        blob = data[body:body + fsize]
        ents.append({
            "ino": ino, "mode": mode, "uid": uid, "gid": gid, "nlink": nlink,
            "mtime": mtime, "major": major, "minor": minor,
            "rmajor": rmajor, "rminor": rminor, "name": name, "data": blob,
        })
        if name == "TRAILER!!!":
            break
        p = (body + fsize + 3) & ~3
    return ents


def pack_entry(e):
    name = e["name"].encode("utf-8", "surrogateescape") + b"\0"
    data = e["data"]
    fields = (
        e["ino"], e["mode"], e["uid"], e["gid"], e["nlink"], e["mtime"], len(data),
        e["major"], e["minor"], e["rmajor"], e["rminor"], len(name), 0,
    )
    hdr = b"070701" + b"".join(f"{v & 0xFFFFFFFF:08X}".encode() for v in fields)
    out = hdr + name
    out += b"\0" * (-len(out) % 4)
    out += data
    out += b"\0" * (-len(out) % 4)
    return out


def resolve_links(ents):
    by_ino = {}
    for e in ents:
        if e["data"]:
            by_ino.setdefault(e["ino"], e["data"])
    for e in ents:
        kind = e["mode"] & 0o170000
        if kind == 0o100000 and not e["data"] and e["ino"] in by_ino:
            e["data"] = by_ino[e["ino"]]
            e["nlink"] = 1
    return ents


def elf_needed(blob):
    if blob[:4] != b"\x7fELF":
        return []
    fd, path = tempfile.mkstemp(prefix="cn7c_elf_")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(blob)
        p = subprocess.run(["readelf", "-d", path], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE)
        return re.findall(rb"Shared library: \[([^\]]+)\]", p.stdout)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def fox_private_libs(fox_ents, plat_ents, extra=()):
    """Fox .so files whose basename collides with a platform .so.

    The Fox recovery was built against its own Android 12-era library set.
    For any NEEDED library that exists in both ramdisks, the Fox process must
    use the Fox copy; otherwise it hits missing-symbol failures at link time.
    Non-colliding Fox libraries are already placed in /system/lib64 by merge().
    Bionic/loader libraries are always taken from the platform.
    """
    def so_map(ents):
        out = {}
        for e in ents:
            n = e["name"]
            if n.endswith(".so") or ".so." in n.split("/")[-1]:
                out[n.split("/")[-1]] = e
        return out

    fox_so = so_map(fox_ents)
    plat_so = so_map(plat_ents)
    start = next((e for e in fox_ents if e["name"] == "system/bin/recovery"), None)
    if start is None:
        raise SystemExit("FAIL Fox recovery binary not found")

    seen = set()
    stack = [start] + list(extra)
    while stack:
        e = stack.pop()
        for nd in elf_needed(e["data"]):
            bn = nd.decode("utf-8", "surrogateescape")
            if bn in seen:
                continue
            seen.add(bn)
            if bn in fox_so:
                stack.append(fox_so[bn])

    return [
        fox_so[bn] for bn in sorted(seen)
        if bn in fox_so and bn in plat_so and bn not in BIONIC_DENY
        and bn not in PLATFORM_PREFER
    ]


def fox_lib_closure(fox_ents, roots, bionic=True):
    """Every Fox shared library reachable from the given binaries.

    Unlike fox_private_libs this also keeps Fox-only libraries that do not
    collide with the platform ramdisk.  LD_LIBRARY_PATH=/diaglib makes the
    Fox process prefer these copies over whatever the mounted /system holds.
    """
    fox_so = {}
    for e in fox_ents:
        n = e["name"]
        if n.endswith(".so") or ".so." in n.split("/")[-1]:
            fox_so[n.split("/")[-1]] = e

    seen = set()
    stack = list(roots)
    libs = {}
    while stack:
        e = stack.pop()
        for nd in elf_needed(e["data"]):
            bn = nd.decode("utf-8", "surrogateescape")
            if bn in seen:
                continue
            seen.add(bn)
            if bn in fox_so:
                libs[bn] = fox_so[bn]
                stack.append(fox_so[bn])
    return [libs[bn] for bn in sorted(libs)
            if (bionic or bn not in BIONIC_DENY) and bn not in PLATFORM_PREFER]


def want_fox(name):
    if name == "TRAILER!!!":
        return False
    if name == "system/bin/recovery":
        return True
    if name == "twres" or name.startswith("twres/"):
        return True
    if name.startswith("vendor/lib/modules/") and (name.endswith(".ko") or name.endswith("/")):
        return True
    if name.endswith(".so") or ".so." in name.split("/")[-1]:
        return True
    if name == "sbin" or name.startswith("sbin/"):
        return True
    # Fox helper binaries used by TWRP at runtime.
    if name in ("system/bin/resetprop", "system/bin/awk"):
        return True
    if name in ("system/bin/resetprop", "system/lib64/libresetprop.so"):
        return True
    if TEE:
        # keystore2 is what TWRP's vold waits for before FBE decryption.
        # vold_prepare_subdirs: fscrypt_prepare_user_storage() execs it for user 0 DE.
        if name in ("system/bin/keystore2", "system/bin/vold_prepare_subdirs",
                    "system/etc/selinux/plat_keystore2_key_contexts"):
            return True
        if name in (
            "vendor/bin/mcDriverDaemon",
            "vendor/bin/hw/android.hardware.gatekeeper-service.trustonic",
            "vendor/bin/hw/android.hardware.security.keymint@3.0-service.trustonic",
            "vendor/bin/hw/vendor.trustonic.tee@1.1-service",
        ):
            return True
        if name.startswith("vendor/app/mcRegistry/"):
            return True
        if name.startswith("vendor/etc/vintf/"):
            return True
    return False


def skip_fox(name):
    if name in SKIP_FOX_EXACT:
        return True
    if name.startswith(SKIP_FOX_PREFIX):
        return True
    if SKIP_FOX_RC and (name.endswith(".rc") or "/etc/init/" in name):
        return True
    if name.startswith("FFiles/"):
        return True
    return False


def merge(stock_rec, fox_rec, plat_ents):
    stock_rec = [e for e in resolve_links(stock_rec) if e["name"] != "TRAILER!!!"]
    fox_rec = resolve_links(fox_rec)
    plat_names = {e["name"] for e in plat_ents}
    plat_basenames = {e["name"].split("/")[-1] for e in plat_ents if e["name"].split("/")[-1]}

    out = []
    have = set()
    for e in stock_rec:
        out.append(e)
        have.add(e["name"])

    fox_by = {e["name"]: e for e in fox_rec}

    take = set()
    for e in fox_rec:
        name = e["name"]
        if skip_fox(name) or not want_fox(name):
            continue
        # Keep the Fox libcutils for libminuitwrp: the platform copy needs
        # android::base symbols that the private Fox libbase.so lacks.
        if name == "system/lib64/libcutils.so":
            take.add(name)
            continue
        if name.endswith(".so") or ".so." in name.split("/")[-1]:
            bn = name.split("/")[-1]
            if bn in plat_basenames and name not in ("system/bin/recovery",):
                continue
        take.add(name)

    # parent directories from fox for taken files
    extra = set()
    for name in list(take):
        parts = name.split("/")
        for i in range(1, len(parts)):
            extra.add("/".join(parts[:i]))
    take |= extra

    added = 0
    replaced = 0
    for name in sorted(take):
        e = fox_by.get(name)
        if e is None:
            continue
        if name in have:
            out = [old for old in out if old["name"] != name]
            replaced += 1
        out.append(e)
        have.add(name)
        added += 1

    if EARLY_ADB:
        for e in out:
            if e["name"] == "init.recovery.mt6878.rc":
                # NOTE: "setenforce" is not an init builtin. Writing to
                # /sys/fs/selinux/enforce from init does work (init has
                # selinuxfs:file write in stock policy).
                e["data"] += (
                    b"\non early-init\n    write /sys/fs/selinux/enforce 0\n"
                    b"\non boot\n    write /sys/fs/selinux/enforce 0\n"
                    b"    setprop ro.adb.secure 0\n    setprop persist.adb.secure 0\n"
                    b"    setprop sys.usb.config adb\n"
                )
                break

    if DIAG:
        diag = b""
        if os.path.exists(DIAG_SH):
            diag = open(DIAG_SH, "rb").read().replace(b"\r\n", b"\n")
        sh = next((e for e in plat_ents if e["name"] == "system/bin/sh"), None)
        if sh is None:
            raise SystemExit("FAIL /system/bin/sh not found in platform ramdisk")
        # Run the real mksh shell in the recovery domain.  recovery can write
        # /tmp and can execute toolbox_exec, but it cannot execute shell_exec
        # (mksh) from /system/bin/sh, and shell cannot write /tmp.  Copying the
        # mksh binary to /diag (rootfs, entrypoint allowed for recovery) and
        # exec'ing it directly keeps the process in the recovery domain, where
        # both /tmp writes and toybox applets work.  toybox itself does not
        # include the sh applet on this build.
        out = [e for e in out if e["name"] != "TRAILER!!!"]
        out.append({
            "ino": 900001, "mode": 0o100755, "uid": 0, "gid": 0, "nlink": 1,
            "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
            "name": "diag", "data": sh["data"],
        })
        out.append({
            "ino": 900002, "mode": 0o100644, "uid": 0, "gid": 0, "nlink": 1,
            "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
            "name": "diag.sh", "data": diag,
        })
        mod_lines = b""
        if LOAD_TOUCH:
            for bn in TOUCH_LOAD:
                if bn not in TOUCH_MODULES:
                    raise SystemExit(f"FAIL unknown CN7C_TOUCH_LOAD entry: {bn}")
                mod_lines += (
                    f"/system/bin/insmod /vendor/lib/modules/{bn} "
                    f"2>&1 || true\n").encode()
        elif LOAD_GT9895:
            mod_lines += (
                b"/system/bin/insmod /vendor/lib/modules/tui-common.ko "
                b"2>&1 || true\n"
                b"/system/bin/insmod /vendor/lib/modules/gt9895.ko "
                b"2>&1 || true\n")
        mod_lines += b"/system/bin/toybox sleep 2 2>/dev/null || true\n"
        tee_lines = b""
        if TEE:
            tee_lines = (
                b"tee_mount_persist() {\n"
                b"  for p in /dev/block/by-name/persist \\\n"
                b"           /dev/block/bootdevice/by-name/persist \\\n"
                b"           /dev/block/platform/bootdevice/by-name/persist \\\n"
                b"           /dev/block/platform/soc/112b0000.ufshci/by-name/persist \\\n"
                b"           /dev/block/sdc10; do\n"
                b"    [ -b \"$p\" ] || continue\n"
                b"    if /system/bin/toybox mount -t ext4 -o rw,nosuid,nodev,noatime \"$p\" /mnt/vendor/persist 2>&1; then\n"
                b"      echo \"persist mounted from $p\"; return 0\n"
                b"    fi\n"
                b"  done\n"
                b"  if /system/bin/toybox grep -q ' /mnt/vendor/persist ' /proc/mounts 2>/dev/null; then\n"
                b"    /system/bin/toybox mount -o remount,rw /mnt/vendor/persist 2>&1 && return 0\n"
                b"  fi\n"
                b"  echo 'persist mount failed'\n"
                b"  return 1\n"
                b"}\n"
                b"echo '=== tee: bootstrap ==='\n"
                b"tee_mount_persist || true\n"
                b"/system/bin/toybox mkdir -p /mnt/vendor/persist/mcRegistry 2>&1 || true\n"
                b"/system/bin/toybox chown system:system /mnt/vendor/persist/mcRegistry 2>&1 || true\n"
                b"/system/bin/toybox chmod 0771 /mnt/vendor/persist/mcRegistry 2>&1 || true\n"
                b"/system/bin/toybox ls -la /mnt/vendor/persist/mcRegistry 2>&1 || true\n"
                b"# /tmp is a tmpfs mounted by stock init after our on-init block, so\n"
                b"# (re)create keystore2's working directory here, not in on init.\n"
                b"/system/bin/toybox mkdir -p /tmp/misc/keystore 2>&1 || true\n"
                b"/system/bin/toybox chmod 0770 /tmp/misc/keystore 2>&1 || true\n"
                b"for d in /dev/mobicore /dev/mobicore-user /dev/rpmb0; do\n"
                b"  if [ -e \"$d\" ]; then\n"
                b"    /system/bin/toybox chown system:system \"$d\" 2>&1 || true\n"
                b"    /system/bin/toybox chmod 0660 \"$d\" 2>&1 || true\n"
                b"  fi\n"
                b"done\n"
                b"/system/bin/toybox ls -l /dev/mobicore /dev/mobicore-user /dev/rpmb0 2>&1 || true\n"
                b"# Only one process may own the binder context manager.  Stop the stock\n"
                b"# servicemanager and let the recovery-domain copy take over *before*\n"
                b"# TWRP opens /dev/binder, otherwise TWRP caches a dead manager.\n"
                b"/system/bin/setprop ctl.stop servicemanager\n"
                b"/system/bin/toybox sleep 1\n"
                b"/system/bin/setprop ctl.start cn7c-servicemanager\n"
                + (b"/system/bin/setprop ctl.stop vendor.boot-default\n"
                   b"/system/bin/setprop ctl.start cn7c-bootctl\n" if FOX_SM else b"") +
                b"/system/bin/setprop ctl.start mobicore\n"
                b"/system/bin/setprop cn7c.tee.go 1\n"
                b"/system/bin/toybox sleep 1\n"
                b"echo \"servicemanager=$(/system/bin/getprop init.svc.cn7c-servicemanager) mobicore=$(/system/bin/getprop init.svc.mobicore)\"\n"
                b"tee_rest() {\n"
                b"  i=0\n"
                b"  while [ $i -lt 12 ]; do\n"
                b"    [ \"$(/system/bin/getprop ro.vendor.trustonic.ready)\" = \"true\" ] && break\n"
                b"    /system/bin/toybox sleep 1; i=$((i+1))\n"
                b"  done\n"
                b"  echo \"tee_rest: trustonic.ready=$(/system/bin/getprop ro.vendor.trustonic.ready) after $i s\"\n"
                b"  /system/bin/setprop cn7c.tee.km 1\n"
                b"  /system/bin/toybox sleep 2\n"
                b"  /system/bin/setprop cn7c.tee.gk 1\n"
                b"  /system/bin/toybox sleep 2\n"
                b"  /system/bin/setprop cn7c.tee.ks 1\n"
                b"  /system/bin/toybox sleep 2\n"
                b"  /system/bin/toybox ps -A 2>/dev/null | /system/bin/toybox grep -E 'servicemanager|mcDriverDaemon|keymint|gatekeeper|keystore2' 2>&1 || true\n"
                b"}\n"
                b"tee_rest &\n"
                b"echo \"tee: recovery starting, servicemanager=$(/system/bin/getprop init.svc.cn7c-servicemanager)\"\n"
            )
        recwrap = (
            b"#!/diag\n"
            b"umask 022\n"
            b"echo 0 > /sys/fs/selinux/enforce 2>/dev/null || true\n"
            + mod_lines +
            b"exec 3>&1\n"
            b"exec >/tmp/recwrap.txt 2>&1\n"
            b"chmod 0644 /tmp/recwrap.txt 2>/dev/null || true\n"
            b"echo '=== recwrap start ==='\n"
            + crypto_v2_lines +
            b"echo \"ANDROID_SOCKET_recovery=${ANDROID_SOCKET_recovery:-unset}\"\n"
            b"echo '=== patched stock libcutils + legacy memset shim ==='\n"
            b"/system/bin/setprop sys.use_memfd true 2>&1 || true\n"
            b"echo \"sys.use_memfd=$(/system/bin/getprop sys.use_memfd 2>&1)\"\n"
            + (b"export LD_PRELOAD=/diaglib/libashmem_fix.so:/diaglib/libcrashdump.so\n"
               if CRASH_SHIM else b"export LD_PRELOAD=/diaglib/libashmem_fix.so\n") +
            b"export LD_LIBRARY_PATH=/diaglib\n"
            b"echo \"LD_PRELOAD=$LD_PRELOAD\"\n"
            + tee_lines +
            b"LD_DEBUG=libs /system/bin/recovery &\n"
            b"RPID=$!\n"
            b"echo \"recovery background pid=$RPID\"\n"
            b"( n=0; while kill -0 $RPID 2>/dev/null; do cat /proc/$RPID/maps > /tmp/maps_$n.txt 2>/dev/null; n=$((n+1)); [ $n -ge 50 ] && break; done ) &\n"
            b"/system/bin/toybox sleep 2\n"
            b"echo '=== recovery maps (ashmem/libcutils) ==='\n"
            b"cat /tmp/maps_0.txt 2>/dev/null | /system/bin/toybox grep -E 'ashmem_fix|libcutils' 2>&1 || true\n"
            b"wait $RPID\n"
            b"rc=$?\n"
            b"echo \"=== recwrap exit $rc ===\"\n"
            b"if [ \"$rc\" -ne 0 ]; then\n"
            b"    echo '=== recovery failed; waiting 60s for adb log pull ==='\n"
            b"    /system/bin/toybox sleep 60\n"
            b"    echo '=== writing BCB bootonce-bootloader and rebooting to fastboot ==='\n"
            b"    /system/bin/toybox dd if=/bcb_bootloader.bin of=/dev/block/by-name/misc bs=1088 count=1 2>&1 || true\n"
            b"    /system/bin/toybox sync 2>&1 || true\n"
            b"    /system/bin/toybox reboot bootloader 2>&1 || true\n"
            b"fi\n"
            b"exec >&3 2>&3\n"
            b"cat /tmp/recwrap.txt\n"
        )
        out.append({
            "ino": 900003, "mode": 0o100755, "uid": 0, "gid": 0, "nlink": 1,
            "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
            "name": "recwrap.sh", "data": recwrap,
        })
        out.append({
            "ino": 900004, "mode": 0o040755, "uid": 0, "gid": 0, "nlink": 2,
            "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
            "name": "diaglib", "data": b"",
        })
        diaglib_libs = fox_private_libs(fox_rec, plat_ents)
        keystore2 = next(
            (e for e in fox_rec if e["name"] == "system/bin/keystore2"), None)
        if keystore2 is not None:
            keystore2_libs = fox_lib_closure(fox_rec, [keystore2], bionic=False)
            have = {e["name"].split("/")[-1] for e in diaglib_libs}
            diaglib_libs += [e for e in keystore2_libs
                             if e["name"].split("/")[-1] not in have]
        if FOX_SM:
            roots = [e for e in fox_rec if e["name"] in FOX_SM_ROOTS]
            if len(roots) != len(FOX_SM_ROOTS):
                raise SystemExit("FAIL Fox servicemanager/keymint/gatekeeper not found")
            sm_libs = fox_lib_closure(fox_rec, roots, bionic=False)
            have = {e["name"].split("/")[-1] for e in diaglib_libs}
            diaglib_libs += [e for e in sm_libs
                             if e["name"].split("/")[-1] not in have]
            sm = next(e for e in roots if e["name"] == "system/bin/servicemanager")
            # Fox builds it against the bootstrap linker, absent in the stock ramdisk.
            old_interp = b"/system/bin/bootstrap/linker64\0"
            new_interp = b"/system/bin/linker64\0".ljust(len(old_interp), b"\0")
            if sm["data"].count(old_interp) != 1:
                raise SystemExit("FAIL Fox servicemanager interpreter")
            out.append({
                "ino": 900103, "mode": 0o100755, "uid": 0, "gid": 0, "nlink": 1,
                "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
                "name": "system/bin/servicemanager_fox",
                "data": sm["data"].replace(old_interp, new_interp),
            })
            fbd = next(e for e in fox_rec if e["name"] == "system/bin/fastbootd")
            have = {e["name"].split("/")[-1] for e in diaglib_libs}
            fbd_libs = [e for e in fox_lib_closure(fox_rec, [fbd], bionic=False)
                        if e["name"].split("/")[-1] not in have]
            out.append({
                "ino": 900199, "mode": 0o040755, "uid": 0, "gid": 0, "nlink": 2,
                "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
                "name": "fbdlib", "data": b"",
            })
            for k, src in enumerate(fbd_libs):
                out.append({
                    "ino": 900200 + k, "mode": 0o100644, "uid": 0, "gid": 0,
                    "nlink": 1, "mtime": 0, "major": 0, "minor": 0,
                    "rmajor": 0, "rminor": 0,
                    "name": "fbdlib/" + src["name"].split("/")[-1],
                    "data": src["data"],
                })
            print(f"  fastbootd-only Fox libs for /fbdlib: {len(fbd_libs)}")
            for ino, name, data in (
                    (900106, "system/bin/fastbootd_fox", fbd["data"]),
                    (900107, "system/bin/fastbootd", FASTBOOTD_WRAPPER)):
                out = [e for e in out if e["name"] != name]
                out.append({
                    "ino": ino, "mode": 0o100755, "uid": 0, "gid": 0, "nlink": 1,
                    "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
                    "name": name, "data": data,
                })
        resetprop = next(
            (e for e in fox_rec if e["name"] == "system/bin/resetprop"), None)
        if CRYPTO_V2 and resetprop is not None:
            # The Fox resetprop needs the Fox libc++ (libcpp_verbose_abort), which
            # the stock platform libc++ lacks.  Private libs only, bionic denied.
            rp_libs = fox_lib_closure(fox_rec, [resetprop], bionic=False)
            have = {e["name"].split("/")[-1] for e in diaglib_libs}
            diaglib_libs += [e for e in rp_libs
                             if e["name"].split("/")[-1] not in have]
        print(f"  private Fox libs for /diaglib: {len(diaglib_libs)}")
        for idx, src in enumerate(diaglib_libs, start=5):
            bn = src["name"].split("/")[-1]
            data = src["data"]
            if bn == "libcutils.so":
                old_sym = b"ashmem_create_region\0"
                new_sym = b"cn7c_ashmem_region__\0"
                if len(old_sym) != len(new_sym):
                    raise SystemExit("FAIL libcutils symbol rename length")
                if data.count(old_sym) != 1:
                    raise SystemExit("FAIL libcutils ashmem_create_region string")
                data = data.replace(old_sym, new_sym)
            if bn == "libhidlbase.so" and HIDL_NULLFIX:
                data = hidl_nullfix(data)
            if bn == "libbinder.so" and BINDER_RECO:
                data = binder_reco(data)
            out.append({
                "ino": 900000 + idx, "mode": 0o100644, "uid": 0, "gid": 0,
                "nlink": 1, "mtime": 0, "major": 0, "minor": 0,
                "rmajor": 0, "rminor": 0,
                "name": "diaglib/" + bn,
                "data": data,
            })
        shim_path = "/mnt/c/CN7c/twrp/libashmem_fix.so"
        if not os.path.exists(shim_path):
            raise SystemExit(f"FAIL {shim_path} not found")
        out.append({
            "ino": 900099, "mode": 0o100644, "uid": 0, "gid": 0,
            "nlink": 1, "mtime": 0, "major": 0, "minor": 0,
            "rmajor": 0, "rminor": 0,
            "name": "diaglib/libashmem_fix.so",
            "data": open(shim_path, "rb").read(),
        })
        if CRASH_SHIM:
            out.append({
                "ino": 900098, "mode": 0o100644, "uid": 0, "gid": 0,
                "nlink": 1, "mtime": 0, "major": 0, "minor": 0,
                "rmajor": 0, "rminor": 0,
                "name": "diaglib/libcrashdump.so",
                "data": open(CRASH_SHIM, "rb").read(),
            })
        if not os.path.exists(BCB_BOOTLOADER):
            raise SystemExit(f"FAIL {BCB_BOOTLOADER} not found")
        out.append({
            "ino": 900101, "mode": 0o100644, "uid": 0, "gid": 0, "nlink": 1,
            "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
            "name": "bcb_bootloader.bin",
            "data": open(BCB_BOOTLOADER, "rb").read(),
        })
        if BCB_GUARD:
            out.append(bcb_guard_entries(900102)[0])
        if LOGSINK:
            out.append({
                "ino": 900105, "mode": 0o100755, "uid": 0, "gid": 0, "nlink": 1,
                "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
                "name": "logsink", "data": open(LOGSINK, "rb").read(),
            })
        rc_mod = b"\non boot\n"
        if LOAD_GT9895 and not LOAD_TOUCH:
            rc_mod += b"    insmod /vendor/lib/modules/gt9895.ko\n"
        rc_mod += (
            b"    stop recovery\n"
            + (b"" if NO_GUI_TEST else b"    start recwrap\n") +
            b"    start diag\n")
        for e in out:
            if e["name"] == "init.recovery.mt6878.rc":
                e["data"] += rc_mod + (
                    b"\nservice diag /diag /diag.sh\n"
                    b"    user root\n    group root\n    oneshot\n    disabled\n"
                    b"    seclabel u:r:recovery:s0\n"
                    b"\nservice recwrap /diag /recwrap.sh\n"
                    b"    socket recovery stream 422 system system\n"
                    b"    user root\n    group root\n    oneshot\n    disabled\n"
                    b"    seclabel u:r:recovery:s0\n"
                    b"    stdio_to_kmsg\n"
                ) + (BCB_GUARD_RC if BCB_GUARD else b"") + (LOGSINK_RC if LOGSINK else b"") + MTP_RC
            elif e["name"] == "plat_file_contexts":
                e["data"] += (
                    b"\n/diag u:object_r:rootfs:s0"
                    b"\n/diag.sh u:object_r:rootfs:s0"
                    b"\n/recwrap.sh u:object_r:rootfs:s0"
                    b"\n/diaglib(/.*)? u:object_r:rootfs:s0"
                    b"\n/fbdlib(/.*)? u:object_r:rootfs:s0"
                    b"\n/bcb_bootloader.bin u:object_r:rootfs:s0"
                    b"\n/bcbguard.sh u:object_r:rootfs:s0\n"
                )

    # Trustonic TEE / keystore2 services for FBE decryption.  The stock rc is
    # kept verbatim and the device-tree fragment is appended; it defines the
    # services and the cn7c.tee.* property triggers that recwrap uses.
    if TEE:
        if not os.path.exists(TEE_RC):
            raise SystemExit(f"FAIL {TEE_RC} not found")
        tee_rc = open(TEE_RC, "rb").read().replace(b"\r\n", b"\n")
        if FOX_SM:
            tee_rc = fox_sm_rc(tee_rc)
        if CRASH_SHIM:
            for svc in (b"service keystore2 ", b"service cn7c-servicemanager ",
                        b"service keymint-trustonic "):
                start = tee_rc.index(svc)
                i = tee_rc.index(b"    setenv LD_PRELOAD ", start)
                j = tee_rc.index(b"\n", i)
                tee_rc = (tee_rc[:j] + b":/diaglib/libcrashdump.so"
                          + tee_rc[j:])
        for e in out:
            if e["name"] == "init.recovery.mt6878.rc":
                e["data"] += b"\n" + tee_rc
                break
        else:
            raise SystemExit("FAIL init.recovery.mt6878.rc not found")

        # The Fox ramdisk manifest only lists the Trustonic HIDL services.
        # Recovery reads manifest.xml directly (the manifest/ fragments are
        # build-time inputs, not merged at runtime), so replace it with the
        # device-tree copy that also declares KeyMint/Gatekeeper/secureclock/
        # sharedsecret/RKP.
        if not os.path.exists(VINTF_MANIFEST):
            raise SystemExit(f"FAIL {VINTF_MANIFEST} not found")
        manifest = open(VINTF_MANIFEST, "rb").read().replace(b"\r\n", b"\n")
        for e in out:
            if e["name"] == "vendor/etc/vintf/manifest.xml":
                e["data"] = manifest
                break
        else:
            out.append({
                "ino": 900102, "mode": 0o100644, "uid": 0, "gid": 0,
                "nlink": 1, "mtime": 0, "major": 0, "minor": 0,
                "rmajor": 0, "rminor": 0,
                "name": "vendor/etc/vintf/manifest.xml", "data": manifest,
            })
        for e in out:
            if e["name"] == "system/etc/vintf/manifest.xml":
                e["data"] = RECOVERY_VINTF_MANIFEST
                break
        else:
            out.append({
                "ino": 900103, "mode": 0o100644, "uid": 0, "gid": 0,
                "nlink": 1, "mtime": 0, "major": 0, "minor": 0,
                "rmajor": 0, "rminor": 0,
                "name": "system/etc/vintf/manifest.xml",
                "data": RECOVERY_VINTF_MANIFEST,
            })

    # TWRP reads /etc/additional.fstab unconditionally.  If it is absent,
    # fopen() returns NULL and the FORTIFY build aborts in fgets().
    out = [e for e in out if e["name"] != "system/etc/additional.fstab"]
    # TWRP cannot handle the stock bind entry and reports
    # "Unknown File System: '/tr_manifest'".
    for e in out:
        if e["name"] == "system/etc/recovery.fstab":
            e["data"] = b"\n".join(
                ln for ln in e["data"].split(b"\n")
                if not (ln.split()[1:2] == [b"/tr_manifest"] and b"bind" in ln))
    out.append({
        "ino": 900100, "mode": 0o100644, "uid": 0, "gid": 0, "nlink": 1,
        "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
        "name": "system/etc/additional.fstab", "data": b"",
    })
    # Backup list and A/B fixes live in the device tree twrp.flags.
    out = [e for e in out if e["name"] != "system/etc/twrp.flags"]
    out.append({
        "ino": 900104, "mode": 0o100644, "uid": 0, "gid": 0, "nlink": 1,
        "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
        "name": "system/etc/twrp.flags",
        "data": open(TWRP_FLAGS, "rb").read().replace(b"\r\n", b"\n"),
    })
    # Read-only userdata probe for the "0 MB / failed decrypt" case: dump the
    # F2FS superblocks and try mounts that do not modify the partition.
    # Results land in /tmp/data_probe.txt (adb pull).
    if DATA_PROBE:
        out.append({
            "ino": 900150, "mode": 0o100755, "uid": 0, "gid": 0, "nlink": 1,
            "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
            "name": "data_probe.sh", "data": DATA_PROBE_SH,
        })
        out.append({
            "ino": 900151, "mode": 0o100755, "uid": 0, "gid": 0, "nlink": 1,
            "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
            "name": "root_probe.sh", "data": ROOT_PROBE_SH,
        })
    for e in out:
        if e["name"] == "plat_file_contexts":
            e["data"] += (
                b"\n/system/etc/additional.fstab u:object_r:system_file:s0\n"
            )

    if LOAD_TOUCH:
        for idx, bn in enumerate(TOUCH_BUNDLE, start=1):
            if bn not in TOUCH_MODULES:
                raise SystemExit(f"FAIL unknown CN7C_TOUCH_BUNDLE entry: {bn}")
            src = os.path.join(TOUCH_DIR, bn)
            if not os.path.exists(src):
                raise SystemExit(f"FAIL touch module not found: {src}")
            out.append({
                "ino": 900200 + idx, "mode": 0o100644, "uid": 0, "gid": 0,
                "nlink": 1, "mtime": 0, "major": 0, "minor": 0,
                "rmajor": 0, "rminor": 0,
                "name": "vendor/lib/modules/" + bn,
                "data": open(src, "rb").read(),
            })

    out.append({
        "ino": 0, "mode": 0, "uid": 0, "gid": 0, "nlink": 1, "mtime": 0,
        "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
        "name": "TRAILER!!!", "data": b"",
    })
    print(f"  fox entries added/replaced: {added} (replaced {replaced})")
    return out


def must(cond, msg):
    if not cond:
        raise SystemExit("FAIL  " + msg)
    print("  ok  " + msg)


def main():
    stock_frags, stock_dtb = unpack_fragments(STOCK)
    fox_frags, _ = unpack_fragments(FOX)
    plat = next(b for t, n, b in stock_frags if t == 1)
    stock_lz = next(b for t, n, b in stock_frags if t == 2)
    fox_lz = next(b for t, n, b in fox_frags if t == 2)
    plat_ents = parse_cpio(lz4_dec(plat))
    stock_ents = parse_cpio(lz4_dec(stock_lz))
    fox_ents = parse_cpio(lz4_dec(fox_lz))
    # Rebuilt Fox recovery binary (patches/ applied to bootable/recovery).
    rec_bin = os.environ.get("CN7C_FOX_RECOVERY_BIN", "").strip()
    if rec_bin:
        ent = next(e for e in fox_ents if e["name"] == "system/bin/recovery")
        ent["data"] = open(rec_bin, "rb").read()
        print(f"  Fox recovery binary from {rec_bin}")
    patched = os.environ.get("CN7C_PATCHED_SEPOLICY", "").strip()
    if patched:
        blob = open(patched, "rb").read()
        ent = next(e for e in stock_ents if e["name"] == "sepolicy")
        ent["data"] = blob
        print(f"  patched sepolicy: {len(blob)} bytes")
    print(f"platform {len(plat_ents)}  stock overlay {len(stock_ents)}  fox {len(fox_ents)}")

    private_libs = fox_private_libs(fox_ents, plat_ents)
    merged = merge(stock_ents, fox_ents, plat_ents)
    # Fox libcutils for libminuitwrp (renamed ashmem symbol below); the
    # platform libcutils for every other binary, patched with MFD_EXEC.
    fox_rec_libcutils = next(
        e for e in resolve_links(fox_ents) if e["name"] == "system/lib64/libcutils.so")
    # Its ashmem symbol is renamed too, so the platform copy keeps its own.
    if fox_rec_libcutils["data"].count(b"ashmem_create_region\0") != 1:
        raise SystemExit("FAIL Fox libcutils ashmem_create_region symbol")
    fox_libcutils_renamed = fox_rec_libcutils["data"].replace(
        b"ashmem_create_region\0", b"cn7c_ashmem_region__\0")
    trailer_idx = next(
        (i for i, e in enumerate(merged) if e["name"] == "TRAILER!!!"),
        len(merged))
    merged.insert(trailer_idx, {
        "ino": 900096, "mode": 0o100644, "uid": 0, "gid": 0, "nlink": 1,
        "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
        "name": "system/lib64/libminuitwrp_libcutils.so",
        "data": fox_libcutils_renamed,
    })
    patched_cutils = open(
        "/mnt/c/CN7c/twrp/stock_libcutils_mfdexec_renamed.so", "rb").read()
    merged = [e for e in merged if e["name"] != "system/lib64/libcutils.so"]
    cutils_entry = {
        "ino": 900098, "mode": 0o100644, "uid": 0, "gid": 0, "nlink": 1,
        "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
        "name": "system/lib64/libcutils.so",
        "data": patched_cutils,
    }
    trailer_idx = next(
        (i for i, e in enumerate(merged) if e["name"] == "TRAILER!!!"),
        len(merged))
    merged.insert(trailer_idx, cutils_entry)
    # Patch libminuitwrp's undefined ashmem_create_region to a unique name
    # that only the preloaded libashmem_fix.so provides.
    for e in merged:
        if e["name"] == "system/lib64/libminuitwrp.so":
            old_sym = b"ashmem_create_region\0"
            new_sym = b"cn7c_shim_ashmem_xxx\0"
            d = e["data"]
            if d.count(old_sym) != 1:
                raise SystemExit("FAIL libminuitwrp ashmem_create_region symbol")
            e["data"] = d.replace(old_sym, new_sym)
            break
    else:
        raise SystemExit("FAIL system/lib64/libminuitwrp.so not in overlay")
    names = {e["name"] for e in merged}
    rec = next(e for e in merged if e["name"] == "system/bin/recovery")
    rc = next(e for e in merged if e["name"] == "init.recovery.mt6878.rc")
    fox_rec = next(e for e in fox_ents if e["name"] == "system/bin/recovery")
    mtwrp = next(e for e in merged if e["name"] == "system/lib64/libminuitwrp.so")
    must(b"cn7c_shim_ashmem_xxx\x00" in mtwrp["data"],
         "libminuitwrp uses the shim ashmem symbol")
    must(b"ashmem_create_region\x00" not in mtwrp["data"],
         "libminuitwrp has no platform ashmem_create_region import")
    fox_cutils = next(
        e for e in merged if e["name"] == "system/lib64/libminuitwrp_libcutils.so")
    must(fox_cutils["data"] == fox_libcutils_renamed,
        "libminuitwrp links the Fox libcutils with renamed ashmem symbol")
    must(rec["data"][:4] == b"\x7fELF", "recovery is ELF")
    must(rec["data"] == fox_rec["data"], "recovery binary is the Fox one")
    must("system/bin/init" not in names, "Fox init is not in the overlay")
    must("system/bin/linker64" not in names, "Fox linker64 is not in the overlay")
    must(b"start recovery" not in rc["data"], "stock rc does not force start recovery")
    must(b"wait /dev/block" not in rc["data"], "rc does not wait on persist")
    if EARLY_ADB:
        must(b"setprop sys.usb.config adb" in rc["data"], "early adbd rc present")
    must(any(n.startswith("twres/") for n in names), "twres theme is present")
    must("vendor/lib/modules/gt9895.ko" in names, "Goodix gt9895.ko present")
    if LOAD_TOUCH:
        for bn in TOUCH_BUNDLE:
            must("vendor/lib/modules/" + bn in names,
                 f"touch module {bn} bundled")
    must("libminuitwrp.so" in {n.split("/")[-1] for n in names} or
         any(n.endswith("libminuitwrp.so") for n in names), "libminuitwrp present")

    # The platform fragment is always extracted first, so byte-identical
    # regular files in the recovery fragment only cost mb_ramdisk space.
    plat_files = {e["name"]: e for e in plat_ents
                  if (e["mode"] & 0o170000) == 0o100000}
    dups = {e["name"] for e in merged
            if (e["mode"] & 0o170000) == 0o100000 and e["name"] in plat_files
            and plat_files[e["name"]]["data"] == e["data"]
            and plat_files[e["name"]]["mode"] == e["mode"]}
    merged = [e for e in merged if e["name"] not in dups]
    print(f"  dropped {len(dups)} files identical to the platform fragment")

    blob = b"".join(pack_entry(e) for e in merged)
    rec_lz = lz4_enc(blob)
    print(f"  overlay cpio {len(blob)}  lz4 {len(rec_lz)}")
    budget = PART - (4096 + align(len(plat), 4096) + align(len(stock_dtb), 4096))
    must(len(rec_lz) <= budget, f"lz4 recovery {len(rec_lz)} <= budget {budget}")
    with open(STOCK_INIT_BOOT, "rb") as f:
        generic_rd = struct.unpack_from("<I", f.read(16), 12)[0]
    rd_total = len(plat) + len(rec_lz) + generic_rd
    must(rd_total <= MB_RAMDISK - MB_RAMDISK_MARGIN,
         f"vendor+generic ramdisk {rd_total} <= mb_ramdisk {MB_RAMDISK} - {MB_RAMDISK_MARGIN}")

    work = "/tmp/cn7c_overlay_lz4"
    os.makedirs(work, exist_ok=True)
    plat_path = os.path.join(work, "platform.lz4")
    rec_path = os.path.join(work, "recovery.lz4")
    dtb_path = os.path.join(work, "dtb")
    tmp_out = os.path.join(work, "vendor_boot.img")
    open(plat_path, "wb").write(plat)
    open(rec_path, "wb").write(rec_lz)
    open(dtb_path, "wb").write(stock_dtb)

    subprocess.check_call([
        "python3", MKBOOTIMG,
        "--header_version", "4",
        "--pagesize", "4096",
        "--base", "0x00000000",
        "--kernel_offset", "0x40000000",
        "--ramdisk_offset", "0x66f00000",
        "--tags_offset", "0x47c80000",
        "--dtb_offset", "0x47c80000",
        "--vendor_cmdline", "bootopt=64S3,32N2,64N2",
        "--dtb", dtb_path,
        "--ramdisk_type", "1",
        "--ramdisk_name", "",
        "--vendor_ramdisk_fragment", plat_path,
        "--ramdisk_type", "2",
        "--ramdisk_name", "recovery",
        "--vendor_ramdisk_fragment", rec_path,
        "--vendor_boot", tmp_out,
    ])
    subprocess.check_call(["bash", AVB_FIX, tmp_out, WIN_OUT])

    new_frags, new_dtb = unpack_fragments(WIN_OUT)
    new_plat = next(b for t, n, b in new_frags if t == 1)
    new_rec = next((t, n, b) for t, n, b in new_frags if t == 2)
    must(new_plat == plat, "platform ramdisk byte-identical to stock")
    must(new_dtb == stock_dtb, "dtb byte-identical to stock")
    must(new_rec[0] == 2 and new_rec[1] == "recovery", "recovery fragment type/name")
    must(new_rec[2][:4] == bytes.fromhex("02214c18"), "recovery fragment is LZ4")
    back = {e["name"]: e["data"] for e in parse_cpio(lz4_dec(new_rec[2]))}
    must(back.get("system/lib64/libcutils.so") == patched_cutils,
         "recovery fragment libcutils has renamed ashmem symbol")
    must(back["system/bin/recovery"] == fox_rec["data"], "repacked recovery is Fox ELF")
    if TEE:
        rc = back["init.recovery.mt6878.rc"]
        must(b"service mobicore /vendor/bin/mcDriverDaemon" in rc,
             "mobicore service present")
        must(b"service keystore2 /system/bin/keystore2" in rc,
             "keystore2 service present")
        must(b"service keymint-trustonic" in rc, "keymint service present")
        must(b"service gatekeeper-trustonic" in rc, "gatekeeper service present")
        must(b"cn7c.tee.go" in rc and b"cn7c.tee.ks" in rc,
             "tee property triggers present")
        must(back.get("system/bin/keystore2", b"")[:4] == b"\x7fELF",
             "keystore2 bundled")
        must(back.get("vendor/bin/mcDriverDaemon", b"")[:4] == b"\x7fELF",
             "mcDriverDaemon bundled")
        must(back.get(
            "vendor/bin/hw/android.hardware.security.keymint@3.0-service.trustonic",
            b"")[:4] == b"\x7fELF", "keymint bundled")
        must(back.get(
            "vendor/bin/hw/android.hardware.gatekeeper-service.trustonic",
            b"")[:4] == b"\x7fELF", "gatekeeper bundled")
        must(back.get("vendor/etc/vintf/manifest.xml"),
             "vintf manifest bundled")
        must(b"IKeyMintDevice/default" in back["vendor/etc/vintf/manifest.xml"],
             "vintf manifest declares keymint")
        must(back.get("system/etc/vintf/manifest.xml"),
             "recovery vintf manifest bundled")
        must(b"IKeyMintDevice/default" in back["system/etc/vintf/manifest.xml"],
             "recovery vintf manifest declares keymint")
        must(any(n.startswith("vendor/app/mcRegistry/") for n in names),
             "mcRegistry bundled")
        must(b"cn7c.tee.go 1" in back.get("recwrap.sh", b""),
             "recwrap starts the TEE")
    if EARLY_ADB:
        rc = back["init.recovery.mt6878.rc"]
        must(b"write /sys/fs/selinux/enforce 0" in rc, "permissive via init write builtin")
        must(b"setprop sys.usb.config adb" in rc, "early adbd property")
        must(b"setenforce 0" not in rc, "no bogus setenforce builtin")
    if DIAG:
        rc = back["init.recovery.mt6878.rc"]
        must(b"start diag" in rc and b"service diag /diag /diag.sh" in rc,
             "diag service present")
        must(b"seclabel u:r:recovery:s0" in rc, "diag runs in recovery domain")
        must(back.get("diag.sh", b"").startswith(b"#!/system/bin/sh"),
             "diag.sh present and is a shell script")
        must(back.get("diag", b"")[:4] == b"\x7fELF", "diag is the mksh ELF")
        must(b"/diag u:object_r:rootfs:s0" in back.get("plat_file_contexts", b""),
             "diag labeled rootfs")
        must((NO_GUI_TEST or b"start recwrap" in rc) and b"stdio_to_kmsg" in rc,
             "recwrap service present")
        must(back.get("recwrap.sh", b"").startswith(b"#!/diag"),
             "recwrap.sh present")
        must(b"export LD_LIBRARY_PATH=/diaglib" in back.get("recwrap.sh", b""),
             "recwrap uses private Fox libc++ path")
        must(b"echo 0 > /sys/fs/selinux/enforce" in back.get("recwrap.sh", b""),
             "recwrap sets SELinux permissive")
        must(back.get("bcb_bootloader.bin", b"")[:19] == b"bootonce-bootloader",
             "BCB bootonce-bootloader present")
        must(b"dd if=/bcb_bootloader.bin" in back.get("recwrap.sh", b""),
             "recwrap writes BCB on failure")
        must(b"reboot bootloader" in back.get("recwrap.sh", b""),
             "recwrap reboots to fastboot on failure")
        for src in private_libs:
            short = "diaglib/" + src["name"].split("/")[-1]
            expected = src["data"]
            if short == "diaglib/libcutils.so":
                expected = expected.replace(
                    b"ashmem_create_region\0", b"cn7c_ashmem_region__\0")
            if short == "diaglib/libhidlbase.so" and HIDL_NULLFIX:
                expected = hidl_nullfix(expected)
            if short == "diaglib/libbinder.so" and BINDER_RECO:
                expected = binder_reco(expected)
            must(back.get(short) == expected,
                 f"{short} is the Fox copy")
        must("diaglib/libbase.so" in back, "libbase.so is private")
        must("diaglib/libc++.so" in back, "libc++.so is private")
        if LOAD_TOUCH:
            for bn in TOUCH_BUNDLE:
                must(back.get("vendor/lib/modules/" + bn),
                     f"touch module {bn} survives repack")
    must(back.get("system/etc/additional.fstab") == b"",
         "additional.fstab present (empty)")
    must(back.get("system/bin/resetprop", b"")[:4] == b"\x7fELF",
         "resetprop present")
    must(back.get("system/bin/awk", b"")[:4] == b"\x7fELF",
         "awk present")
    must(b"/system/etc/additional.fstab u:object_r:system_file:s0"
         in back.get("plat_file_contexts", b""),
         "additional.fstab labeled system_file")
    must(os.path.getsize(WIN_OUT) == PART, f"image is {PART} bytes")
    print(f"wrote {WIN_OUT}")


if __name__ == "__main__":
    main()
