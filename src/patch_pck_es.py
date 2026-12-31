#!/usr/bin/env python3
"""Patch Spanish UI resources embedded in Godot 4.5.1 PCK v3 packs.

Godot's FileAccess::open() checks PackedData (PCK) before the real filesystem,
so editing game/assets/*.json alone has no effect. This module appends the
Spanish JSON payloads to the end of each PCK and updates the corresponding
plain-text directory records (offset/size/md5) without moving the directory
or altering the header, so every other entry stays byte-identical.
"""
import argparse
import hashlib
import json
import pathlib
import shutil
import struct
import sys

MAGIC = 0x43504447
PCK_FILES = ("诡镇奇谈.pck",)
# The launcher validates patches/0001.pck against the release size (72600500)
# and moves it to stale-patches when modified, so it must be retired intact
# rather than appended to; the main PCK then supplies all Spanish resources.
DELTA_PCK = "game/patches/0001.pck"
DELTA_RELEASE_SIZE = 72600500
STALE_DIR = "game/updates/stale-patches"
BACKUP_SUFFIX = ".es-backup"

# res:// path -> game/assets relative path
TARGETS = {
    "assets/build-data/locale-zh-cn.json": "build-data/locale-zh-cn.json",
    "assets/data/locale-zh.json": "data/locale-zh.json",
    "assets/data/locale-zh-extra.json": "data/locale-zh-extra.json",
    "assets/build-data/metadata-zh-cn.json": "build-data/metadata-zh-cn.json",
    "assets/data/campaign-setup-zh.json": "data/campaign-setup-zh.json",
    "assets/data/campaigns-catalog.json": "data/campaigns-catalog.json",
    "assets/data/keyword-tips.json": "data/keyword-tips.json",
    "assets/data/changelog-zh.json": "data/changelog-zh.json",
}


def parse_pck(path):
    """Return (header, entries) for a Godot PCK v2/v3 pack."""
    size = pathlib.Path(path).stat().st_size
    with open(path, "rb") as f:
        head = f.read(0x70)
        magic, version, maj, minor, patch, flags, file_base, dir_off = struct.unpack_from(
            "<5IIQQ", head, 0
        )
        if magic != MAGIC or version not in (2, 3):
            raise ValueError(f"Unsupported PCK header in {path}: magic={magic:#x} version={version}")
        if version == 3:
            dir_abs = dir_off
        else:
            dir_abs = 0x70 + 4 * 16
        f.seek(dir_abs)
        raw = f.read(size - dir_abs)
        count, = struct.unpack_from("<I", raw, 0)
        pos = 4
        entries = []
        for _ in range(count):
            entry_pos = dir_abs + pos
            sl, = struct.unpack_from("<I", raw, pos)
            if sl < 4 or sl > 4096 or pos + 4 + sl + 36 > len(raw):
                raise ValueError(f"Corrupt directory entry at {entry_pos} in {path}")
            name = raw[pos + 4:pos + 4 + sl].split(b"\x00")[0].decode("utf-8")
            ofs, esize = struct.unpack_from("<QQ", raw, pos + 4 + sl)
            md5 = raw[pos + 4 + sl + 16:pos + 4 + sl + 32]
            eflags, = struct.unpack_from("<I", raw, pos + 4 + sl + 32)
            entries.append({
                "path": name,
                "ofs": ofs,
                "size": esize,
                "md5": md5,
                "flags": eflags,
                "entry_pos": entry_pos,
                "name_len": sl,
                "abs_pos": file_base + ofs,
            })
            pos += 4 + sl + 36
        # Appended Spanish payloads legitimately follow the directory.
        if pos > len(raw):
            raise ValueError(f"Directory extends past EOF in {path}")
    header = {
        "version": version,
        "engine": (maj, minor, patch),
        "flags": flags,
        "file_base": file_base,
        "dir_abs": dir_abs,
        "file_count": count,
        "size": size,
    }
    return header, entries


def read_entry(path, entry):
    with open(path, "rb") as f:
        f.seek(entry["abs_pos"])
        return f.read(entry["size"])


