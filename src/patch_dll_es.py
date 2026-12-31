#!/usr/bin/env python3
"""Patch Chinese UI strings embedded in ArkhamApp.dll's .NET #US heap.

Strategy: append Spanish user strings to a rebuilt metadata region at EOF,
rewrite the ldstr tokens that referenced the Chinese strings, and point the
CLI header to the new metadata. Existing IL/table offsets are unchanged.
"""
import argparse
import hashlib
import json
import pathlib
import re
import struct
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from parse_us_heap import read_pe, read_compressed, parse_us, ZH  # noqa: E402

# IL operand sizes (ECMA-335 III.1). Opcodes not listed take no operand.
OP1 = {}
for op in (0x0E, 0x0F, 0x10, 0x11, 0x12, 0x13, 0x1F, 0xDE) + tuple(range(0x2B, 0x38)):
    OP1[op] = 1
for op in (0x20, 0x22, 0x27, 0x28, 0x29) + tuple(range(0x38, 0x45)) + \
          tuple(range(0x6F, 0x76)) + (0x77,) + tuple(range(0x79, 0x82)) + \
          (0x8C, 0x8D, 0x8F, 0x9A, 0x9B) + tuple(range(0x9E, 0xA6)) + \
          (0xC2, 0xC6, 0xD0, 0xDD):
    OP1[op] = 4
for op in (0x21, 0x23):
    OP1[op] = 8
OP2 = {0x16: 1, 0x1D: 1, 0x0C: 4, 0x0D: 4, 0x19: 4, 0x1A: 4, 0x1F: 4}
for op in range(0x0E, 0x14):
    OP2[op] = 2


def read_metadata_tables(data, tilde_off):
    # #~ header: reserved1(4), major(1), minor(1), heapsizes(1), reserved2(1),
    # valid(8), sorted(8), rows[64](4 each)
    valid, = struct.unpack_from("<Q", data, tilde_off + 8)
    p = tilde_off + 24
    rows = {}
    for tid in range(64):
        if valid & (1 << tid):
            rows[tid], = struct.unpack_from("<I", data, p)
            p += 4
    heap_sizes = data[tilde_off + 6]
    str_sz = 4 if heap_sizes & 1 else 2
    guid_sz = 4 if heap_sizes & 2 else 2
    blob_sz = 4 if heap_sizes & 4 else 2

    def idx(tid):
        return 4 if rows.get(tid, 0) >= 65536 else 2

    tdr = 2 if (rows.get(0x02, 0) + rows.get(0x01, 0) + rows.get(0x1B, 0)) < 16384 else 4
    # Module(0), TypeRef(1), TypeDef(2), FieldPtr(3), Field(4), MethodPtr(5), MethodDef(6)
    sizes = {
        0x00: 2 + str_sz + 3 * guid_sz,
        0x01: tdr + 2 * str_sz,
        0x02: 4 + 2 * str_sz + tdr + idx(0x04) + idx(0x06),
        0x03: idx(0x04),
        0x04: 2 + str_sz + blob_sz,
        0x05: idx(0x06),
        0x06: 4 + 2 + 2 + str_sz + blob_sz + idx(0x08),
    }
    assert 0x06 in rows
    for tid in (0x00, 0x01, 0x02, 0x03, 0x04, 0x05):
        if tid in rows:
            p += rows[tid] * sizes[tid]
    methoddef_off = p
    methoddef_size = sizes[0x06]
    methoddefs = []
    for i in range(rows[0x06]):
        rva = struct.unpack_from("<I", data, methoddef_off + i * methoddef_size)[0]
        methoddefs.append(rva)
    return methoddefs, rows


def iter_il_bodies(data, rva2off, methoddefs):
    """Yield (method_index, code_start_file_offset, code_size)."""
    for idx, rva in enumerate(methoddefs):
        if not rva:
            continue
        off = rva2off(rva)
        b0 = data[off]
        if b0 & 0x03 == 0x02:
            size = b0 >> 2
            code = off + 1
        elif b0 & 0x03 == 0x03:
            size, = struct.unpack_from("<I", data, off + 4)
            code = off + 12
        else:
            continue
        if 0 < size < 2_000_000 and code + size <= len(data):
            yield idx, code, size


def iter_ldstr(data, code, size):
    """Yield (token, file_offset_of_operand) for valid ldstr instructions."""
    pos = code
    end = code + size
    while pos < end:
        op = data[pos]
        insn = pos
        pos += 1
        if op == 0xFE:
            if pos >= end:
                break
            op2 = data[pos]
            pos += 1
            arg = OP2.get(op2, 0)
            pos += arg
            continue
        if op == 0x45:  # switch
            if pos + 4 > end:
                break
            n, = struct.unpack_from("<I", data, pos)
            pos += 4 + 4 * n
            continue
        arg = OP1.get(op, 0)
        if op == 0x72 and arg == 4 and pos + 4 <= end:
            tok, = struct.unpack_from("<I", data, pos)
            if (tok >> 24) == 0x70:
                yield tok, pos
        pos += arg


