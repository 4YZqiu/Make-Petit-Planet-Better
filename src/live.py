"""Read-only Windows flower tooltip. Run with python -m src.live."""
import ctypes as ct
from concurrent.futures import ThreadPoolExecutor
from time import monotonic
from ctypes import wintypes as wt
import os
from pathlib import Path
import sys
import tkinter as tk
from PIL import ImageTk

from .appearance import ROOT, MODES, STYLES, OPTIONS, Settings, render
from .capture import grab, paint
from .catalog_setup import CatalogSetup
from .desktop import Desktop, LOG, VERSION, Switch, configure_log
from .flowers import identify
from .hover import bar_box, load_catalog

user = ct.WinDLL("user32", use_last_error=True)

ptr = ct.c_void_p
integer = ct.c_int
wide = ct.c_wchar_p


def bind(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = result, args
    return fn


foreground = bind(user, "GetForegroundWindow", ptr)
shell = bind(user, "GetShellWindow", ptr)
position = bind(user, "SetWindowPos", integer, ptr, ptr, *([integer]*5))
create = bind(user, "CreateWindowExW", ptr, wt.DWORD, wide, wide, wt.DWORD,
              integer, integer, integer, integer, ptr, ptr, ptr, ptr)
pid_of = bind(user, "GetWindowThreadProcessId", wt.DWORD, ptr, ct.POINTER(wt.DWORD))
client = bind(user, "GetClientRect", integer, ptr, ct.POINTER(wt.RECT))
origin = bind(user, "ClientToScreen", integer, ptr, ct.POINTER(wt.POINT))
show = bind(user, "ShowWindow", integer, ptr, integer)
destroy = bind(user, "DestroyWindow", integer, ptr)

def dpi_setup():
    # Negative DPI context constants must be pointer-sized on Win64.
    if not user.SetProcessDpiAwarenessContext(ptr(-4)):
        if not user.SetThreadDpiAwarenessContext(ptr(-4)):
            raise ct.WinError(ct.get_last_error())


def active():
    hwnd = foreground()
    pid = wt.DWORD()
    if hwnd:
        pid_of(hwnd, ct.byref(pid))
    return hwnd, pid.value


def bounds(hwnd):
    rect, pt = wt.RECT(), wt.POINT()
    if not client(hwnd, ct.byref(rect)) or not origin(hwnd, ct.byref(pt)):
        return None
    return pt.x, pt.y, pt.x+rect.right, pt.y+rect.bottom


def cursor():
    pt = wt.POINT()
    if user.GetCursorPos(ct.byref(pt)):
        return pt.x, pt.y
    return None


def capture_top(screen):
    return screen[1] + int(.82 * (screen[3] - screen[1]))


def anchor(mode, screen, box, mouse, size):
    x, y, right, bottom = screen
    l, t, r, b = box
    w, h = size
    if not mouse or not (l <= mouse[0]-x < r and t <= mouse[1]-y < b):
        return None
    gap = max(10, (bottom-y)//80)
    if mode == MODES[0]:
        left, top = x+(l+r-w)//2, y+t-h-gap
    elif mode == MODES[1]:
        left = mouse[0]+gap
        # Retain vertical tracking within the card instead of pinning Y.
        top = capture_top(screen) - h - gap//3 - (y+b-1-mouse[1])//3
        if left+w > right:
            left = mouse[0]-gap-w
    else:
        left, top = right-w-gap, y+gap
    # Keep the entire overlay above our capture strip, even when the mouse
    # crosses cards between two frames. No system-wide capture exclusion.
    ceiling = capture_top(screen) - h - 2
    if ceiling < y or w > right-x:
        return None
    return max(x, min(left, right-w)), max(y, min(top, ceiling))


class Tip:
    def __init__(self):
        # Layered, transparent to hit testing, tool window, never activated.
        self.hwnd = create(0x080800A0, "STATIC", "", 0x80000201,
                           0, 0, 1, 1, None, None, None, None)
        if not self.hwnd:
            raise ct.WinError(ct.get_last_error())
        self.settings = Settings()
        self.image = None
        self.last = None

    def hide(self):
        if self.last is not None:
            show(self.hwnd, 0)
            self.last = None

    def draw(self, mode, screen, box, mouse, entry):
        image = render(entry, self.settings, screen[3]-screen[1])
        size = image.size
        point = anchor(mode, screen, box, mouse, size)
        if point is None:
            self.hide()
            return
        if self.last == point and self.image is image:
            return
        if self.image is not image:
            paint(self.hwnd, image, point)
            self.image = image
        # HWND_TOPMOST, SWP_NOACTIVATE | SWP_SHOWWINDOW
        if not position(self.hwnd, -1, *point, *size, 0x50):
            raise ct.WinError(ct.get_last_error())
        self.last = point

    def close(self):
        destroy(self.hwnd)


def contains(box, screen, mouse):
    return bool(box and box[0] <= mouse[0]-screen[0] < box[2]
                and box[1] <= mouse[1]-screen[1] < box[3])


def recognize(target, screen, mouse, catalog):
    x, y, right, bottom = screen
    h = bottom-y
    radius = int(.16*h)
    left = max(x, mouse[0]-radius)
    top = capture_top(screen)
    if active() != target:
        return None
    strip = grab((left, top, min(right, mouse[0]+radius), bottom))
    box = bar_box(strip, h, left-x, top-y)
    if not contains(box, screen, mouse):
        return None
    l, t, r, b = box
    cell = strip.crop((l+x-left, t+y-top, r+x-left, b+y-top))
    samples, entries = catalog
    result = identify(cell, samples)
    return box, entries.get(result["label"])


class Panel:
    def __init__(self, root):
        self.root = root
        root.title("MPPB  ·  花卉提示")
        root.resizable(False, False)
        self.tip = Tip()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.pending = self.current = self.screen = None
        self.next_scan = 0
        self.target = self.timer = self.catalog = None
        self.path = ROOT / "settings.json"
        settings = Settings.load(self.path)
        self.values = {k: (tk.BooleanVar if type(v) is bool else tk.IntVar if type(v) is int
                           else tk.StringVar)(value=v) for k, v in vars(settings).items()}
        self.mode = self.values["mode"]
        self.status = tk.StringVar(value="已暂停")
        self.desktop = Desktop(root, ROOT, self.status)
        self.desktop.modules.register("flowers", "花卉提示", self.stop)
        self.build_controls()
        self.desktop.overview()
        self.refresh(save=False)
        self.setup = None
        if not (ROOT / "wiki/catalog.json").is_file():
            self.show_setup()
        root.protocol("WM_DELETE_WINDOW", self.close)

    def show_setup(self):
        if self.setup is None:
            self.setup = CatalogSetup(self.desktop, ROOT / "wiki", self.pool)
        else:
            self.desktop.select(self.setup.title)

    def build_controls(self):
        bg, ink = "#faf7ee", "#42382c"
        face = "Microsoft YaHei UI"
        self.root.configure(bg=bg)
        body = self.desktop.pages["花卉提示"]
        tk.Label(body, text="花卉提示", font=(face, 15, "bold"), bg=bg, fg=ink).pack(anchor="w")
        dpi = user.GetDpiForSystem()/96
        self.preview = tk.Canvas(body, width=int(366*dpi), height=int(83*dpi),
                                 bg="#819d92", highlightthickness=0)
        self.preview.pack(fill="x", pady=(10, 4))
        self.buttons = {}
        for key, caption in [("style", "外观"), ("mode", "位置"), ("size", "字号"),
                             ("opacity", "不透明度")]:
            row = tk.Frame(body, bg=bg)
            row.pack(fill="x", pady=(10, 0))
            tk.Label(row, text=caption, width=8, anchor="w", bg=bg, fg=ink,
                     font=(face, 10)).pack(side="left")
            group = tk.Frame(row, bg=bg)
            group.pack(fill="x", expand=True)
            for i, value in enumerate(OPTIONS[key]):
                group.columnconfigure(i, weight=1, uniform="choices")
                button = tk.Button(group, text=f"{value}%" if key=="opacity" else value,
                                   font=(face, 9), relief="flat", bd=0, pady=5, padx=1,
                                   command=lambda k=key, v=value: self.choose(k, v))
                button.grid(row=0, column=i, sticky="ew", padx=2)
                self.buttons[key, value] = button
        row = tk.Frame(body, bg=bg)
        row.pack(fill="x", pady=10)
        self.checks = []
        for key, label in [("icon", "花卉图标"), ("quality", "稀有度")]:
            check = Switch(row, label, self.values[key], self.refresh)
            check.pack(side="left", padx=(0, 10))
            self.checks.append(check)
        self.desktop.hint = tk.Label(body, font=(face, 9), bg=bg, fg="#746955")
        self.desktop.hint.pack(anchor="w", pady=4)
        actions = tk.Frame(body, bg=bg)
        actions.pack(fill="x", pady=6)
        self.desktop.bind_button = tk.Button(actions, command=self.arm, fg="white",
                                             font=(face, 10, "bold"), relief="flat", pady=7)
        self.desktop.bind_button.pack(side="left", expand=True, fill="x", padx=2)
        self.desktop.pause_button = tk.Button(actions, text="暂停并解除绑定", command=self.stop,
                                              bg="#ebe5d7", fg=ink, font=(face, 10, "bold"),
                                              relief="flat", pady=7)
        self.desktop.pause_button.pack(side="left", expand=True, fill="x", padx=2)
        tk.Label(body, textvariable=self.status, bg=bg, fg="#376553",
                 font=(face, 9), wraplength=int(355*dpi)).pack(anchor="w")

    def choose(self, key, value):
        self.values[key].set(value)
        self.refresh()

    def refresh(self, save=True):
        settings = Settings(**{k: v.get() for k, v in self.values.items()})
        self.tip.settings = settings
        for (key, value), button in self.buttons.items():
            selected = getattr(settings, key) == value
            button.configure(bg="#376e5c" if selected else "#eee9dd",
                             fg="white" if selected else "#443d30")
        for check in self.checks:
            check.sync(disabled=settings.style == STYLES[2])
        sample = dict(name="奶桃冰凌花苞", rarity="3", templates=["奶桃冰凌花苞.png"])
        bitmap = render(sample, settings, user.GetSystemMetrics(1))
        width, height = int(self.preview["width"]), int(self.preview["height"])
        if bitmap.width > width-10 or bitmap.height > height-8:
            bitmap = bitmap.copy()
            bitmap.thumbnail((width-10, height-8))
        self.photo = ImageTk.PhotoImage(bitmap)
        self.preview.delete("all")
        self.preview.create_image(width//2, height//2, image=self.photo)
        if save:
            try:
                settings.save(self.path)
            except OSError:
                LOG.exception("外观设置保存失败")
                self.status.set("设置已生效，但无法保存到本地")

    def stop(self, reason="已暂停"):
        if self.target or self.timer is not None:
            LOG.info("花卉提示暂停")
        if self.timer is not None:
            self.root.after_cancel(self.timer)
        self.target = self.timer = None
        if self.pending is not None:
            self.pending.cancel()
        self.pending = self.current = self.screen = None
        self.next_scan = 0
        self.tip.hide()
        self.status.set(reason)

    def arm(self):
        if not self.desktop.modules.flags["flowers"]:
            self.status.set("请先在模块管理中启用花卉提示")
            return
        self.stop()
        if self.catalog is None and not (ROOT / "wiki/catalog.json").is_file():
            self.show_setup()
            return
        try:
            if self.catalog is None:
                self.catalog = load_catalog(ROOT / "wiki/catalog.json")
                LOG.info("已加载 %d 个花卉条目", len(self.catalog[1]))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            LOG.exception("图鉴加载失败")
            self.stop("图鉴异常。请备份并移走 wiki 文件夹，重启后重新建立。")
            return
        self.status.set("请在 5 秒内切回游戏")
        LOG.info("等待绑定前台窗口")
        self.timer = self.root.after(5000, self.attach)

    def attach(self):
        self.timer = None
        hwnd, pid = active()
        if not hwnd or pid in (0, os.getpid()) or hwnd == shell():
            LOG.warning("绑定失败，未选择目标窗口")
            self.stop("未绑定，请重试")
            return
        self.target = (hwnd, pid)
        LOG.info("花卉提示已绑定")
        self.tick()

    def tick(self):
        self.timer = None
        try:
            self.scan()
        except Exception as exc:
            LOG.exception("实时识别异常")
            self.stop(f"已暂停：{exc}")
            return
        self.timer = self.root.after(12 if self.screen else 50, self.tick)

    def scan(self):
        focused = active() == self.target
        screen = bounds(self.target[0]) if focused else None
        mouse = cursor()
        if not screen or not mouse or not (screen[0] <= mouse[0] < screen[2] and
                capture_top(screen) <= mouse[1] < screen[3]):
            self.screen = self.current = None
            self.next_scan = 0
            self.tip.hide()
            self.status.set("已绑定，等待悬停花格" if focused else "等待已绑定窗口回到前台")
            return
        if self.screen != screen:
            self.current = None
            if self.pending is not None:
                self.pending.cancel()
                self.pending = None
            self.screen = screen
            self.status.set("已绑定，正在识别")
        if self.pending is not None and self.pending.done():
            self.current = self.pending.result()
            self.pending = None
        if self.current and not contains(self.current[0], screen, mouse):
            self.current = None
            self.next_scan = 0
        if self.current:
            box, entry = self.current
            self.tip.draw(self.mode.get(), screen, box, mouse, entry)
        else:
            self.tip.hide()
        now = monotonic()
        if self.pending is None and now >= self.next_scan:
            self.pending = self.pool.submit(recognize, self.target, screen, mouse, self.catalog)
            self.next_scan = now + (.15 if self.current else .035)

    def close(self):
        self.stop()
        if self.setup:
            self.setup.cancel.set()
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.tip.close()
        LOG.info("MPPB 已退出")
        self.root.destroy()


def main():
    dpi_setup()
    # Group the desktop window separately from the Python interpreter.
    ct.windll.shell32.SetCurrentProcessExplicitAppUserModelID("4YZqiu.MPPB.Desktop")
    if "--setup-test" not in sys.argv:
        configure_log(ROOT / "logs")
    LOG.info("MPPB %s 启动", VERSION)
    root = tk.Tk()
    icon = Path(__file__).resolve().parents[1] / "assets/mppb.ico"
    root.iconbitmap(default=str(icon))
    def report(kind, exc, tb):
        LOG.error("界面错误", exc_info=(kind, exc, tb))
    root.report_callback_exception = report
    panel = Panel(root)
    if "--setup-test" in sys.argv:
        ready = panel.setup is not None and panel.setup.job is None
        panel.close()
        raise SystemExit(0 if ready else 1)
    if "--self-test" in sys.argv:
        root.withdraw()
        try:
            _, entries = load_catalog(ROOT / "wiki/catalog.json")
            if not entries:
                raise ValueError("Empty catalog")
            LOG.info("自检加载 %d 个花卉条目", len(entries))
        except Exception:
            LOG.exception("图鉴自检失败")
            panel.close()
            raise SystemExit(1)
        panel.stop()
        panel.desktop.select("运行日志")
        LOG.info("自检通过")
        panel.close()
        return
    root.mainloop()


if __name__ == "__main__":
    main()
