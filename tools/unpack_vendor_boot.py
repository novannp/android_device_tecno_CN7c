"""Unpack an Android vendor_boot (header v3/v4) into header info, ramdisk fragments, dtb and bootconfig.

usage: python3 unpack_vendor_boot.py <vendor_boot.img> <out_dir>
"""
import json
import os
import struct
import sys


def align(x, p):
    return (x + p - 1) // p * p


def main():
    img, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    d = open(img, "rb").read()
    assert d[:8] == b"VNDRBOOT", "not a vendor_boot image"
    (ver, page, kaddr, raddr, rsize) = struct.unpack_from("<5I", d, 8)
    cmdline = d[28:28 + 2048].split(b"\0")[0].decode()
    o = 28 + 2048
    tags, = struct.unpack_from("<I", d, o)
    name = d[o + 4:o + 20].split(b"\0")[0].decode()
    hsize, dtb_size = struct.unpack_from("<2I", d, o + 20)
    dtb_addr, = struct.unpack_from("<Q", d, o + 28)
    info = {"header_version": ver, "page_size": page, "kernel_addr": hex(kaddr), "ramdisk_addr": hex(raddr),
            "vendor_ramdisk_size": rsize, "cmdline": cmdline, "tags_addr": hex(tags), "name": name,
            "header_size": hsize, "dtb_size": dtb_size, "dtb_addr": hex(dtb_addr),
            "base_guess": hex(kaddr - 0x8000) if kaddr & 0xFFFF == 0x8000 else hex(kaddr)}
    tbl_size = tbl_num = tbl_esz = bc_size = 0
    if ver >= 4:
        tbl_size, tbl_num, tbl_esz, bc_size = struct.unpack_from("<4I", d, o + 36)
        info.update(ramdisk_table_size=tbl_size, ramdisk_table_entries=tbl_num, bootconfig_size=bc_size)
    rd_off = align(hsize, page)
    dtb_off = rd_off + align(rsize, page)
    tbl_off = dtb_off + align(dtb_size, page)
    bc_off = tbl_off + align(tbl_size, page)
    open(os.path.join(out, "dtb"), "wb").write(d[dtb_off:dtb_off + dtb_size])
    frags = []
    if ver >= 4 and tbl_num:
        types = {0: "none", 1: "platform", 2: "recovery", 3: "dlkm"}
        for i in range(tbl_num):
            e = tbl_off + i * tbl_esz
            size, off, typ = struct.unpack_from("<3I", d, e)
            fname = d[e + 12:e + 44].split(b"\0")[0].decode()
            blob = d[rd_off + off:rd_off + off + size]
            fn = f"vendor_ramdisk{i:02d}_{types.get(typ, typ)}"
            open(os.path.join(out, fn), "wb").write(blob)
            frags.append({"file": fn, "name": fname, "type": types.get(typ, typ), "size": size,
                          "offset": off, "magic": blob[:4].hex()})
    else:
        open(os.path.join(out, "vendor_ramdisk"), "wb").write(d[rd_off:rd_off + rsize])
    if bc_size:
        open(os.path.join(out, "bootconfig"), "wb").write(d[bc_off:bc_off + bc_size])
    info["fragments"] = frags
    json.dump(info, open(os.path.join(out, "info.json"), "w"), indent=2)
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
