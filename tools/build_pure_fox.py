#!/usr/bin/env python3
"""Stock platform fragment + stock DTB + Fox recovery fragment.

Swaps in stock init and adds the BCB guard (see build_overlay_lz4.BCB_GUARD).
Never uses the Fox platform fragment: it carries no kernel modules, and
Android itself boot-loops with it.
"""
import hashlib
import os
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_overlay_lz4 as b  # noqa: E402

OUT = os.environ.get(
    "CN7C_OUT_VENDOR_BOOT", "/mnt/c/CN7c/twrp/out/OrangeFox-CN7c-vendor_boot-pure.img")


def sha(d):
    return hashlib.sha256(d).hexdigest()


def main():
    stock_frags, stock_dtb = b.unpack_fragments(b.STOCK)
    fox_frags, _ = b.unpack_fragments(b.FOX)
    plat = next(d for t, n, d in stock_frags if t == 1)
    fox_rec = next(d for t, n, d in fox_frags if t == 2)
    fox_ents = b.parse_cpio(b.lz4_dec(fox_rec))
    names = {e["name"] for e in fox_ents}
    b.must(not any(n.endswith(".ko") and n.startswith("lib/modules/") for n in names),
           "Fox recovery fragment does not override lib/modules")
    b.must("system/bin/recovery" in names, "Fox recovery binary present")
    plat_names = {e["name"] for e in b.parse_cpio(b.lz4_dec(plat))}
    b.must("system/bin/init" in plat_names, "stock platform fragment has init")

    # Stock init is the one proven to reach `on init` and run the BCB guard;
    # dropping the Fox copy lets the platform fragment's init win.
    ents = [e for e in fox_ents if e["name"] not in ("system/bin/init", "TRAILER!!!")]
    guard_rc = b.BCB_GUARD_RC
    ents += [
        {"ino": 990001, "mode": 0o100755, "uid": 0, "gid": 0, "nlink": 1,
         "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
         "name": "bcbguard.sh", "data": b.BCB_GUARD_SH},
        {"ino": 990002, "mode": 0o100644, "uid": 0, "gid": 0, "nlink": 1,
         "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
         "name": "system/etc/init/cn7c-bcbguard.rc", "data": guard_rc},
        {"ino": 0, "mode": 0, "uid": 0, "gid": 0, "nlink": 1,
         "mtime": 0, "major": 0, "minor": 0, "rmajor": 0, "rminor": 0,
         "name": "TRAILER!!!", "data": b""},
    ]
    blob = b"".join(b.pack_entry(e) for e in ents)
    blob += b"\0" * (-len(blob) % 512)
    rec_lz = b.lz4_enc(blob)
    budget = b.PART - 0x40000 - (4096 + b.align(len(plat), 4096)
                                 + b.align(len(stock_dtb), 4096))
    print(f"  recovery cpio {len(blob)}  lz4 {len(rec_lz)}  budget {budget}")
    b.must(len(rec_lz) <= budget, "recovery fragment fits")

    work = "/tmp/cn7c_pure_fox"
    os.makedirs(work, exist_ok=True)
    paths = {k: os.path.join(work, k) for k in ("platform.lz4", "recovery.lz4", "dtb")}
    open(paths["platform.lz4"], "wb").write(plat)
    open(paths["recovery.lz4"], "wb").write(rec_lz)
    open(paths["dtb"], "wb").write(stock_dtb)
    tmp_out = os.path.join(work, "vendor_boot.img")
    subprocess.check_call([
        "python3", b.MKBOOTIMG,
        "--header_version", "4", "--pagesize", "4096", "--base", "0x00000000",
        "--kernel_offset", "0x40000000", "--ramdisk_offset", "0x66f00000",
        "--tags_offset", "0x47c80000", "--dtb_offset", "0x47c80000",
        "--vendor_cmdline", "bootopt=64S3,32N2,64N2",
        "--dtb", paths["dtb"],
        "--ramdisk_type", "1", "--ramdisk_name", "",
        "--vendor_ramdisk_fragment", paths["platform.lz4"],
        "--ramdisk_type", "2", "--ramdisk_name", "recovery",
        "--vendor_ramdisk_fragment", paths["recovery.lz4"],
        "--vendor_boot", tmp_out,
    ])
    subprocess.check_call(["bash", b.AVB_FIX, tmp_out, OUT])

    img = open(OUT, "rb").read()
    stock_img = open(b.STOCK, "rb").read()
    b.must(len(img) == b.PART, f"image is {b.PART} bytes")
    def hdr(d):
        ver, page, kaddr, raddr, _ = struct.unpack_from("<5I", d, 8)
        o = 28 + 2048
        tags, = struct.unpack_from("<I", d, o)
        dtb_addr, = struct.unpack_from("<Q", d, o + 28)
        return ver, page, kaddr, raddr, d[28:o].rstrip(bytes(1)), tags, dtb_addr
    b.must(hdr(img) == hdr(stock_img), "header fields match stock")
    new_frags, new_dtb = b.unpack_fragments(OUT)
    b.must(len(new_frags) == 2, "exactly two fragments")
    b.must(sha(next(d for t, n, d in new_frags if t == 1)) == sha(plat),
           "platform fragment byte-identical to stock")
    b.must(sha(new_dtb) == sha(stock_dtb), "DTB byte-identical to stock")
    back = {e["name"]: e for e in b.parse_cpio(b.lz4_dec(
        next(d for t, n, d in new_frags if t == 2)))}
    b.must("system/bin/init" not in back, "Fox init removed (stock init used)")
    b.must(back["init"]["data"] == b"/system/bin/init", "init symlink kept")
    b.must(back["bcbguard.sh"]["data"] == b.BCB_GUARD_SH, "BCB guard script present")
    b.must(b"if=/dev/zero of=/dev/block/by-name/misc" in b.BCB_GUARD_SH,
           "guard zeroes misc")
    b.must(back["system/etc/init/cn7c-bcbguard.rc"]["data"] == b.BCB_GUARD_RC,
           "BCB guard rc present")
    for e in fox_ents:
        if e["name"] in ("system/bin/init", "TRAILER!!!"):
            continue
        if back.get(e["name"], {}).get("data") != e["data"]:
            raise SystemExit(f"FAIL Fox entry changed: {e['name']}")
    print("  ok  every other Fox entry is unchanged")
    print(f"wrote {OUT}")
    print(f"sha256 {sha(img)}")


if __name__ == "__main__":
    main()
