"""Offline annotation and cross-screenshot evaluation for MPPB."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image
from .flowers import features, identify, score

FIRST = ("slot1", "slot2", "slot3", "slot4")
PLAN = {
    "image.webp": ("template", FIRST + ("slot7",)),
    "image(1).webp": ("query", ("slot7",)),
    "image(2).webp": ("query", FIRST),
    "image(3).webp": ("variant", tuple(f"v{i}" for i in range(1, 7))),
}


def load_images(root):
    images = {}
    seen = {}
    for name in PLAN:
        with Image.open(root / name) as source:
            im = source.convert("RGBA")
        digest = sha256(str(im.size).encode() + im.tobytes()).hexdigest()
        if digest in seen:
            raise ValueError(f"Duplicate screenshots: {seen[digest]} and {name}")
        seen[digest] = name
        images[name] = im
    return images, {name: digest for digest, name in seen.items()}


def crop(im, box):
    l, t, r, b = box
    if not (0 <= l < r <= im.width and 0 <= t < b <= im.height):
        raise ValueError(f"Invalid box {box} for {im.size}")
    return im.crop(box)


def evaluate(images, boxes):
    catalog, queries, variants = [], [], []
    preview = Image.new("RGB", (160, 80 * sum(len(p[1]) for p in PLAN.values())), "#252630")
    row = 0
    for name, (role, labels) in PLAN.items():
        for label in labels:
            cell = crop(images[name], boxes[name][label])
            sample = features(cell)
            preview.paste(cell.resize((80, 80)), (0, row * 80))
            if sample is not None:
                rgb, mask = sample
                icon = Image.fromarray((rgb * 255).round().astype(np.uint8))
                preview.paste(icon, (88, row * 80 + 8), Image.fromarray(mask))
            elif role != "query":
                raise ValueError(f"No foreground: {name} {label}")
            if role == "query":
                queries.append((name, label, cell))
            else:
                (catalog if role == "template" else variants).append((label, sample))
            row += 1

    counts = dict(correct=0, wrong=0, rejected=0)
    rows = []
    for name, expected, cell in queries:
        result = identify(cell, catalog)
        actual = result["label"]
        outcome = "rejected" if actual is None else "correct" if actual == expected else "wrong"
        counts[outcome] += 1
        rows.append(dict(source=name, expected=expected, outcome=outcome, **result))
    pairs = [dict(left=a, right=b, similarity=score(x, y))
             for i, (a, x) in enumerate(variants) for b, y in variants[i+1:]]
    pairs.sort(key=lambda pair: -pair["similarity"])
    return dict(counts=counts, queries=rows, variant_pairs=pairs), preview


def annotate(images, path, hashes, boxes):
    import tkinter as tk
    from PIL import ImageTk

    tasks = [(name, label) for name, (_, labels) in PLAN.items() for label in labels]
    window = tk.Tk()
    window.title("MPPB")
    hint = tk.Label(window)
    hint.pack()
    canvas = tk.Canvas(window, highlightthickness=0)
    canvas.pack()
    index = next((i for i, (n, k) in enumerate(tasks) if k not in boxes[n]), 0)
    start = None

    def show():
        nonlocal start
        start = None
        if index == len(tasks):
            window.destroy()
            return
        name, label = tasks[index]
        im = images[name].copy()
        im.thumbnail((int(window.winfo_screenwidth()*.9), int(window.winfo_screenheight()*.8)))
        hint.config(text=f"{index+1}/{len(tasks)}  {name}  {label}   拖选完整单格，退格键回上一步，Esc 退出")
        canvas.photo = ImageTk.PhotoImage(im)
        canvas.config(width=im.width, height=im.height)
        canvas.delete("all")
        canvas.create_image(0, 0, anchor="nw", image=canvas.photo)
        for key, (l,t,r,b) in boxes[name].items():
            sx, sy = im.width/images[name].width, im.height/images[name].height
            canvas.create_rectangle(l*sx,t*sy,r*sx,b*sy,outline="yellow" if key == label else "cyan")

    def press(e):
        nonlocal start
        start = (e.x, e.y)

    def drag(e):
        canvas.delete("selection")
        if start:
            canvas.create_rectangle(*start, e.x, e.y, outline="lime", tags="selection")

    def release(e):
        nonlocal index
        if not start:
            return
        name, label = tasks[index]
        w, h = images[name].size
        def bounds(a, b, length, shown):
            return sorted(round(max(0, min(shown, v))*length/shown) for v in (a,b))
        l,r = bounds(start[0], e.x, w, canvas.photo.width())
        t,b = bounds(start[1], e.y, h, canvas.photo.height())
        if min(r-l,b-t) < 12:
            return
        boxes[name][label] = [l,t,r,b]
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(hashes=hashes, boxes=boxes), indent=2), encoding="utf8")
        tmp.replace(path)
        index += 1
        show()

    def back(event):
        nonlocal index
        index = max(0, index-1)
        show()

    canvas.bind("<Button-1>", press)
    canvas.bind("<B1-Motion>", drag)
    canvas.bind("<ButtonRelease-1>", release)
    window.bind("<BackSpace>", back)
    window.bind("<Escape>", lambda e: window.destroy())
    show()
    window.mainloop()
    return index == len(tasks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("assets/private"))
    parser.add_argument("--annotate", action="store_true")
    args = parser.parse_args()
    root = args.root
    path = root / "boxes.json"
    try:
        images, hashes = load_images(root)
        boxes = {name: {} for name in PLAN}
        if path.exists():
            data = json.loads(path.read_text(encoding="utf8"))
            if data["hashes"] != hashes:
                parser.error("Screenshots changed. Use a new --root for a new set.")
            boxes = data["boxes"]
        if args.annotate and not annotate(images, path, hashes, boxes):
            return
        if any(k not in boxes[n] for n, (_, labels) in PLAN.items() for k in labels):
            parser.error("Incomplete boxes. Run with --annotate.")
        report, preview = evaluate(images, boxes)
        preview.save(root / "preview.png")
        (root / "report.json").write_text(json.dumps(dict(hashes=hashes, boxes=boxes, **report),
                                                      indent=2), encoding="utf8")
        print(report["counts"])
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
