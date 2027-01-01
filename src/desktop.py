"""Desktop navigation, persistent module switches and local event logging."""
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import tkinter as tk
from PIL import Image, ImageDraw, ImageTk

VERSION = "0.2.0"
LOG = logging.getLogger("mppb")
BG, INK, GREEN = "#faf7ee", "#42382c", "#246953"
FACE = "Microsoft YaHei UI"


def log_hint(version):
    if "-dev" in version:
        return "仅保存在本机，不写入游戏画面或鼠标坐标。"
    return "查看模块启停、游戏绑定和异常记录。日志仅保存在本机。"


class Switch(tk.Button):
    """DPI-scaled toggle with a clickable caption and keyboard focus."""
    def __init__(self, parent, text, variable, command, font=(FACE, 10)):
        bg = parent.cget("bg")
        self.variable = variable
        self.action = command
        super().__init__(parent, text=text, command=self.toggle, compound="left",
                         font=font, fg=INK, bg=bg, activebackground=bg, activeforeground=GREEN,
                         relief="flat", overrelief="flat", bd=0, padx=5, pady=4,
                         highlightthickness=1, highlightbackground=bg, highlightcolor=GREEN,
                         takefocus=True, cursor="hand2", disabledforeground="#938f83")
        h = round(self.winfo_fpixels("15p"))
        self.images = []
        for on, color in ((False, "#a1aaa5"), (True, GREEN), (False, "#d7d8cf")):
            image = Image.new("RGBA", (9*h, 4*h))
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle((0, 0, 8*h-1, 4*h-1), radius=2*h, fill=color)
            x = (6 if on else 2)*h
            r = round(1.55*h)
            draw.ellipse((x-r, 2*h-r, x+r, 2*h+r), fill="#ffffff")
            self.images.append(ImageTk.PhotoImage(image.resize((round(2.25*h), h),
                                                              Image.Resampling.LANCZOS)))
        self.sync()

    def sync(self, disabled=False):
        index = 2 if disabled else int(self.variable.get())
        self.configure(image=self.images[index], state="disabled" if disabled else "normal",
                       cursor="arrow" if disabled else "hand2")

    def toggle(self):
        self.variable.set(not self.variable.get())
        self.sync()
        self.action()


def configure_log(folder):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "mppb.log"
    handler = RotatingFileHandler(path, maxBytes=512*1024, backupCount=3,
                                  encoding="utf8", delay=True)
    handler.setFormatter(logging.Formatter("%(asctime)s  %(levelname)s  %(message)s",
                                           datefmt="%Y-%m-%d %H:%M:%S"))
    for old in LOG.handlers[:]:
        LOG.removeHandler(old)
        old.close()
    LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)
    LOG.propagate = False
    return path


class Modules:
    """Store enabled flags only. Never restore a running capture session."""
    def __init__(self, path):
        self.path = path
        self.registered = {}
        try:
            saved = json.loads(path.read_text(encoding="utf8"))
            self.flags = {k: v for k, v in saved.items() if isinstance(v, bool)}
        except (OSError, ValueError, AttributeError):
            self.flags = {}

    def register(self, key, title, stop):
        self.registered[key] = (title, stop)
        self.flags.setdefault(key, True)

    def enable(self, key, enabled):
        title, stop = self.registered[key]
        if not enabled:
            stop()
        self.flags[key] = enabled
        LOG.info("%s %s", title, "已启用" if enabled else "已停用")
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.flags, indent=2), encoding="utf8")
        temp.replace(self.path)


