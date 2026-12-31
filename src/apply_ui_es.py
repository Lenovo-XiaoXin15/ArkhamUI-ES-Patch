#!/usr/bin/env python3
"""Apply or restore the Spanish UI/operation localization patch for ArkhamUI-New."""
import argparse
import collections
import json
import pathlib
import re
import shutil
import sys

try:
    import patch_pck_es
    import apply_dll_es
    import apply_story_es
except ImportError:  # pragma: no cover - packaged alongside this script
    patch_pck_es = None
    apply_dll_es = None
    apply_story_es = None

ZH = re.compile(r"[\u4e00-\u9fff]")
TOKEN = re.compile(r"\{\{[^}]+\}\}|\{'\{'\}[^}]*\{'\}'\}|\{[^{}]+\}|<[A-Za-z][^>]*>|\[[a-z_]+\]")
BACKUP_SUFFIX = ".es-backup"
SEG = re.compile(r"\[(\d+)\]|([^.\[\]]+)")

# asset-relative target -> (resource file, mapping mode)
TARGETS = {
    "build-data/locale-zh-cn.json": ("locale-bds.json", "struct"),
    "data/locale-zh.json": ("locale-zh-ui.json", "path"),
    "data/locale-zh-extra.json": ("locale-zh-extra.json", "struct"),
    "build-data/metadata-zh-cn.json": ("metadata.json", "path"),
    "data/campaign-setup-zh.json": ("campaign-setup.json", "struct"),
    "data/campaigns-catalog.json": ("campaigns-catalog.json", "path"),
    "data/keyword-tips.json": ("keyword-tips.json", "struct"),
    "data/changelog-zh.json": ("changelog.json", "struct"),
}


def parse_path(path: str):
    parts = []
    for idx, name in SEG.findall(path.lstrip(".")):
        parts.append(int(idx) if idx else name)
    return parts


def get_by_path(root, parts):
    cur = root
    for p in parts:
        if isinstance(p, int):
            if not isinstance(cur, list) or p >= len(cur):
                return None
            cur = cur[p]
        else:
            if not isinstance(cur, dict) or p not in cur:
                return None
            cur = cur[p]
    return cur


def set_by_path(root, parts, value):
    cur = root
    for p in parts[:-1]:
        cur = cur[p]
    last = parts[-1]
    cur[last] = value


def get_by_literal_dots(root, key):
    cur = root
    for seg in key.split("."):
        if not isinstance(cur, dict) or seg not in cur:
            return None
        cur = cur[seg]
    return cur


def collect_path_mode(root, mapping):
    pairs = []
    for key, new in mapping.items():
        parts = parse_path(key)
        old = get_by_path(root, parts)
        if old is None:
            old = get_by_literal_dots(root, key)
            if old is not None:
                parts = key.split(".")
        if old is None:
            continue
        if isinstance(old, dict):
            if "name" in old:
                pairs.append((parts + ["name"], old["name"], new))
        elif isinstance(old, str):
            pairs.append((parts, old, new))
    return pairs


def collect_struct_mode(mapping, data, path=()):
    pairs = []
    if isinstance(mapping, dict):
        for k, v in mapping.items():
            if isinstance(data, dict) and k in data:
                pairs.extend(collect_struct_mode(v, data[k], path + (k,)))
    elif isinstance(mapping, list):
        for i, v in enumerate(mapping):
            if isinstance(data, list) and i < len(data):
                pairs.extend(collect_struct_mode(v, data[i], path + (i,)))
    elif isinstance(mapping, str):
        if isinstance(data, str):
            pairs.append((list(path), data, mapping))
        elif isinstance(data, dict) and isinstance(data.get("name"), str):
            pairs.append((list(path) + ["name"], data["name"], mapping))
    return pairs


