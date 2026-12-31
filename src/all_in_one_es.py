#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ArkhamUI-New 全量西班牙语一键安装 / 还原程序。

整合此前全部交付物：
  1. 三个西语模组（pod-es / slh-es / yc5-es，含西语重绘卡图）
  2. 界面 / 操作 / 剧情 / 遭遇卡 / 卡表全量西语资源（8 JSON + 188 JSON）
  3. 宿主程序 ArkhamApp.dll 硬编码 UI 西语补丁
  4. Godot 主 PCK 内嵌资源同步 + 增量包退役
所有资源均内嵌于本 exe，无需外部文件、无需安装 Python。
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time
import zipfile

# Make sure Chinese output is readable on Windows consoles.
if os.name == "nt" and sys.stdout is not None:
    try:
        os.system("chcp 65001 >nul")
    except Exception:
        pass
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# The bundled helper modules sit next to this script (or in sys._MEIPASS).
_HERE = pathlib.Path(getattr(sys, "_MEIPASS", pathlib.Path(__file__).resolve().parent))
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import apply_ui_es  # noqa: E402
import apply_story_es  # noqa: E402
import patch_pck_es  # noqa: E402
import apply_dll_es  # noqa: E402

DEFAULT_CLIENT = pathlib.Path(r"D:\UserDoc\Downloads\QuarkDownload\ArkhamUI-New-win64")
MODS = ("pod-es", "slh-es", "yc5-es")
ZH = re.compile(r"[\u4e00-\u9fff]")


def resource_root() -> pathlib.Path:
    return _HERE / "resources"


def userdata_dir() -> pathlib.Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return pathlib.Path(appdata) / "ArkhamUI-New" / "userdata"
    return pathlib.Path.home() / "AppData" / "Roaming" / "ArkhamUI-New" / "userdata"


def find_client(explicit: str | None) -> pathlib.Path:
    candidates = []
    if explicit:
        candidates.append(pathlib.Path(explicit))
    candidates.append(DEFAULT_CLIENT)
    # Auto-discover a client folder containing 诡镇奇谈.exe and 诡镇奇谈.pck
    for base in [pathlib.Path("D:/UserDoc/Downloads/QuarkDownload"),
                 pathlib.Path.home() / "Downloads",
                 pathlib.Path("C:/")]:
        if not base.is_dir():
            continue
        try:
            for p in base.iterdir():
                if p.is_dir() and (p / "诡镇奇谈.exe").is_file() and (p / "诡镇奇谈.pck").is_file():
                    candidates.append(p)
        except Exception:
            continue
    seen = set()
    for p in candidates:
        key = str(p).lower()
        if key in seen:
            continue
        seen.add(key)
        if (p / "game" / "assets").is_dir() and (p / "诡镇奇谈.pck").is_file():
            return p
    raise FileNotFoundError(
        "未找到 ArkhamUI-New 客户端目录。请用 --client <客户端目录> 指定安装路径。\n"
        f"已检查：{DEFAULT_CLIENT}"
    )


def game_running() -> list[int]:
    """Return PIDs of the running game process (Windows)."""
    if os.name != "nt":
        return []
    try:
        out = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True, timeout=15, check=False
        ).stdout.decode("utf-8", errors="replace")
    except Exception:
        return []
    pids = []
    for line in out.splitlines():
        if "诡镇奇谈" in line or "ArkhamUI-New-win64" in line or "ArkhamHorror" in line:
            m = re.search(r'"(\d+)"', line)
            if m:
                pids.append(int(m.group(1)))
    return pids


def stop_game(auto_close: bool = True) -> bool:
    pids = game_running()
    if not pids:
        return True
    print(f"[!] 检测到游戏正在运行（PID: {', '.join(map(str, pids))}）。")
    if not auto_close:
        return False
    for pid in pids:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, check=False)
    time.sleep(1.0)
    if game_running():
        print("[错误] 无法自动关闭游戏，请先手动退出游戏后重试。")
        return False
    print("    已自动关闭游戏以释放 PCK / DLL 文件占用。")
    return True


