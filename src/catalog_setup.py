"""First-run setup. All Tk updates stay on the main thread."""
from concurrent.futures import CancelledError
from queue import SimpleQueue
from threading import Event
import tkinter as tk
from tkinter import ttk

from .desktop import BG, FACE, GREEN, INK, LOG
from .wiki_import import build_catalog


class CatalogSetup:
    title = "本地图鉴"

    def __init__(self, desktop, folder, pool):
        self.desktop, self.folder, self.pool = desktop, folder, pool
        self.events = SimpleQueue()
        self.cancel = Event()
        self.job = None
        desktop.page(self.title)
        page = self.page = desktop.pages[self.title]
        desktop.heading(page, "建立本地花卉图鉴")
        card = tk.Frame(page, bg="#e3eee6", padx=18, pady=16)
        card.pack(fill="x", pady=(6, 15))
        for line in ("识别花苞和成花需要本地图鉴。首次建立后即可离线使用。",
                     "点击建立后，程序将访问星布谷地 BWIKI，下载植物、种植材料页面及花卉图标。不会上传游戏画面。",
                     "请确认你有权使用相关素材。图鉴仅保存在本机，请勿随程序分发。"):
            tk.Label(card, text=line, bg="#e3eee6", fg=INK, font=(FACE, 10),
                     justify="left", wraplength=410).pack(anchor="w", pady=4)
        self.message = tk.StringVar(value="也可按开发文档放入自备图鉴，再点击绑定。")
        tk.Label(page, textvariable=self.message, wraplength=440, justify="left",
                 bg=BG, fg=GREEN, font=(FACE, 10)).pack(anchor="w", pady=6)
        self.bar = ttk.Progressbar(page)
        self.bar.pack(fill="x", pady=(0, 15))
        row = tk.Frame(page, bg=BG)
        row.pack(fill="x")
        self.action = tk.Button(row, text="从 BWIKI 建立图鉴", command=self.start,
                                font=(FACE, 10), bg=GREEN, fg="white", relief="flat", pady=8)
        self.action.pack(side="left", expand=True, fill="x")
        self.other = tk.Button(row, text="稍后再说", command=self.leave,
                               font=(FACE, 10), bg="#ebe5d7", fg=INK, relief="flat", pady=8)
        self.other.pack(side="left", padx=(8, 0), expand=True, fill="x")
        desktop.select(self.title)

    def leave(self):
        if self.job is not None:
            self.cancel.set()
            self.other.configure(state="disabled")
            self.message.set("正在停止，请等待当前请求结束…")
        else:
            self.desktop.select("花卉提示" if self.desktop.modules.flags["flowers"] else "模块管理")

    def start(self):
        self.cancel.clear()
        self.action.configure(state="disabled", text="建立中…")
        self.other.configure(text="取消")
        self.bar.configure(value=0)
        self.job = self.pool.submit(build_catalog, self.folder, online=True,
                                    progress=lambda *args: self.events.put(args), cancel=self.cancel)
        self.poll()

    def poll(self):
        done = self.job.done()
        while not self.events.empty():
            text, n, total = self.events.get()
            if not self.cancel.is_set():
                self.message.set(f"{text}   {n} / {total}" if total else text)
                self.bar.configure(maximum=total or 1, value=n)
        if not done:
            self.page.after(100, self.poll)
            return
        job, self.job = self.job, None
        self.other.configure(text="稍后再说", state="normal")
        self.action.configure(text="重试", state="normal")
        try:
            count = job.result()
        except CancelledError:
            self.message.set("已取消。重试时将复用已下载的图标。")
        except FileExistsError:
            self.message.set("检测到已有图鉴，已保留原文件。请返回花卉提示尝试绑定。")
        except PermissionError:
            self.message.set("无法写入图鉴，请将程序移至可写目录。")
        except Exception as exc:
            LOG.exception("建立图鉴失败")
            self.message.set("页面或图标格式异常，请查看运行日志。" if isinstance(exc, (ValueError, KeyError))
                             else "下载或保存失败，请检查网络和目录权限后重试。已下载的图标会保留。")
        else:
            LOG.info("本地图鉴已建立，共 %d 条", count)
            self.message.set(f"图鉴已就绪，共 {count} 条。现在可以离线识别。")
            self.action.configure(text="完成并返回", command=self.leave)
            self.other.pack_forget()
            self.desktop.status.set(f"图鉴已就绪，共 {count} 条")
