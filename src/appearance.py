"""Shared rendering for the control panel and Windows layered tooltip."""
from dataclasses import asdict, dataclass
from functools import lru_cache
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BASE = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
ROOT = BASE / "assets/private"
MODES = ("花格上方", "跟随鼠标", "右上角固定")
STYLES = ("游戏风格", "现代简约", "极简花名")
SIZES = ("小", "中", "大")
OPTIONS = dict(style=STYLES, mode=MODES, size=SIZES, opacity=(60, 70, 80, 90, 95, 100),
               icon=(True, False), quality=(True, False))
# White, blue, purple and gold use the inventory disc colours. Flowers skip 2.
COLORS = {"1": "#ccccc7", "3": "#85b6bc",
          "4": "#9f86a5", "5": "#d3a73d"}


@dataclass(frozen=True)
class Settings:
    style: str = STYLES[0]
    mode: str = MODES[0]
    size: str = "中"
    opacity: int = 95
    icon: bool = True
    quality: bool = True

    @classmethod
    def load(cls, path):
        try:
            values = json.loads(path.read_text(encoding="utf-8-sig"))
            return cls(**{k: v for k, v in values.items() if k in OPTIONS
                          and type(v) is type(OPTIONS[k][0]) and v in OPTIONS[k]})
        except (OSError, ValueError, AttributeError):
            return cls()

    def save(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf8")
        tmp.replace(path)


@lru_cache(maxsize=12)
def font(size, bold=True):
    try:
        return ImageFont.truetype("msyhbd.ttc" if bold else "msyh.ttc", size)
    except OSError:
        return ImageFont.truetype("simsun.ttc", size)


@lru_cache(maxsize=96)
def icon_file(name):
    if not name:
        return None
    try:
        with Image.open(ROOT / "wiki" / name) as im:
            return im.convert("RGBA")
    except OSError:
        return None


def render(entry, settings, height):
    entry = entry or {}
    template = (entry.get("templates") or [""])[0]
    return _render(entry.get("name", "未识别"), entry.get("rarity", ""),
                   template, settings, max(16, round(height*.016)))


@lru_cache(maxsize=128)
def _render(name, rank, template, settings, unit):
    # Supersample rounded corners, glyphs and small icons.
    u = round(unit * {"小": 1.65, "中": 2, "大": 2.4}[settings.size])
    title = font(u)
    light = settings.style == STYLES[0]
    minimal = settings.style == STYLES[2]
    accent = COLORS.get(rank, "#ffffff")
    ink = "#483a2b" if light else "#f8fafc"
    width = round(title.getlength(name))
    if minimal:
        canvas = Image.new("RGBA", (width+u, 2*u))
        ImageDraw.Draw(canvas).text((u//2, u), name, fill=accent, font=title, anchor="lm",
                                    stroke_width=max(2, u//12), stroke_fill="#27212b")
    else:
        icon = icon_file(template) if settings.icon else None
        label = f"稀有度 {rank}" if settings.quality and rank in COLORS else ""
        small = font(round(u*.68))
        badge = round(small.getlength(label)+(u if light else 0)) if label else 0
        x = int(2.65*u) if icon else u
        w = x + width + (badge+u//2 if label else 0) + int(.8*u)
        h = round(2.75*u)
        canvas = Image.new("RGBA", (w, h))
        draw = ImageDraw.Draw(canvas)
        radius = h//2 if light else u//2
        draw.rounded_rectangle((0, 0, w-1, h-1), radius,
                               fill="#fff6de" if light else None,
                               outline="#edd7ae" if light else "white", width=3)
        if icon:
            side = 2*u
            offset = (h-side)//2
            if light:
                draw.ellipse((offset, offset, offset+side, offset+side), fill="#f3e5c6")
            canvas.alpha_composite(icon.resize((side, side), Image.Resampling.LANCZOS),
                                   (offset, offset))
        stroke = {} if light else dict(stroke_width=max(2, u//17), stroke_fill="#202532bb")
        draw.text((x, h//2), name, fill=ink, font=title, anchor="lm", **stroke)
        if label:
            bx = x+width+u//2
            if light:
                draw.rounded_rectangle((bx, h//2-u*.62, bx+badge, h//2+u*.62),
                                       u//2, fill=accent)
            draw.text((bx+badge//2, h//2), label, anchor="mm", font=small,
                      fill="#211c18" if light else accent, **stroke)
    canvas = canvas.resize((canvas.width//2, canvas.height//2), Image.Resampling.LANCZOS)
    canvas.putalpha(canvas.getchannel("A").point(lambda v: round(v*settings.opacity/100)))
    return canvas