def patch_pck(pck_path, payloads, dry_run=False, make_backup=True):
    """Append payloads to PCK and redirect matching directory entries.

    payloads: dict[res_path] = bytes (or pathlib.Path)
    Returns (matched, appended, skipped, skipped_bytes).
    """
    pck_path = pathlib.Path(pck_path)
    header, entries = parse_pck(pck_path)
    by_path = {e["path"]: e for e in entries}
    matched = appended = skipped = skipped_bytes = 0
    updates = []

    for res_path, data in payloads.items():
        if isinstance(data, pathlib.Path):
            data = data.read_bytes()
        entry = by_path.get(res_path)
        if entry is None:
            continue
        matched += 1
        if entry["size"] == len(data) and entry["abs_pos"] + entry["size"] <= header["size"]:
            if hashlib.md5(data).digest() == entry["md5"]:
                skipped += 1
                continue
            if read_entry(pck_path, entry) == data:
                skipped += 1
                continue
        updates.append((entry, data))

    if dry_run or not updates:
        return matched, appended, skipped, skipped_bytes

    backup = pck_path.with_name(pck_path.name + BACKUP_SUFFIX)
    if make_backup and not backup.is_file():
        shutil.copy2(pck_path, backup)

    with open(pck_path, "r+b") as f:
        f.seek(0, 2)
        append_pos = f.tell()
        for entry, data in updates:
            f.seek(append_pos)
            f.write(data)
            new_ofs = append_pos - header["file_base"]
            new_md5 = hashlib.md5(data).digest()
            field_pos = entry["entry_pos"] + 4 + entry["name_len"]
            f.seek(field_pos)
            f.write(struct.pack("<QQ", new_ofs, len(data)))
            f.write(new_md5)
            append_pos += len(data)
            appended += 1
            skipped_bytes += len(data)
        f.flush()

    # Re-parse and verify all touched entries plus directory integrity.
    _, new_entries = parse_pck(pck_path)
    assert len(new_entries) == header["file_count"]
    new_by_path = {e["path"]: e for e in new_entries}
    for entry, data in updates:
        e = new_by_path[entry["path"]]
        assert e["size"] == len(data)
        assert e["md5"] == hashlib.md5(data).digest()
        assert read_entry(pck_path, e) == data
    return matched, appended, skipped, skipped_bytes


def restore_pck(pck_path):
    pck_path = pathlib.Path(pck_path)
    backup = pck_path.with_name(pck_path.name + BACKUP_SUFFIX)
    if not backup.is_file():
        return False
    shutil.copy2(backup, pck_path)
    return True


def retire_delta_pck(client, dry_run=False):
    """Move the release's delta PCK aside so it cannot override the main PCK.

    The launcher rejects any patches/0001.pck whose size differs from the
    release (log: "skipped: not part of this release"), and moves it into
    updates/stale-patches. Retiring it explicitly avoids loading stale Chinese
    copies while keeping a .es-backup for exact restoration.
    """
    root = pathlib.Path(client)
    delta = root / DELTA_PCK
    if not delta.is_file():
        return "absent"
    if delta.stat().st_size != DELTA_RELEASE_SIZE:
        # Already modified by an earlier patch run; move it out of patches/.
        backup = delta.with_name(delta.name + BACKUP_SUFFIX)
        if not backup.is_file():
            if not dry_run:
                shutil.copy2(delta, backup)
        if not dry_run:
            delta.unlink()
        return "retired-modified"
    backup = delta.with_name(delta.name + BACKUP_SUFFIX)
    if not backup.is_file():
        if not dry_run:
            shutil.copy2(delta, backup)
    stale = root / STALE_DIR
    if not dry_run:
        stale.mkdir(parents=True, exist_ok=True)
        target = stale / delta.name
        if target.is_file():
            target.unlink()
        shutil.move(str(delta), str(target))
    return "retired"


def restore_delta_pck(client):
    root = pathlib.Path(client)
    delta = root / DELTA_PCK
    backup = delta.with_name(delta.name + BACKUP_SUFFIX)
    if not backup.is_file():
        return False
    stale = root / STALE_DIR / delta.name
    if stale.is_file():
        stale.unlink()
    if delta.is_file():
        delta.unlink()
    shutil.copy2(backup, delta)
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("client", help="ArkhamUI-New client directory")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--restore", action="store_true")
    args = ap.parse_args()

    root = pathlib.Path(args.client)
    assets = root / "game" / "assets"

    if args.restore:
        for rel in PCK_FILES:
            p = root / rel
            print(f"  restore {rel}: {'OK' if restore_pck(p) else 'no backup'}")
        print(f"  restore {DELTA_PCK}: {'OK' if restore_delta_pck(root) else 'no backup'}")
        return 0

    payloads = {}
    for res_path, rel in TARGETS.items():
        src = assets / rel
        if not src.is_file():
            print(f"  [SKIP] missing Spanish source {src}", file=sys.stderr)
            continue
        payloads[res_path] = src.read_bytes()

    for rel in PCK_FILES:
        p = root / rel
        if not p.is_file():
            print(f"  [SKIP] missing {rel}")
            continue
        matched, appended, skipped, nbytes = patch_pck(p, payloads, dry_run=args.dry_run)
        verb = "DRY RUN" if args.dry_run else "PATCHED"
        print(f"  [{verb}] {rel}: matched={matched} appended={appended} unchanged={skipped} bytes={nbytes}")
    print(f"  [{('DRY RUN' if args.dry_run else 'RETIRED')}] {DELTA_PCK}: {retire_delta_pck(root, args.dry_run)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