def encode_us_string(text):
    raw = text.encode("utf-16le") + b"\x01"  # non-ASCII flag
    n = len(raw)
    if n < 0x80:
        prefix = bytes([n])
    elif n < 0x4000:
        prefix = bytes([0x80 | (n >> 8), n & 0xFF])
    else:
        prefix = bytes([0xC0 | (n >> 24), (n >> 16) & 0xFF, (n >> 8) & 0xFF, n & 0xFF])
    return prefix + raw


def analyze(path):
    data, streams, hdr = read_pe(path)
    cli, meta, meta_size = hdr
    us_start, us_size = streams["#US"]
    items = parse_us(data, us_start, us_size)
    by_off = {off: (text, flag) for off, text, flag, _ in items}
    tilde_off, _ = streams["#~"]
    methoddefs, _ = read_metadata_tables(data, tilde_off)
    # rebuild rva2off from read_pe return via closure
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    nsec, = struct.unpack_from("<H", data, pe + 6)
    opt_size, = struct.unpack_from("<H", data, pe + 20)
    sec_off = pe + 24 + opt_size
    sections = []
    for i in range(nsec):
        s = sec_off + i * 40
        vsize, vaddr, rsize, rptr = struct.unpack_from("<IIII", data, s + 8)
        sections.append((vaddr, vsize, rptr, rsize, s))

    def rva2off(rva):
        for vaddr, vsize, rptr, rsize, _ in sections:
            if vaddr <= rva < vaddr + max(vsize, rsize):
                return rptr + (rva - vaddr)
        raise ValueError(rva)

    refs = {}
    total = 0
    for _, code, size in iter_il_bodies(data, rva2off, methoddefs):
        for tok, off in iter_ldstr(data, code, size):
            total += 1
            key = tok & 0x00FFFFFF
            refs.setdefault(key, []).append(off)
    return data, streams, hdr, sections, items, by_off, refs, total


