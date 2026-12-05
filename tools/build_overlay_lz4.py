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
              - add twres/, Fox-only .so, optional touch .ko
"""
import os
import re
import struct
import subprocess
import sys
import tempfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _repo_path(env_name, default_rel):
    """Return an env override, or a path relative to this repo."""
    value = os.environ.get(env_name)
    if value:
        return value
    if os.path.isabs(default_rel):
        return default_rel
    return os.path.join(REPO_ROOT, default_rel)


STOCK = _repo_path(
    "CN7C_STOCK_VENDOR_BOOT", "prebuilt/stock/vendor_boot.img")
FOX = _repo_path(
    "CN7C_FOX_VENDOR_BOOT", "out/vendor_boot.img")
WIN_OUT = _repo_path(
    "CN7C_OUT_VENDOR_BOOT",
    "out/OrangeFox-CN7c-vendor_boot-overlay.img")
# Debug fallback: force adbd up from the stock init even if the Fox binary hangs.
EARLY_ADB = os.environ.get("CN7C_EARLY_ADB", "0") == "1"
# Extra diagnostic service (runs diag_recovery.sh from init, no adb shell needed).
DIAG = os.environ.get("CN7C_DIAG", "0") == "1"
# CN7c uses a FocalTech FT3683G panel (odm_dlkm), not the Goodix driver.
# When enabled, bundle the real modules and load them before the GUI starts.
# NOTE: loading adaptive-ts.ko early is known to hang; see docs/TOUCH_STATUS.md.
LOAD_TOUCH = os.environ.get("CN7C_LOAD_TOUCH", "0") == "1"
LOAD_GT9895 = os.environ.get("CN7C_LOAD_GT9895", "0") == "1"
TOUCH_DIR = _repo_path(
    "CN7C_TOUCH_KO_DIR", "prebuilt/modules/touch")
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
DIAG_SH = _repo_path("CN7C_DIAG_SH", "tools/diag_recovery.sh")
BCB_BOOTLOADER = _repo_path(
    "CN7C_BCB_BOOTLOADER", "tools/prebuilt/bcb_bootloader.bin")
MKBOOTIMG = os.environ.get(
    "CN7C_MKBOOTIMG",
    os.path.expanduser("~/fox_16.0/system/tools/mkbootimg/mkbootimg.py"))
if not os.path.exists(MKBOOTIMG):
    MKBOOTIMG = "mkbootimg.py"
AVB_FIX = _repo_path("CN7C_AVB_FIX", "tools/avb_fix.sh")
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


def fox_private_libs(fox_ents, plat_ents):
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
    stack = [start]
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
    if name in ("sbin", "sbin/recovery"):
        return True
    # Fox helper binaries used by TWRP at runtime.
    if name in ("system/bin/resetprop", "system/bin/awk"):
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
        recwrap = (
            b"#!/diag\n"
            b"umask 022\n"
            b"echo 0 > /sys/fs/selinux/enforce 2>/dev/null || true\n"
            + mod_lines +
            b"exec 3>&1\n"
            b"exec >/tmp/recwrap.txt 2>&1\n"
            b"chmod 0644 /tmp/recwrap.txt 2>/dev/null || true\n"
            b"echo '=== recwrap start ==='\n"
            b"echo \"ANDROID_SOCKET_recovery=${ANDROID_SOCKET_recovery:-unset}\"\n"
            b"echo '=== patched stock libcutils + legacy memset shim ==='\n"
            b"/system/bin/setprop sys.use_memfd true 2>&1 || true\n"
            b"echo \"sys.use_memfd=$(/system/bin/getprop sys.use_memfd 2>&1)\"\n"
            b"export LD_PRELOAD=/diaglib/libashmem_fix.so\n"
            b"export LD_LIBRARY_PATH=/diaglib\n"
            b"echo \"LD_PRELOAD=$LD_PRELOAD\"\n"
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
        private_libs = fox_private_libs(fox_rec, plat_ents)
        print(f"  private Fox libs for /diaglib: {len(private_libs)}")
        for idx, src in enumerate(private_libs, start=5):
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
            out.append({
                "ino": 900000 + idx, "mode": 0o100644, "uid": 0, "gid": 0,
                "nlink": 1, "mtime": 0, "major": 0, "minor": 0,
                "rmajor": 0, "rminor": 0,
                "name": "diaglib/" + bn,
                "data": data,
            })
        shim_path = os.path.join(
            REPO_ROOT, "tools", "prebuilt", "libashmem_fix.so")
        if not os.path.exists(shim_path):
            raise SystemExit(f"FAIL {shim_path} not found")
        out.append({
            "ino": 900099, "mode": 0o100644, "uid": 0, "gid": 0,
            "nlink": 1, "mtime": 0, "major": 0, "minor": 0,
            "rmajor": 0, "rminor": 0,
            "name": "diaglib/libashmem_fix.so",
            "data": open(shim_path, "rb").read(),
        })
        if not os.path.exists(BCB_BOOTLOADER):
            raise SystemExit(f"FAIL {BCB_BOOTLOADER} not found")
        out.append({
            "ino": 900101, "mode": 0o100644, "uid": 0, "gid": 0, "nlink": 1,
            "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
            "name": "bcb_bootloader.bin",
            "data": open(BCB_BOOTLOADER, "rb").read(),
        })
        rc_mod = b"\non boot\n"
        if LOAD_GT9895 and not LOAD_TOUCH:
            rc_mod += b"    insmod /vendor/lib/modules/gt9895.ko\n"
        rc_mod += (
            b"    stop recovery\n"
            b"    start recwrap\n"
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
                )
            elif e["name"] == "plat_file_contexts":
                e["data"] += (
                    b"\n/diag u:object_r:rootfs:s0"
                    b"\n/diag.sh u:object_r:rootfs:s0"
                    b"\n/recwrap.sh u:object_r:rootfs:s0"
                    b"\n/diaglib(/.*)? u:object_r:rootfs:s0"
                    b"\n/bcb_bootloader.bin u:object_r:rootfs:s0\n"
                )

    # TWRP reads /etc/additional.fstab unconditionally.  If it is absent,
    # fopen() returns NULL and the FORTIFY build aborts in fgets().
    out = [e for e in out if e["name"] != "system/etc/additional.fstab"]
    out.append({
        "ino": 900100, "mode": 0o100644, "uid": 0, "gid": 0, "nlink": 1,
        "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
        "name": "system/etc/additional.fstab", "data": b"",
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
    patched = os.environ.get("CN7C_PATCHED_SEPOLICY", "").strip()
    if patched:
        blob = open(patched, "rb").read()
        ent = next(e for e in stock_ents if e["name"] == "sepolicy")
        ent["data"] = blob
        print(f"  patched sepolicy: {len(blob)} bytes")
    print(f"platform {len(plat_ents)}  stock overlay {len(stock_ents)}  fox {len(fox_ents)}")

    merged = merge(stock_ents, fox_ents, plat_ents)
    patched_cutils = open(
        os.path.join(REPO_ROOT, "tools", "prebuilt",
                     "stock_libcutils_mfdexec_renamed.so"), "rb").read()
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

    must(rec["data"][:4] == b"\x7fELF", "recovery is ELF")
    must(rec["data"] == fox_rec["data"], "recovery binary is the Fox one")
    must("system/bin/init" not in names, "Fox init is not in the overlay")
    must("system/bin/linker64" not in names, "Fox linker64 is not in the overlay")
    must(b"start recovery" not in rc["data"], "stock rc does not force start recovery")
    must(b"wait /dev/block" not in rc["data"], "rc does not wait on persist")
    if EARLY_ADB:
        must(b"setprop sys.usb.config adb" in rc["data"], "early adbd rc present")
    must(any(n.startswith("twres/") for n in names), "twres theme is present")
    if LOAD_GT9895:
        must("vendor/lib/modules/gt9895.ko" in names,
             "Goodix gt9895.ko present")
    if LOAD_TOUCH:
        for bn in TOUCH_BUNDLE:
            must("vendor/lib/modules/" + bn in names,
                 f"touch module {bn} bundled")
    must("libminuitwrp.so" in {n.split("/")[-1] for n in names} or
         any(n.endswith("libminuitwrp.so") for n in names), "libminuitwrp present")

    blob = b"".join(pack_entry(e) for e in merged)
    rec_lz = lz4_enc(blob)
    print(f"  overlay cpio {len(blob)}  lz4 {len(rec_lz)}")
    budget = PART - (4096 + align(len(plat), 4096) + align(len(stock_dtb), 4096))
    must(len(rec_lz) <= budget, f"lz4 recovery {len(rec_lz)} <= budget {budget}")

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
        must(b"start recwrap" in rc and b"stdio_to_kmsg" in rc,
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
        private_libs = fox_private_libs(fox_ents, plat_ents)
        for src in private_libs:
            short = "diaglib/" + src["name"].split("/")[-1]
            expected = src["data"]
            if short == "diaglib/libcutils.so":
                expected = expected.replace(
                    b"ashmem_create_region\0", b"cn7c_ashmem_region__\0")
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