def install_mods(dry_run: bool = False) -> list[str]:
    mods_dir = userdata_dir() / "mods"
    res = resource_root() / "mods"
    installed = []
    for name in MODS:
        zpath = res / f"{name}.zip"
        if not zpath.is_file():
            print(f"  [跳过] 缺少内嵌模组 {zpath.name}")
            continue
        dest = mods_dir / name
        if dry_run:
            installed.append(name)
            print(f"  [预演] 模组 {name} -> {dest}")
            continue
        # Remove stale files from a previous version of the same mod.
        if dest.is_dir():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zpath) as zf:
            zf.extractall(mods_dir)
        installed.append(name)
        print(f"  [OK] 模组 {name} 已安装（含西语卡图）")
    return installed


def restore_mods() -> int:
    mods_dir = userdata_dir() / "mods"
    n = 0
    for name in MODS:
        dest = mods_dir / name
        if dest.is_dir():
            shutil.rmtree(dest)
            n += 1
            print(f"  [还原] 移除模组 {name}")
    return n


def run_core_patch(client: pathlib.Path, dry_run: bool, restore: bool) -> int:
    # Point apply_ui_es at our bundled resources directory.
    apply_ui_es.__file__ = str(_HERE / "apply_ui_es.py")
    argv = ["apply_ui_es.py", str(client)]
    if dry_run:
        argv.append("--dry-run")
    if restore:
        argv.append("--restore")
    old = sys.argv
    sys.argv = argv
    try:
        return apply_ui_es.main()
    finally:
        sys.argv = old


def check_zh(client: pathlib.Path) -> int:
    assets = client / "game" / "assets"
    n = 0
    for p in assets.rglob("*.json"):
        if p.name.endswith(".es-backup"):
            continue
        try:
            s = p.read_text(encoding="utf-8")
        except Exception:
            continue
        n += len(ZH.findall(s))
    return n


def main() -> int:
    ap = argparse.ArgumentParser(description="ArkhamUI-New 全量西班牙语一键安装 / 还原")
    ap.add_argument("--client", help="客户端安装目录（默认自动检测）")
    ap.add_argument("--dry-run", action="store_true", help="只校验不写入")
    ap.add_argument("--restore", action="store_true", help="还原全部原始文件")
    ap.add_argument("--no-pause", action="store_true", help="结束后不等待按键")
    ap.add_argument("--no-close-game", action="store_true", help="不自动关闭运行中的游戏")
    args = ap.parse_args()

    print("=" * 66)
    print("  ArkhamUI-New 全量西班牙语一键安装程序")
    print("  界面 / 操作 / 战役剧情 / 遭遇卡 / 卡表 / 模组 / 卡图")
    print("=" * 66)

    client = find_client(args.client)
    print(f"客户端目录：{client}")
    print(f"模组目录　：{userdata_dir() / 'mods'}")
    print(f"模式　　　：{'还原' if args.restore else ('预演' if args.dry_run else '安装')}\n")

    if not args.dry_run and not stop_game(not args.no_close_game):
        return 1

    t0 = time.time()
    try:
        if args.restore:
            print("[1/2] 还原游戏资源、PCK 与宿主 DLL ...")
            rc = run_core_patch(client, False, True)
            if rc:
                return rc
            print("[2/2] 移除已安装的西语模组 ...")
            restore_mods()
            print(f"\n还原完成，耗时 {time.time() - t0:.1f} 秒。运行游戏即可恢复原始中文。")
            return 0

        print("[1/3] 安装三个西语模组（含西语重绘卡图）...")
        install_mods(args.dry_run)

        print("\n[2/3] 安装界面 / 剧情 / 遭遇卡 / 卡表 / DLL / PCK 补丁 ...")
        rc = run_core_patch(client, args.dry_run, False)
        if rc:
            return rc

        print("\n[3/3] 校验 ...")
        if not args.dry_run:
            zh = check_zh(client)
            print(f"  游戏 JSON 中文残留：{zh} 条")
            if zh:
                print("  [警告] 仍有中文残留，请检查客户端是否为预期版本。")
        print(f"\n全部完成，耗时 {time.time() - t0:.1f} 秒。")
        if not args.dry_run:
            print("现在可以启动游戏，界面、剧情、遭遇卡与卡图均为西班牙语。")
    except Exception as e:
        print(f"\n[失败] {type(e).__name__}: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 1

    if not args.no_pause and sys.stdin.isatty():
        try:
            input("\n按回车键关闭窗口...")
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
