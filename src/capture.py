"""Read a physical screen rectangle without copying the entire desktop."""
import ctypes as ct
import struct

from PIL import Image, ImageGrab

user = ct.WinDLL("user32", use_last_error=True)
gdi = ct.WinDLL("gdi32", use_last_error=True)
P, I = ct.c_void_p, ct.c_int


def api(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = result, args
    return fn


get_dc = api(user, "GetDC", P, P)
release = api(user, "ReleaseDC", I, P, P)
compatible = api(gdi, "CreateCompatibleDC", P, P)
delete_dc = api(gdi, "DeleteDC", I, P)
dib = api(gdi, "CreateDIBSection", P, P, P, I, ct.POINTER(P), P, I)
select = api(gdi, "SelectObject", P, P, P)
delete = api(gdi, "DeleteObject", I, P)
copy = api(gdi, "BitBlt", I, P, I, I, I, I, P, I, I, I)


def grab(rect):
    x, y, right, bottom = rect
    w, h = right-x, bottom-y
    if min(w, h) <= 0:
        raise ValueError("Invalid capture bounds")
    header = struct.pack("<IiiHH24x", 40, w, -h, 1, 32)
    pixels = P()
    dc = get_dc(None)
    mem = bitmap = previous = None
    try:
        if dc:
            mem = compatible(dc)
        if mem:
            bitmap = dib(dc, header, 0, ct.byref(pixels), None, 0)
        if bitmap:
            previous = select(mem, bitmap)
        if previous and copy(mem, 0, 0, w, h, dc, x, y, 0x00CC0020) and gdi.GdiFlush():
            return Image.frombytes("RGB", (w, h), ct.string_at(pixels, w*h*4), "raw", "BGRX")
    finally:
        if previous:
            select(mem, previous)
        if bitmap:
            delete(bitmap)
        if mem:
            delete_dc(mem)
        if dc:
            release(None, dc)
    return ImageGrab.grab(bbox=rect, all_screens=True)

def paint(hwnd, image, point):
    """Upload premultiplied BGRA only when the tooltip content changes."""
    w, h = image.size
    header = struct.pack("<IiiHH24x", 40, w, -h, 1, 32)
    pixels = P()
    mem = compatible(None)
    bitmap = previous = None
    try:
        if mem:
            bitmap = dib(mem, header, 0, ct.byref(pixels), None, 0)
        if bitmap:
            previous = select(mem, bitmap)
        if not previous:
            raise ct.WinError(ct.get_last_error())
        ct.memmove(pixels, image.convert("RGBa").tobytes("raw", "BGRa"), w*h*4)
        dst, src, size = (I*2)(*point), (I*2)(0, 0), (I*2)(w, h)
        blend = (ct.c_ubyte*4)(0, 0, 255, 1)
        if not user.UpdateLayeredWindow(P(hwnd), None, dst, size, P(mem), src, 0, blend, 2):
            raise ct.WinError(ct.get_last_error())
    finally:
        if previous:
            select(mem, previous)
        if bitmap:
            delete(bitmap)
        if mem:
            delete_dc(mem)
