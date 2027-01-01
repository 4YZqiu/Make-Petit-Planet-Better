"""Offline construction-bar hover lookup. Coordinates use screenshot pixels."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from .flowers import features, identify


def _runs(line):
    edges = np.flatnonzero(np.diff(np.r_[False, line, False]))
    return zip(edges[::2], edges[1::2])


def hover_box(image):
    """Find a single light rounded frame with a dark centre in the bottom bar."""
    w, h = image.size
    y0 = int(.82*h)
    return bar_box(image.crop((0, y0, w, h)), h, 0, y0)


def bar_box(strip, h, x0, y0):
    """Return client coordinates for a cropped strip of a frame of height h."""
    rgb = np.asarray(strip.convert("RGB"))
    white = (rgb.min(axis=2) > 202) & (rgb.max(axis=2) > 235)
    boxes = set()
    # At mid-height the frame has two thin, pale vertical sides.
    stripes = [(int(l), int(r)) for l, r in _runs(white.sum(axis=0) > .047*h)
               if .002*h <= r-l <= .014*h]
    for l, a in stripes:
        for b, r in stripes:
            side = r-l
            if not .085*h < side < .14*h:
                continue
            mid = white[:, l+side//4:r-side//4]
            bands = [(int(t), int(d)) for t, d in _runs(mid.mean(axis=1) > .8)
                     if .02*side <= d-t <= .13*side]
            for top, inner_top in bands:
                for inner_bottom, bottom in bands:
                    if abs(bottom-top-side) > .07*side:
                        continue
                    centre = slice(top+side//4, bottom-side//4)
                    if min(white[centre, l:a].mean(), white[centre, b:r].mean()) < .7:
                        continue
                    if np.median(rgb[centre, a:b]) > 165:
                        continue
                    boxes.add((x0+a, y0+inner_top, x0+b, y0+inner_bottom))
    return boxes.pop() if len(boxes) == 1 else None


def lookup(image, catalog, entries):
    box = hover_box(image)
    if not box:
        return dict(label=None, box=None, reason="no_unique_frame", entry=None)
    result = identify(image.crop(box), catalog)
    return dict(**result, box=box, entry=entries.get(result["label"]))


def load_catalog(path):
    entries = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(entries, dict) or not entries:
        raise ValueError("Empty or invalid catalog")
    samples = []
    for label, entry in entries.items():
        if not isinstance(entry.get("templates"), list) or not entry["templates"]:
            raise ValueError("Missing templates")
        for filename in entry["templates"]:
            with Image.open(path.parent / filename) as im:
                sample = features(im)
                if entry.get("stage") == "bloom" and "A" in im.getbands():
                    # Match the dark construction bar as well as transparent art.
                    base = Image.new("RGBA", im.size, "#595349")
                    dark = features(Image.alpha_composite(base, im.convert("RGBA")))
                    if dark is not None:
                        samples.append((label, dark))
            if sample is None:
                raise ValueError(f"Empty template: {filename}")
            samples.append((label, sample))
    return samples, entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    with Image.open(args.image) as im:
        print(json.dumps(lookup(im, *load_catalog(args.catalog)), ensure_ascii=False))


if __name__ == "__main__":
    main()

