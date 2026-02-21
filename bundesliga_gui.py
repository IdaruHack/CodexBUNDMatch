"""
德甲比赛优秀球员分析 - GUI 入口

带图形界面，可指定日期、运行分析并查看输出。打包为 exe 时由此文件作为入口。
"""
from __future__ import annotations

import os
import queue
import sys
import threading
from datetime import datetime
from typing import Optional

# 柏林时区“今天”用于默认日期
try:
    from zoneinfo import ZoneInfo
    _BERLIN = ZoneInfo("Europe/Berlin")
except ImportError:
    _BERLIN = None


def _today_berlin() -> str:
    if _BERLIN:
        return datetime.now(_BERLIN).strftime("%Y-%m-%d")
    return datetime.now().strftime("%Y-%m-%d")


def run_analysis(date_str: Optional[str], output_queue: queue.Queue) -> None:
    """在子线程中运行分析，将 print 输出写入 output_queue。"""
    class QueueWriter:
        def __init__(self, q: queue.Queue):
            self._q = q
        def write(self, s: str):
            if s:
                self._q.put(("out", s))
        def flush(self):
            pass

    old_stdout = sys.stdout
    sys.stdout = QueueWriter(output_queue)
    try:
        from bundesliga_analysis import run
        run(api_football_key=None, date_str=date_str or None)
    except Exception as e:
        output_queue.put(("out", f"\n运行出错: {e}\n"))
    finally:
        sys.stdout = old_stdout
        output_queue.put(("done", None))


def main_gui():
    import tkinter as tk
    from tkinter import ttk, scrolledtext, messagebox

    root = tk.Tk()
    root.title("德甲比赛优秀球员分析")
    root.minsize(520, 420)
    root.geometry("640x500")

    # 顶部：日期
    top = ttk.Frame(root, padding="8 8 8 4")
    top.pack(fill=tk.X)
    ttk.Label(top, text="查询日期 (YYYY-MM-DD):").pack(side=tk.LEFT, padx=(0, 6))
    date_var = tk.StringVar(value=_today_berlin())
    date_entry = ttk.Entry(top, textvariable=date_var, width=12)
    date_entry.pack(side=tk.LEFT, padx=(0, 8))

    def set_today():
        date_var.set(_today_berlin())

    ttk.Button(top, text="今天", command=set_today).pack(side=tk.LEFT, padx=(0, 12))
    run_btn = ttk.Button(top, text="开始分析")
    run_btn.pack(side=tk.LEFT)

    # 输出区
    out_frame = ttk.Frame(root, padding="8 4 8 8")
    out_frame.pack(fill=tk.BOTH, expand=True)
    text = scrolledtext.ScrolledText(
        out_frame,
        wrap=tk.WORD,
        font=("Consolas", 10),
        state=tk.NORMAL,
    )
    text.pack(fill=tk.BOTH, expand=True)

    output_queue: queue.Queue = queue.Queue()
    running = False

    def poll_output():
        try:
            while True:
                msg = output_queue.get_nowait()
                kind, payload = msg
                if kind == "out":
                    text.insert(tk.END, payload)
                    text.see(tk.END)
                elif kind == "done":
                    break
        except queue.Empty:
            pass
        if running:
            root.after(100, poll_output)
        else:
            text.insert(tk.END, "\n[分析结束]\n")
            text.see(tk.END)

    def start_analysis():
        nonlocal running
        if running:
            messagebox.showinfo("提示", "正在运行中，请稍候。")
            return
        raw = date_var.get().strip()
        if not raw:
            date_str = None
        else:
            try:
                datetime.strptime(raw, "%Y-%m-%d")
                date_str = raw
            except ValueError:
                messagebox.showerror("日期错误", "请输入正确格式的日期：YYYY-MM-DD")
                return
        text.delete("1.0", tk.END)
        text.insert(tk.END, f"查询日期: {date_str or _today_berlin()}\n正在获取赛程与阵容，请稍候…\n\n")
        text.see(tk.END)
        running = True

        def worker():
            nonlocal running
            try:
                run_analysis(date_str, output_queue)
            finally:
                running = False

        t = threading.Thread(target=worker, daemon=True)
        t.start()
        root.after(100, poll_output)

    run_btn.configure(command=start_analysis)

    # 状态栏
    status = ttk.Label(root, text="设置日期后点击「开始分析」运行。", relief=tk.SUNKEN, anchor=tk.W)
    status.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=4)

    root.mainloop()


if __name__ == "__main__":
    # 打包为 exe 时：工作目录与 Python 路径设为 exe 所在目录；Playwright 使用同目录下浏览器
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        os.chdir(exe_dir)
        if exe_dir not in sys.path:
            sys.path.insert(0, exe_dir)
        # 若 exe 同目录存在 playwright-browsers，则使用（便于便携）；否则用系统默认路径
        browsers_dir = os.path.join(exe_dir, "playwright-browsers")
        if os.path.isdir(browsers_dir):
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = browsers_dir
    main_gui()
