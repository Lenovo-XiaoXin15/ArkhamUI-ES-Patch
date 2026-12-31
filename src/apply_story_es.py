#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Apply the Spanish campaign-story / encounter-card translation map to all
JSON assets under game/assets, and restore from .es-backup when requested.
"""
from __future__ import annotations

import collections
import json
import pathlib
import re
import shutil

ZH = re.compile(r"[\u4e00-\u9fff]")
BACKUP_SUFFIX = ".es-backup"
TOKEN = re.compile(
    r"\[[a-z0-9_]+\]|\{\{[^}]+\}\}|\{[^{}]+\}|<[A-Za-z][^>]*>|"
    r"alt='[^']*'|alt=\"[^\"]*\"|src='[^']*'|src=\"[^\"]*\""
)

# All JSON strings (including developer notes and keyword patterns) are translated.
SKIP_PREFIXES = ()
SKIP_EXACT = set()

# Official ArkhamDB ES translations where {中文关键词} maps to [[Táctica]] etc.
SKIP_VALIDATE = {
    "变异。 [reaction]在你打出一张{策略}或{技巧}事件时，横置查克·费格斯：选择一项——\n- 该事件获得：“快速。仅能在你的回合内使用。”\n- 该事件打出的资源费用减少2点。\n- 你在该事件的结算期间执行技能检定时，得到技能值+2。",
    "变异。 [reaction]在你打出一张{策略}或{技巧}事件时，横置查克·费格斯：选择二项——\n- 该事件获得：“快速。仅能在你的回合内使用。”\n- 该事件打出的资源费用减少2点。\n- 你在该事件的结算期间执行技能检定时，得到技能值+2。",
}


def _should_skip(s: str) -> bool:
    return s in SKIP_EXACT or any(s.startswith(p) for p in SKIP_PREFIXES)


def validate_pair(old: str, new: str) -> str | None:
    if old in SKIP_VALIDATE:
        return None
    if ZH.search(new):
        return "CHINESE_REMAINS"
    # Compare structural tokens (icons, placeholders, HTML tags, img src).
    def toks(s):
        s = re.sub(r"alt='[^']*'|alt=\"[^\"]*\"", "alt=<T>", s)
        return collections.Counter(TOKEN.findall(s))
    if toks(old) != toks(new):
        return "TOKEN_MISMATCH"
    return None


def replace_in_obj(obj, mapping, es_set, stats):
    if isinstance(obj, str):
        if ZH.search(obj) and obj in mapping and not _should_skip(obj):
            new = mapping[obj]
            err = validate_pair(obj, new)
            if err:
                stats["errors"].append((err, obj[:80], new[:80]))
                return obj
            stats["replaced"] += 1
            stats["matched"] += 1
            return new
        if ZH.search(obj):
            stats["skipped"] += 1
        elif obj in es_set:
            stats["matched"] += 1
        return obj
    if isinstance(obj, dict):
        return {k: replace_in_obj(v, mapping, es_set, stats) for k, v in obj.items()}
    if isinstance(obj, list):
        return [replace_in_obj(v, mapping, es_set, stats) for v in obj]
    return obj


def apply_story(client, mapping_path, dry_run=False):
    """Return (files_changed, strings_replaced, skipped, errors, candidate_rel_paths).

    candidate_rel_paths includes every file that either changed or already contains
    translated strings, so PCK synchronisation never depends on a single run's deltas.
    """
    assets = pathlib.Path(client) / "game" / "assets"
    mapping = json.loads(pathlib.Path(mapping_path).read_text(encoding="utf-8"))
    es_set = set(mapping.values())
    stats = {"replaced": 0, "skipped": 0, "matched": 0, "errors": []}
    changed = []
    candidates = []
    for p in sorted(assets.rglob("*.json")):
        if p.name.endswith(BACKUP_SUFFIX):
            continue
        try:
            raw = p.read_text(encoding="utf-8")
            data = json.loads(raw)
        except Exception:
            continue
        before = stats["replaced"]
        before_matched = stats["matched"]
        new_data = replace_in_obj(data, mapping, es_set, stats)
        if stats["matched"] > before_matched:
            candidates.append(p.relative_to(assets).as_posix())
        if stats["replaced"] == before:
            continue
        changed.append(p.relative_to(assets).as_posix())
        if dry_run:
            continue
        bak = p.with_name(p.name + BACKUP_SUFFIX)
        if not bak.is_file():
            shutil.copy2(p, bak)
        out = json.dumps(new_data, ensure_ascii=False, separators=(",", ":")) + "\n"
        p.write_text(out, encoding="utf-8")
    return len(changed), stats["replaced"], stats["skipped"], stats["errors"], candidates


def restore_story(client):
    assets = pathlib.Path(client) / "game" / "assets"
    n = 0
    for bak in sorted(assets.rglob("*" + BACKUP_SUFFIX)):
        dst = bak.with_name(bak.name[:-len(BACKUP_SUFFIX)])
        shutil.copy2(bak, dst)
        n += 1
    return n


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("client")
    ap.add_argument("--mapping", default="work/story_es_all.json")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--restore", action="store_true")
    a = ap.parse_args()
    if a.restore:
        print("restored", restore_story(a.client), "files")
    else:
        files, n, sk, errs, _ = apply_story(a.client, a.mapping, dry_run=a.dry_run)
        print(f"{'DRY RUN' if a.dry_run else 'APPLIED'}: files={files} replaced={n} skipped_internal={sk} errors={len(errs)}")
        for e in errs[:10]:
            print("  ERR", e)
