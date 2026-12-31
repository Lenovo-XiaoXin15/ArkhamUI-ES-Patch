#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ArkhamUI-New 全量西班牙语一键安装器（图形界面版）。

所有资源内嵌于 exe，无需 Python 或外部文件。
"""
from __future__ import annotations

import contextlib
import pathlib
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

# In --windowed builds stdout/stderr are None; install a GUI writer first.
_LOG_Q: queue.Queue = queue.Queue()


class _GuiWriter:
    def __init__(self, q: queue.Queue):
        self.q = q
        self._buf = ""

    def write(self, s: str):
        if not s:
            return
        self._buf += s.replace("\r\n", "\n").replace("\r", "\n")
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            self.q.put(("log", line))
        if self._buf:
            self.q.put(("log", self._buf))
            self._buf = ""

    def flush(self):
        if self._buf:
            self.q.put(("log", self._buf))
            self._buf = ""

    def reconfigure(self, **kwargs):
        pass

    def isatty(self):
        return False


_WRITER = _GuiWriter(_LOG_Q)
sys.stdout = _WRITER
sys.stderr = _WRITER

import all_in_one_es as CORE  # noqa: E402


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("ArkhamUI-New · 全量西班牙语一键安装器")
        self.root.geometry("760x580")
        self.root.minsize(620, 480)

        self.busy = False
        self.client_var = tk.StringVar()
        self.status_var = tk.StringVar(value="就绪")

        self._build_ui()
        self._auto_detect()
        self.root.after(60, self._poll)

    def _build_ui(self):
        style = ttk.Style()
        try:
            style.theme_use("vista")
        except Exception:
            pass

        top = ttk.Frame(self.root, padding=(18, 14, 18, 8))
        top.pack(fill="x")
        tk.Label(top, text="ArkhamUI-New 全量西班牙语一键安装器",
                 font=("Microsoft YaHei UI", 16, "bold")).pack(anchor="w")
        tk.Label(top, text="界面 · 操作 · 战役剧情 · 遭遇卡 · 卡表 · 模组 · 卡图　（单文件离线运行）",
                 font=("Microsoft YaHei UI", 9), foreground="#555").pack(anchor="w", pady=(4, 0))

        # Client path
        pathf = ttk.LabelFrame(self.root, text="客户端目录", padding=12)
        pathf.pack(fill="x", padx=18, pady=8)
        row = ttk.Frame(pathf)
        row.pack(fill="x")
        self.path_entry = ttk.Entry(row, textvariable=self.client_var, font=("Consolas", 10))
        self.path_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ttk.Button(row, text="浏览…", width=9, command=self._browse).pack(side="left", padx=(0, 6))
        ttk.Button(row, text="自动检测", width=10, command=self._auto_detect).pack(side="left")

        # Actions
        act = ttk.Frame(self.root, padding=(18, 2, 18, 6))
        act.pack(fill="x")
        self.btn_install = ttk.Button(act, text="一键安装全部西语内容", command=lambda: self._start("install"))
        self.btn_install.pack(side="left", padx=(0, 8))
        self.btn_dry = ttk.Button(act, text="预演校验", width=12, command=lambda: self._start("dry"))
        self.btn_dry.pack(side="left", padx=(0, 8))
        self.btn_restore = ttk.Button(act, text="还原原始中文", width=14, command=lambda: self._start("restore"))
        self.btn_restore.pack(side="left", padx=(0, 8))
        ttk.Button(act, text="退出", width=8, command=self.root.destroy).pack(side="right")

        # Progress
        prog = ttk.Frame(self.root, padding=(18, 2, 18, 6))
        prog.pack(fill="x")
        self.prog = ttk.Progressbar(prog, mode="determinate", maximum=100)
        self.prog.pack(fill="x", pady=(0, 4))
        tk.Label(prog, textvariable=self.status_var, font=("Microsoft YaHei UI", 9), anchor="w").pack(fill="x")

        # Log
        logf = ttk.LabelFrame(self.root, text="运行日志", padding=8)
        logf.pack(fill="both", expand=True, padx=18, pady=(4, 14))
        self.log = tk.Text(logf, wrap="word", height=14, font=("Consolas", 9),
                           bg="#1e1e1e", fg="#e6e6e6", insertbackground="#e6e6e6",
                           relief="flat", padx=8, pady=6)
        sb = ttk.Scrollbar(logf, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        self.log.tag_config("err", foreground="#ff7b72")
        self.log.tag_config("ok", foreground="#7ee787")

        self._append("程序已就绪。点击「一键安装全部西语内容」即可自动完成全部安装。\n"
                     "包含：3 个西语模组与卡图、界面 7,498 条、剧情/遭遇/卡表 120,380 条、"
                     "DLL 3,856 条、主 PCK 194 个内嵌条目。\n", "ok")

    def _append(self, text: str, tag: str | None = None):
        self.log.insert("end", text, tag or ())
        self.log.see("end")

    def _browse(self):
        d = filedialog.askdirectory(title="选择 ArkhamUI-New 客户端目录")
        if d:
            self.client_var.set(d)

    def _auto_detect(self):
        try:
            p = CORE.find_client(None)
            self.client_var.set(str(p))
            self.status_var.set(f"已检测到客户端：{p}")
        except Exception as e:
            self.status_var.set("未自动检测到客户端，请手动浏览选择")
            self._append(f"[提示] {e}\n")

    def _set_busy(self, busy: bool):
        self.busy = busy
        for b in (self.btn_install, self.btn_dry, self.btn_restore):
            b.configure(state="disabled" if busy else "normal")

    def _start(self, mode: str):
        if self.busy:
            return
        client = pathlib.Path(self.client_var.get().strip())
        if not (client / "game" / "assets").is_dir() or not (client / "诡镇奇谈.pck").is_file():
            messagebox.showerror("路径无效", f"未找到有效的客户端目录：\n{client}\n\n请选择包含「诡镇奇谈.exe」与「诡镇奇谈.pck」的目录。")
            return
        if mode == "restore" and not messagebox.askyesno(
                "确认还原", "将把游戏资源、PCK、DLL 还原为原始中文，并移除三个西语模组。\n确定继续？"):
            return

        self._set_busy(True)
        self.prog["value"] = 5
        self.status_var.set("正在准备…")
        t = threading.Thread(target=self._worker, args=(client, mode), daemon=True)
        t.start()

    def _worker(self, client: pathlib.Path, mode: str):
        with contextlib.redirect_stdout(_WRITER), contextlib.redirect_stderr(_WRITER):
            try:
                if mode == "restore":
                    self._emit("stage", 15, "正在关闭游戏…")
                    if not CORE.stop_game(True):
                        raise RuntimeError("无法关闭运行中的游戏，请先手动退出")
                    self._emit("stage", 35, "正在还原游戏资源、PCK 与 DLL…")
                    CORE.run_core_patch(client, False, True)
                    self._emit("stage", 75, "正在移除西语模组…")
                    CORE.restore_mods()
                    self._emit("stage", 100, "还原完成")
                    self._emit("done", True, "已还原为原始中文状态。\n重新点击「一键安装」即可恢复全部西语内容。")
                    return

                dry = (mode == "dry")
                self._emit("stage", 10, "正在检查游戏进程…")
                if not dry and not CORE.stop_game(True):
                    raise RuntimeError("无法关闭运行中的游戏，请先手动退出")

                self._emit("stage", 25, "正在安装西语模组与卡图…")
                CORE.install_mods(dry)

                self._emit("stage", 55, "正在安装界面／剧情／遭遇卡／DLL／PCK…")
                rc = CORE.run_core_patch(client, dry, False)
                if rc:
                    raise RuntimeError(f"核心补丁返回错误码 {rc}")

                self._emit("stage", 90, "正在校验中文残留…")
                if not dry:
                    zh = CORE.check_zh(client)
                    print(f"  游戏 JSON 中文残留：{zh} 条")
                    if zh:
                        raise RuntimeError(f"检测到 {zh} 处中文残留，请检查客户端版本")

                self._emit("stage", 100, "全部完成")
                self._emit("done", True,
                           "预演校验完成，未修改任何文件。" if dry else
                           "全部西语内容安装完成！现在可以启动游戏。")
            except Exception as e:
                import traceback
                print(f"[失败] {type(e).__name__}: {e}", file=sys.stderr)
                traceback.print_exc()
                self._emit("stage", 0, "操作失败")
                self._emit("done", False, str(e))

    def _emit(self, kind, *args):
        _LOG_Q.put((kind, *args))

    def _poll(self):
        try:
            while True:
                item = _LOG_Q.get_nowait()
                kind = item[0]
                if kind == "log":
                    line = item[1]
                    tag = "err" if ("[失败]" in line or "[错误]" in line) else ("ok" if "[OK]" in line else None)
                    self._append(line + "\n", tag)
                elif kind == "stage":
                    _, val, text = item
                    self.prog["value"] = val
                    self.status_var.set(text)
                elif kind == "done":
                    _, ok, msg = item
                    self._set_busy(False)
                    self.status_var.set("完成" if ok else "失败")
                    if ok:
                        messagebox.showinfo("完成", msg)
                    else:
                        messagebox.showerror("安装失败", msg)
        except queue.Empty:
            pass
        self.root.after(60, self._poll)


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
