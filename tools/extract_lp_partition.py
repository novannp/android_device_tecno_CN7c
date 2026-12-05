#!/usr/bin/env python3
"""Extract a logical partition (default odm_dlkm) from an Android sparse super.img.

Usage:
  python extract_lp_partition.py super.img odm_dlkm out.img [--list]

No external tools required.  Reads the LP metadata at the start of the image,
then copies only the extents belonging to the requested partition.
"""
import argparse
import struct
import sys

SPARSE_MAGIC = 0xED26FF3A
CHUNK_RAW = 0xCAC1
CHUNK_FILL = 0xCAC2
CHUNK_DONT_CARE = 0xCAC3
CHUNK_CRC32 = 0xCAC4

LP_GEOMETRY_MAGIC = 0x616C4467
LP_HEADER_MAGIC = 0x414C5030
LP_RESERVED_BYTES = 4096
LP_GEOMETRY_SIZE = 4096


class Sparse:
    def __init__(self, path):
        self.f = open(path, "rb")
        hdr = self.f.read(28)
        (magic, major, minor, file_hdr_sz, chunk_hdr_sz, blk_sz,
         total_blks, total_chunks, checksum) = struct.unpack("<IHHHHIIII", hdr)
        if magic != SPARSE_MAGIC:
            raise SystemExit(f"not a sparse image: magic={magic:#x}")
        self.blk_sz = blk_sz
        self.total_blks = total_blks
        self.chunks = []
        raw_blk = 0
        pos = file_hdr_sz
        for _ in range(total_chunks):
            self.f.seek(pos)
            ch = self.f.read(chunk_hdr_sz)
            ctype, _res, chunk_sz, total_sz = struct.unpack("<HHII", ch)
            data_off = pos + chunk_hdr_sz
            data_sz = total_sz - chunk_hdr_sz
            self.chunks.append((raw_blk, raw_blk + chunk_sz, ctype,
                                data_off, data_sz, chunk_sz))
            raw_blk += chunk_sz
            pos += total_sz
        if raw_blk != total_blks:
            print(f"warning: chunks cover {raw_blk} blocks, header says {total_blks}",
                  file=sys.stderr)

    def read_raw(self, offset, size):
        """Read raw bytes at byte offset from the expanded (raw) image."""
        out = bytearray()
        start_blk = offset // self.blk_sz
        end_blk = (offset + size + self.blk_sz - 1) // self.blk_sz
        skip = offset - start_blk * self.blk_sz
        for b0, b1, ctype, data_off, data_sz, chunk_sz in self.chunks:
            if b1 <= start_blk or b0 >= end_blk:
                continue
            # bytes of this chunk that are needed
            lo = max(start_blk, b0)
            hi = min(end_blk, b1)
            local_lo = (lo - b0) * self.blk_sz
            local_hi = (hi - b0) * self.blk_sz
            if ctype == CHUNK_RAW:
                self.f.seek(data_off + local_lo)
                out += self.f.read(local_hi - local_lo)
            elif ctype == CHUNK_FILL:
                self.f.seek(data_off)
                val = self.f.read(4)
                out += (val * ((local_hi - local_lo + 3) // 4))[:local_hi - local_lo]
            elif ctype == CHUNK_DONT_CARE:
                out += b"\0" * (local_hi - local_lo)
            elif ctype == CHUNK_CRC32:
                # CRC chunks carry no image data
                continue
            else:
                raise SystemExit(f"unknown sparse chunk type {ctype:#x}")
        if skip:
            out = out[skip:]
        return bytes(out[:size])


def parse_geometry(img):
    geo = img.read_raw(LP_RESERVED_BYTES, LP_GEOMETRY_SIZE)
    magic, struct_size = struct.unpack_from("<II", geo, 0)
    if magic != LP_GEOMETRY_MAGIC:
        raise SystemExit(f"bad LP geometry magic {magic:#x}")
    metadata_max_size, metadata_slot_count, logical_block_size = \
        struct.unpack_from("<III", geo, 40)
    return {
        "metadata_max_size": metadata_max_size,
        "metadata_slot_count": metadata_slot_count,
        "logical_block_size": logical_block_size,
    }


def parse_metadata(img, geo):
    # Metadata slot 0 lives after the reserved area and the geometry.
    candidates = [
        LP_RESERVED_BYTES + 2 * LP_GEOMETRY_SIZE,  # primary geometry + backup
        LP_RESERVED_BYTES + LP_GEOMETRY_SIZE,
        LP_RESERVED_BYTES + geo["metadata_max_size"],
        LP_RESERVED_BYTES + 2 * LP_GEOMETRY_SIZE + geo["metadata_max_size"],
    ]
    hdr = None
    hdr_off = None
    for off in candidates:
        blob = img.read_raw(off, 256)
        magic, = struct.unpack_from("<I", blob, 0)
        if magic == LP_HEADER_MAGIC:
            hdr = blob
            hdr_off = off
            break
    if hdr is None:
        raise SystemExit("LP metadata header not found at any candidate offset")
    (magic, major, minor, header_size) = struct.unpack_from("<IHHI", hdr, 0)
    tables_size, = struct.unpack_from("<I", hdr, 44)
    tables = {}
    for name, pos in (("partitions", 80), ("extents", 92),
                      ("groups", 104), ("block_devices", 116)):
        off, num, esz = struct.unpack_from("<III", hdr, pos)
        tables[name] = {"offset": off, "num": num, "entry_size": esz}
    # Read the whole metadata (header + tables) for table parsing.
    total = max([header_size + tables_size] +
                [t["offset"] + t["num"] * t["entry_size"] for t in tables.values()])
    meta = img.read_raw(hdr_off, total)
    return {
        "offset": hdr_off, "header_size": header_size, "tables_size": tables_size,
        "major": major, "minor": minor, "tables": tables, "blob": meta,
    }


def table_entries(meta, name):
    t = meta["tables"][name]
    # Table offsets are relative to the end of the metadata header (the
    # start of the tables area).
    base = meta["header_size"] + t["offset"]
    out = []
    for i in range(t["num"]):
        off = base + i * t["entry_size"]
        out.append(meta["blob"][off:off + t["entry_size"]])
    return out


def parse_partitions(meta):
    parts = []
    for e in table_entries(meta, "partitions"):
        name = e[:36].split(b"\0")[0].decode("ascii", "replace")
        attrs, first_extent, num_extents, group = struct.unpack_from("<IIII", e, 36)
        parts.append({
            "name": name, "attrs": attrs, "first_extent": first_extent,
            "num_extents": num_extents, "group": group,
        })
    return parts


def parse_extents(meta):
    exts = []
    for e in table_entries(meta, "extents"):
        num_sectors, target_type, target_data, target_source = \
            struct.unpack_from("<QIQI", e, 0)
        exts.append({
            "num_sectors": num_sectors, "target_type": target_type,
            "target_data": target_data, "target_source": target_source,
        })
    return exts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("super_img")
    ap.add_argument("partition")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    img = Sparse(args.super_img)
    geo = parse_geometry(img)
    meta = parse_metadata(img, geo)
    parts = parse_partitions(meta)
    exts = parse_extents(meta)

    print(f"metadata at {meta['offset']} v{meta['major']}.{meta['minor']} "
          f"header={meta['header_size']} tables={meta['tables_size']}")
    print(f"geometry: max={geo['metadata_max_size']} slots={geo['metadata_slot_count']} "
          f"lbs={geo['logical_block_size']}")
    print(f"partitions={len(parts)} extents={len(exts)}")

    wanted = [p for p in parts if p["name"] == args.partition
              or p["name"].startswith(args.partition + "_")]
    if args.list or not wanted:
        for p in parts:
            print(f"  {p['name']:28s} extents={p['num_extents']:3d} "
                  f"first={p['first_extent']:4d} group={p['group']}")
        if not wanted:
            raise SystemExit(f"partition {args.partition!r} not found")
    if args.list:
        return
    if args.out is None:
        raise SystemExit("output path required unless --list")

    p = wanted[0]
    print(f"extracting {p['name']} -> {args.out}")
    total = 0
    with open(args.out, "wb") as out:
        for i in range(p["num_extents"]):
            e = exts[p["first_extent"] + i]
            if e["target_type"] != 0:
                raise SystemExit(f"unsupported extent target_type {e['target_type']}")
            size = e["num_sectors"] * 512
            off = e["target_data"] * 512
            print(f"  extent {i}: raw_off={off} size={size}")
            out.write(img.read_raw(off, size))
            total += size
    print(f"wrote {total} bytes")


if __name__ == "__main__":
    main()