class Desktop:
    def __init__(self, root, folder, status):
        self.root, self.folder, self.status = root, folder, status
        self.modules = Modules(folder / "modules.json")
        self.pages, self.links = {}, {}
        root.title(f"MPPB   ·   {VERSION}")
        root.configure(bg=BG)
        nav = tk.Frame(root, bg="#183e35", padx=15, pady=22)
        nav.pack(side="left", fill="y")
        self.nav = nav
        tk.Label(nav, text="MPPB", bg="#183e35", fg="#fff3ce",
                 font=(FACE, 18, "bold")).pack(anchor="w", padx=10)
        tk.Label(nav, text=VERSION, bg="#183e35", fg="#bbd3c3",
                 font=(FACE, 9)).pack(anchor="w", padx=11, pady=(0, 25))
        self.content = tk.Frame(root, bg=BG)
        self.content.pack(side="left", fill="both", expand=True)
        self.page("模块管理")
        self.page("花卉提示")
        self.page("运行日志")
        self.build_logs()

    def page(self, title):
        frame = tk.Frame(self.content, bg=BG, padx=24, pady=18)
        frame.grid(row=0, column=0, sticky="nsew")
        self.pages[title] = frame
        link = tk.Button(self.nav, text=title, width=16, pady=9, relief="flat", bd=0,
                         activebackground="#467768", activeforeground="white",
                         font=(FACE, 10), command=lambda: self.select(title))
        link.pack(fill="x", pady=3)
        self.links[title] = link

    def select(self, title):
        if title == "运行日志":
            self.refresh_logs()
        self.pages[title].tkraise()
        for name, link in self.links.items():
            link.configure(bg="#386958" if name == title else "#183e35", fg="#fff9ec")

    def overview(self):
        page = self.pages["模块管理"]
        self.heading(page, "模块管理")
        tk.Label(page, text="启用模块后，打开设置绑定游戏。停用时会立即解除绑定。",
                 bg=BG, fg=INK, font=(FACE, 10)).pack(anchor="w", pady=(0, 18))
        self.switches = {}
        for key, (title, _) in self.modules.registered.items():
            card = tk.Frame(page, bg="#e9eddf", padx=16, pady=16)
            card.pack(fill="x", pady=6)
            enabled = tk.BooleanVar(value=self.modules.flags[key])
            self.switches[key] = enabled
            Switch(card, title, enabled, lambda k=key: self.toggle(k),
                   font=(FACE, 11, "bold")).pack(side="left")
            tk.Button(card, text="打开设置", font=(FACE, 10), bg=GREEN, fg="white",
                      padx=10, relief="flat", command=lambda t=title: self.select(t)).pack(side="right")
            self.apply(key)
        tk.Label(page, textvariable=self.status, bg=BG, fg=GREEN, wraplength=420,
                 font=(FACE, 10)).pack(anchor="w", pady=10)
        self.select("花卉提示" if self.modules.flags["flowers"] else "模块管理")

    def apply(self, key):
        title = self.modules.registered[key][0]
        enabled = self.modules.flags[key]
        self.links[title].configure(text=title if enabled else title+"（停用）")
        if key == "flowers":
            self.pause_button.configure(state="normal" if enabled else "disabled")
            self.bind_button.configure(state="normal" if enabled else "disabled",
                                       text="绑定前台游戏并启动" if enabled else "请先启用花卉提示",
                                       bg=GREEN if enabled else "#ebe5d7")
            self.hint.configure(text="点击绑定后，5 秒内切回游戏。切出游戏时自动隐藏。" if enabled
                                else "可调整提示外观。要开始识别，请在模块管理中启用花卉提示。")
            if not enabled:
                self.status.set("已停用")

    def toggle(self, key):
        try:
            self.modules.enable(key, self.switches[key].get())
            self.status.set("已启用，等待手动绑定" if self.modules.flags[key] else "已停用")
        except OSError:
            self.status.set("本次已生效，无法保存模块设置")
            LOG.exception("模块设置保存失败")
        self.apply(key)

    def heading(self, page, text):
        tk.Label(page, text=text, font=(FACE, 15, "bold"),
                 fg=INK, bg=BG).pack(anchor="w", pady=(0, 12))

    def build_logs(self):
        page = self.pages["运行日志"]
        self.heading(page, "运行日志")
        tk.Label(page, text=log_hint(VERSION),
                 bg=BG, fg=INK, font=(FACE, 9)).pack(anchor="w")
        self.logbox = tk.Text(page, width=43, height=15, wrap="char", bg="#f1eee5",
                              fg=INK, font=(FACE, 9), bd=0, padx=10, pady=8)
        self.logbox.pack(fill="both", expand=True, pady=12)
        for text, command in [("刷新", self.refresh_logs),
                              ("打开日志目录", lambda: os.startfile(self.folder / "logs"))]:
            tk.Button(page, text=text, font=(FACE, 10), bg=GREEN, fg="white",
                      relief="flat", padx=12, command=command).pack(side="left", padx=(0, 10))

    def refresh_logs(self):
        try:
            lines = (self.folder / "logs/mppb.log").read_text(encoding="utf8").splitlines()
        except OSError:
            lines = ["暂无日志"]
        self.logbox.configure(state="normal")
        self.logbox.delete("1.0", "end")
        self.logbox.insert("end", "\n".join(lines[-100:]))
        self.logbox.see("end")
        self.logbox.configure(state="disabled")
