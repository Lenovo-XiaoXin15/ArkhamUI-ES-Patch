#!/usr/bin/env python3
"""Inspect the .NET #US (user string) heap of ArkhamApp.dll."""
import collections
import json
import pathlib
import re
import struct
import sys

ZH = re.compile(r"[\u4e00-\u9fff]")


def read_pe(path):
    data = pathlib.Path(path).read_bytes()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    assert data[pe:pe + 4] == b"PE\0\0"
    nsec, = struct.unpack_from("<H", data, pe + 6)
    opt_size, = struct.unpack_from("<H", data, pe + 20)
    opt = pe + 24
    magic, = struct.unpack_from("<H", data, opt)
    assert magic == 0x20B, f"Expected PE32+, got {magic:#x}"
    dd = opt + 112
    cli_rva, cli_size = struct.unpack_from("<II", data, dd + 14 * 8)
    sec_off = opt + opt_size
    sections = []
    for i in range(nsec):
        s = sec_off + i * 40
        vsize, vaddr, rsize, rptr = struct.unpack_from("<IIII", data, s + 8)
        sections.append((vaddr, vsize, rptr, rsize))

    def rva2off(rva):
        for vaddr, vsize, rptr, rsize in sections:
            if vaddr <= rva < vaddr + max(vsize, rsize):
                return rptr + (rva - vaddr)
        raise ValueError(f"RVA {rva:#x} not in any section")

    cli = rva2off(cli_rva)
    meta_rva, meta_size = struct.unpack_from("<II", data, cli + 8)
    meta = rva2off(meta_rva)
    assert data[meta:meta + 4] == b"BSJB"
    vlen, = struct.unpack_from("<I", data, meta + 12)
    p = meta + 16 + vlen + 2
    nstreams, = struct.unpack_from("<H", data, p)
    p += 2
    streams = {}
    for _ in range(nstreams):
        soff, ssize = struct.unpack_from("<II", data, p)
        p += 8
        e = data.index(b"\0", p)
        name = data[p:e].decode("ascii")
        p = e + 1
        p = (p + 3) & ~3
        streams[name] = (meta + soff, ssize)
    return data, streams, (cli, meta, meta_size)


def read_compressed(data, pos):
    b0 = data[pos]
    if b0 & 0x80 == 0:
        return b0, pos + 1
    if b0 & 0x40 == 0:
        return ((b0 & 0x3F) << 8) | data[pos + 1], pos + 2
    return ((b0 & 0x1F) << 24) | (data[pos + 1] << 16) | (data[pos + 2] << 8) | data[pos + 3], pos + 4


def parse_us(data, start, size):
    end = start + size
    assert data[start] == 0
    pos = start + 1
    items = []
    while pos < end:
        item_off = pos
        length, pos = read_compressed(data, pos)
        # .NET #US: length counts UTF-16 bytes PLUS 1 trailing flag byte
        raw = data[pos:pos + length]
        if len(raw) != length:
            raise ValueError(f"Truncated string at {item_off:#x}, len={length}")
        pos += length
        nchars = (length - 1) // 2
        text = raw[:nchars * 2].decode("utf-16le", "replace")
        flag = raw[-1]
        items.append((item_off, text, flag, raw))
    return items


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else (
        "D:/UserDoc/Downloads/QuarkDownload/ArkhamUI-New-win64/"
        "data_ArkhamApp_windows_x86_64/ArkhamApp.dll"
    )
    data, streams, hdr = read_pe(path)
    print("streams:", {k: (hex(v[0]), v[1]) for k, v in streams.items()})
    us_start, us_size = streams["#US"]
    items = parse_us(data, us_start, us_size)
    print("total #US strings:", len(items))
    zh = [(off, text, flag) for off, text, flag, _ in items if ZH.search(text)]
    print("strings with Chinese:", len(zh))
    print("unique Chinese strings:", len(set(t for _, t, _ in zh)))
    print("flags:", collections.Counter(f for _, _, f, _ in items))
    print("zh length buckets:", collections.Counter(
        "1-4" if len(t) <= 4 else "5-12" if len(t) <= 12 else "13-40" if len(t) <= 40 else "41+"
        for _, t, _ in zh
    ))
    out = pathlib.Path("work/dll_zh_strings.json")
    out.write_text(json.dumps({t: off for off, t, _ in zh}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved:", out)
    print("sample:")
    for off, text, flag in zh[:60]:
        print(f"  {off:#08x} [{len(text):3d}] f={flag} {text[:90]}")


if __name__ == "__main__":
    main()
