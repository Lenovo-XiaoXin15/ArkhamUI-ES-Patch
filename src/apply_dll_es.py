#!/usr/bin/env python3
"""Apply or restore the Spanish hardcoded-UI patch for ArkhamApp.dll."""
import argparse
import json
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import patch_dll_es  # noqa: E402

DLL_REL = "data_ArkhamApp_windows_x86_64/ArkhamApp.dll"
BACKUP_SUFFIX = ".es-backup"


def apply(client, mapping_path, dry_run=False):
    dll = pathlib.Path(client) / DLL_REL
    if not dll.is_file():
        print(f"  [SKIP] missing {dll}")
        return 0, 0
    bak = dll.with_name(dll.name + BACKUP_SUFFIX)
    # Always base the patch on the pristine backup so repeated runs are idempotent.
    target = dll
    tmp = None
    if bak.is_file() and dll.stat().st_size != bak.stat().st_size:
        if dry_run:
            import tempfile
            fd, tmp = tempfile.mkstemp(suffix=".dll")
            import os
            os.close(fd)
            shutil.copy2(bak, tmp)
            target = pathlib.Path(tmp)
        else:
            shutil.copy2(bak, dll)
    mapping = json.load(open(mapping_path, encoding="utf-8"))
    try:
        return patch_dll_es.apply_dll_patch(target, mapping, dry_run=dry_run)
    finally:
        if tmp:
            pathlib.Path(tmp).unlink(missing_ok=True)


def restore(client):
    dll = pathlib.Path(client) / DLL_REL
    bak = dll.with_name(dll.name + BACKUP_SUFFIX)
    if not bak.is_file():
        return False
    shutil.copy2(bak, dll)
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("client", help="ArkhamUI-New client directory")
    ap.add_argument("--mapping", default=str(pathlib.Path(__file__).resolve().parent / "dll_es_map.json"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--restore", action="store_true")
    args = ap.parse_args()
    if args.restore:
        print(f"  {'restored' if restore(args.client) else 'no backup'} dll: {DLL_REL}")
    else:
        n, refs = apply(args.client, args.mapping, dry_run=args.dry_run)
        print(f"  [DLL {'DRY RUN' if args.dry_run else 'PATCHED'}] {DLL_REL}: "
              f"strings={n} ldstr_refs={refs}")


if __name__ == "__main__":
    main()