def validate(pairs, label):
    issues = []
    for parts, old, new in pairs:
        if ZH.search(new):
            issues.append((parts, "CHINESE_REMAINS", new))
        if collections.Counter(TOKEN.findall(old)) != collections.Counter(TOKEN.findall(new)):
            issues.append((parts, "TOKEN_MISMATCH", f"{old!r} -> {new!r}"))
    if issues:
        print(f"  [FAIL] {label}: {len(issues)} issues", file=sys.stderr)
        for p, kind, detail in issues[:15]:
            print(f"    {kind} {'.'.join(map(str, p))}: {detail[:180]}", file=sys.stderr)
        return False
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("client", nargs="?", help="ArkhamUI-New client directory")
    ap.add_argument("--dry-run", action="store_true", help="validate without writing")
    ap.add_argument("--restore", action="store_true", help="restore original files from .es-backup")
    args = ap.parse_args()

    here = pathlib.Path(__file__).resolve().parent
    if not args.client:
        ap.error("Please specify the client directory")

    assets = pathlib.Path(args.client) / "game" / "assets"
    if not assets.is_dir():
        ap.error(f"Assets directory not found: {assets}")

    resources = here / "resources"
    total_files = total_strings = 0

    if args.restore:
        print("Restoring original UI files...")
        if patch_pck_es is not None:
            for rel in patch_pck_es.PCK_FILES:
                p = pathlib.Path(args.client) / rel
                print(f"  {'restored' if patch_pck_es.restore_pck(p) else 'no backup'} pck: {rel}")
            print(
                f"  {'restored' if patch_pck_es.restore_delta_pck(args.client) else 'no backup'} pck: "
                f"{patch_pck_es.DELTA_PCK}"
            )
        if apply_dll_es is not None:
            print(
                f"  {'restored' if apply_dll_es.restore(args.client) else 'no backup'} dll: "
                f"{apply_dll_es.DLL_REL}"
            )
        if apply_story_es is not None:
            n = apply_story_es.restore_story(args.client)
            print(f"  restored all .es-backup assets: {n} files")
            total_files += n
        else:
            for rel in TARGETS:
                dst = assets / rel
                bak = dst.with_name(dst.name + BACKUP_SUFFIX)
                if bak.is_file():
                    shutil.copy2(bak, dst)
                    total_files += 1
                    print(f"  restored: {rel}")
                else:
                    print(f"  no backup: {rel}")
        print(f"Restored {total_files} files.")
        return 0

    for rel, (res_name, mode) in TARGETS.items():
        res_path = resources / res_name
        dst = assets / rel
        if not res_path.is_file():
            print(f"  [SKIP] missing resource {res_path}")
            continue
        if not dst.is_file():
            print(f"  [SKIP] missing target {dst}")
            continue
        mapping = json.load(open(res_path, encoding="utf-8"))
        data = json.load(open(dst, encoding="utf-8"))
        pairs = collect_path_mode(data, mapping) if mode == "path" else collect_struct_mode(mapping, data)
        if not pairs:
            print(f"  [SKIP] no matching keys: {rel}")
            continue
        if not validate(pairs, rel):
            return 1
        print(f"  [OK] {rel}: {len(pairs)} strings validated")
        total_files += 1
        total_strings += len(pairs)
        if args.dry_run:
            continue
        bak = dst.with_name(dst.name + BACKUP_SUFFIX)
        if not bak.is_file():
            shutil.copy2(dst, bak)
        for parts, _, new in pairs:
            set_by_path(data, parts, new)
        tmp = dst.with_name(dst.name + ".es-tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        tmp.replace(dst)
        print(f"       written (backup: {bak.name})")

    print(f"{'DRY RUN' if args.dry_run else 'APPLIED'}: {total_files} files, {total_strings} strings")

    story_changed = []
    if apply_story_es is not None:
        story_map = resources / "story-es.json"
        if story_map.is_file():
            nfiles, nstrings, nskip, errs, story_changed = apply_story_es.apply_story(
                args.client, story_map, dry_run=args.dry_run
            )
            if errs:
                print(f"  [FAIL] story patch: {len(errs)} validation errors", file=sys.stderr)
                return 1
            print(
                f"  [{'DRY RUN' if args.dry_run else 'APPLIED'}] story/encounter: "
                f"files={nfiles} strings={nstrings} internal_skipped={nskip}"
            )

    # Godot loads res://assets/* from the PCK before the filesystem, so the
    # embedded copies must be updated too (otherwise the UI stays Chinese).
    if patch_pck_es is not None:
        payloads = {}
        for res_name, rel in patch_pck_es.TARGETS.items():
            src = assets / rel
            if src.is_file():
                payloads[res_name] = src.read_bytes()
        for rel in story_changed:
            src = assets / rel
            if src.is_file():
                payloads["assets/" + rel] = src.read_bytes()
        for rel in patch_pck_es.PCK_FILES:
            p = pathlib.Path(args.client) / rel
            if not p.is_file():
                print(f"  [SKIP] missing pck: {rel}")
                continue
            matched, appended, skipped, nbytes = patch_pck_es.patch_pck(
                p, payloads, dry_run=args.dry_run
            )
            verb = "DRY RUN" if args.dry_run else "PATCHED"
            print(
                f"  [PCK {verb}] {rel}: matched={matched} appended={appended} "
                f"unchanged={skipped} bytes={nbytes}"
            )
        state = patch_pck_es.retire_delta_pck(args.client, dry_run=args.dry_run)
        print(f"  [PCK {verb}] {patch_pck_es.DELTA_PCK}: {state}")
    if apply_dll_es is not None:
        mapping = resources / "dll-es.json"
        if mapping.is_file():
            n, refs = apply_dll_es.apply(args.client, mapping, dry_run=args.dry_run)
            verb = "DRY RUN" if args.dry_run else "PATCHED"
            print(f"  [DLL {verb}] {apply_dll_es.DLL_REL}: strings={n} ldstr_refs={refs}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