def apply_dll_patch(path, mapping, dry_run=False, make_backup=True):
    """Apply {chinese_text: spanish_text} to the .NET #US heap and ldstr tokens.

    mapping keys must be exact #US strings present in the DLL.
    """
    data, streams, hdr = read_pe(path)
    cli, meta, meta_size = hdr
    us_start, us_size = streams["#US"]
    items = parse_us(data, us_start, us_size)
    by_text = {}
    for off, text, flag, raw in items:
        if text not in by_text:
            by_text[text] = (off, flag, raw)

    rel_map = {}      # old #US rel offset -> new #US rel offset
    appended = bytearray()
    for zh, es in mapping.items():
        entry = by_text.get(zh)
        if entry is None or not es or ZH.search(es):
            continue
        old_off, flag, raw = entry
        old_rel = old_off - us_start
        new_rel = us_size + len(appended)
        # Keep the same terminator flag as the original (0=ASCII-only, 1=non-ASCII)
        body = es.encode("utf-16le") + bytes([flag])
        n = len(body)
        if n < 0x80:
            prefix = bytes([n])
        elif n < 0x4000:
            prefix = bytes([0x80 | (n >> 8), n & 0xFF])
        else:
            prefix = bytes([0xC0 | (n >> 24), (n >> 16) & 0xFF, (n >> 8) & 0xFF, n & 0xFF])
        appended += prefix + body
        rel_map[old_rel] = new_rel

    if not rel_map:
        return 0, 0

    # Locate every ldstr token referencing an old rel offset.
    positions = []
    for i in range(len(data) - 5):
        if data[i] == 0x72 and data[i + 4] == 0x70:
            rel = int.from_bytes(data[i + 1:i + 4], "little")
            if rel in rel_map:
                positions.append((i + 1, rel))
    if dry_run:
        return len(rel_map), len(positions)

    backup = pathlib.Path(path).with_name(pathlib.Path(path).name + ".es-backup")
    if make_backup and not backup.is_file():
        import shutil
        shutil.copy2(path, backup)

    out = bytearray(data)
    # Patch ldstr tokens in place (3-byte rel offset, 1-byte 0x70 prefix unchanged).
    for pos, rel in positions:
        out[pos:pos + 3] = rel_map[rel].to_bytes(3, "little")

    # Build a new metadata region with the enlarged #US stream at EOF.
    appended += bytes((4 - len(appended) % 4) % 4)  # metadata streams are 4-byte aligned
    delta = len(appended)
    new_meta = bytearray(data[meta:meta + meta_size])
    # Parse stream headers to update offsets/sizes.
    vlen, = struct.unpack_from("<I", new_meta, 12)
    p = 16 + vlen + 2
    nstreams, = struct.unpack_from("<H", new_meta, p)
    p += 2
    hdr_positions = []
    for _ in range(nstreams):
        hdr_positions.append((p, *struct.unpack_from("<II", new_meta, p)))
        p += 8
        e = new_meta.index(b"\0", p)
        name = new_meta[p:e].decode("ascii")
        p = e + 1
        p = (p + 3) & ~3
        hdr_positions[-1] = (hdr_positions[-1][0], hdr_positions[-1][1], hdr_positions[-1][2], name)

    # New stream layout: streams before #US unchanged; #US grows by delta;
    # streams after #US shift by delta.
    us_idx = next(i for i, h in enumerate(hdr_positions) if h[3] == "#US")
    new_meta_len = meta_size + delta
    for i, (hpos, soff, ssize, name) in enumerate(hdr_positions):
        if i == us_idx:
            struct.pack_into("<II", new_meta, hpos, soff, ssize + delta)
        elif i > us_idx:
            struct.pack_into("<II", new_meta, hpos, soff + delta, ssize)
    # Rebuild the stream data area in order.
    first_stream_off = min(h[1] for h in hdr_positions)
    rebuilt = bytearray(new_meta[:first_stream_off])
    for i, (_, soff, ssize, name) in enumerate(hdr_positions):
        chunk = data[meta + soff: meta + soff + ssize]
        if i == us_idx:
            chunk += appended
        rebuilt += chunk
    assert len(rebuilt) <= new_meta_len
    rebuilt += bytes(new_meta_len - len(rebuilt))

    # Append the rebuilt metadata as an extension of the section that holds
    # the CLI header (.text), and shift any following sections after it.
    pe = struct.unpack_from("<I", out, 0x3C)[0]
    nsec, = struct.unpack_from("<H", out, pe + 6)
    opt_size, = struct.unpack_from("<H", out, pe + 20)
    opt = pe + 24
    sec_off = opt + opt_size
    sections = []
    for i in range(nsec):
        s = sec_off + i * 40
        vs, va, rs, rp = struct.unpack_from("<IIII", out, s + 8)
        sections.append([s, vs, va, rs, rp])
    cli_rva, = struct.unpack_from("<I", out, opt + 112 + 14 * 8)
    cli_idx = next(i for i, sec in enumerate(sections)
                   if sec[2] <= cli_rva < sec[2] + max(sec[1], sec[3]))
    cli_sec = sections[cli_idx]
    cli_off = cli_sec[4] + (cli_rva - cli_sec[2])

    pad = (8 - len(out) % 8) % 8
    out += bytes(pad)
    new_meta_off = len(out)
    out += rebuilt

    align, = struct.unpack_from("<I", out, opt + 32)
    file_align, = struct.unpack_from("<I", out, opt + 36)
    new_cli_size = new_meta_off + len(rebuilt) - cli_sec[4]
    new_cli_rsize = (new_cli_size + file_align - 1) // file_align * file_align
    # Move every section after cli_sec to follow the aligned cli_sec verbatim.
    tail = bytearray()
    for sec in sections[cli_idx + 1:]:
        _, vs, va, rs, rp = sec
        tail += data[rp:rp + rs]
    out += bytes(cli_sec[4] + new_cli_rsize - len(out))
    tail_off = len(out)
    out += tail

    struct.pack_into("<I", out, cli_sec[0] + 8, new_cli_size)
    struct.pack_into("<I", out, cli_sec[0] + 16, new_cli_rsize)
    new_meta_rva = cli_sec[2] + (new_meta_off - cli_sec[4])
    struct.pack_into("<II", out, cli_off + 8, new_meta_rva, len(rebuilt))

    cur_rva = cli_sec[2] + (new_cli_size + align - 1) // align * align
    cur_off = tail_off
    for sec in sections[cli_idx + 1:]:
        _, vs, va, rs, rp = sec
        if cur_rva % align:
            cur_rva += align - (cur_rva % align)
        struct.pack_into("<I", out, sec[0] + 8, rs)       # VirtualSize
        struct.pack_into("<I", out, sec[0] + 12, cur_rva) # VirtualAddress
        struct.pack_into("<I", out, sec[0] + 16, rs)      # SizeOfRawData
        struct.pack_into("<I", out, sec[0] + 20, cur_off) # PointerToRawData
        cur_rva += (rs + align - 1) // align * align
        cur_off += rs
    struct.pack_into("<I", out, opt + 56, (cur_rva + align - 1) // align * align)

    pathlib.Path(path).write_bytes(out)
    return len(rel_map), len(positions)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else (
        "D:/UserDoc/Downloads/QuarkDownload/ArkhamUI-New-win64/"
        "data_ArkhamApp_windows_x86_64/ArkhamApp.dll"
    )
    data, streams, hdr, sections, items, by_off, refs, total = analyze(path)
    us_start, us_size = streams["#US"]
    zh = [(off - us_start, text) for off, text, _, _ in items if ZH.search(text)]
    referenced = [(off, text) for off, text in zh if off in refs]
    print("methods:", len(read_metadata_tables(data, streams['#~'][0])[0]))
    print("ldstr instructions:", total, "distinct #US tokens:", len(refs))
    print("Chinese #US strings:", len(zh), "referenced by ldstr:", len(referenced))
    json.dump({str(off): {"zh": text, "refs": len(refs.get(off, []))} for off, text in referenced},
              open("work/dll_zh_refs.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for s in ["开始新的调查", "加入联机游戏", "牌组工坊", "继续调查", "退出游戏", "设置", "成就"]:
        offs = [o for o, t in referenced if t == s]
        print(" ", s, [(hex(o), len(refs[o])) for o in offs])


if __name__ == "__main__":
    main()
