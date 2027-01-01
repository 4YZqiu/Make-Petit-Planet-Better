"""Offline matching for cropped inventory cells. No game interaction."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, ImageFilter


class Icon(tuple):
    """Preserve (rgb, mask) unpacking while caching per-icon statistics."""

    def __new__(cls, rgb, mask):
        icon = super().__new__(cls, (rgb, mask))
        icon.soft = _soft_mask(mask)
        icon.energy = (icon.soft ** 2).sum()
        icon.bud = _bud_color(rgb, mask)
        return icon


def features(image):
    tile = ImageOps.fit(image.convert("RGBA"), (80, 80))
    pixels = np.asarray(tile, dtype=np.float32)
    rgb = pixels[:, :, :3]
    y, x = np.indices((80, 80))
    inside = (x >= 6) & (x < 74) & (y >= 6) & (y < 74)
    inside &= ~((x >= 44) & (y >= 55))
    mask = inside & (pixels[:, :, 3] > 100)
    if pixels[inside, 3].mean() > 245:
        # Ignore dark outlines that blend into the construction bar.
        # Use the cell interior to avoid rounded corners and hover borders.
        background = np.median(rgb[inside], axis=0)
        mask &= ((x-39.5)**2 + (y-39.5)**2 < 36**2)
        mask &= np.linalg.norm(rgb - background, axis=2) > 38
        mask &= (np.ptp(rgb, axis=2) >= 36) | (rgb.min(axis=2) > 175)
    # A lone compression speck can expand the bounding box. Keep thin stems
    # and diagonally connected details by requiring only one neighbour.
    padded = np.pad(mask, 1)
    nearby = np.zeros_like(mask)
    for dy in range(3):
        for dx in range(3):
            if (dy, dx) != (1, 1):
                nearby |= padded[dy:dy+80, dx:dx+80]
    mask &= nearby
    if not 80 <= mask.sum() <= 3500:
        return None
    ys, xs = np.where(mask)
    # Trim sparse fringe pixels left by anti-aliasing on coloured cells.
    left, right = np.percentile(xs, [3, 97]).astype(int)
    top, bottom = np.percentile(ys, [3, 97]).astype(int)
    box = (left, top, right+1, bottom+1)
    rgba = pixels.astype(np.uint8)
    rgba[:, :, 3] = mask * 255
    icon = ImageOps.pad(Image.fromarray(rgba).crop(box), (64, 64))
    data = np.asarray(icon, dtype=np.float32) / 255
    return Icon(data[:, :, :3], data[:, :, 3] > .5)


def _soft_mask(mask):
    blurred = Image.fromarray(mask.astype(np.uint8)*255).filter(ImageFilter.GaussianBlur(1.6))
    return np.asarray(blurred, dtype=np.float32)/255


def _bud_color(rgb, mask):
    # Separate petal colours from green stems shared by variants.
    r, g, b = rgb.transpose(2, 0, 1)
    # Ivory petals can be slightly greener than red after screenshot compression.
    # Keep bright pixels with all three channels high, even if green dominates.
    pale = rgb.min(axis=2) > .62
    buds = mask & (rgb.max(axis=2) > .48) & ((g < np.maximum(r, b) + .035) | pale)
    if buds.sum() < 12:
        return None
    return np.percentile(rgb[buds], 75, axis=0)


def _shape(a, b):
    return 2 * (a.soft * b.soft).sum() / (a.energy + b.energy)


def score(a, b):
    a = a if isinstance(a, Icon) else Icon(*a)
    b = b if isinstance(b, Icon) else Icon(*b)
    return _compare(a, b, _shape(a, b))


def _compare(a, b, shape):
    rgb, mask = a
    other, region = b
    overlap = mask & region
    if not overlap.any():
        return 0.0
    delta = np.max(np.abs(rgb[overlap] - other[overlap]), axis=1)
    color = np.mean(np.minimum(1, delta * 2))
    first, second = a.bud, b.bud
    if first is not None and second is not None:
        color = .55*color + .45*min(1., np.max(np.abs(first-second))*2)
    return float(shape * (1 - .75 * color))


def identify(image, catalog, threshold=.76, margin=.035):
    target = features(image)
    scores = {}
    if target is not None:
        # Colour can only lower the shape score. Process the best possible
        # matches first and stop once no remaining label can reach the top 3.
        pending = []
        for label, sample in catalog:
            if sample is not None:
                if not isinstance(sample, Icon):
                    sample = Icon(*sample)
                scores.setdefault(label, 0.0)
                pending.append((_shape(target, sample), label, sample))
        cutoff = 0.0
        best = {}
        for shape, label, sample in sorted(pending, key=lambda item: -item[0]):
            if shape < cutoff:
                break
            value = _compare(target, sample, shape)
            if value > scores[label]:
                scores[label] = best[label] = value
                if len(best) >= 3:
                    cutoff = sorted(best.values(), reverse=True)[2]
    ranked = sorted(scores.items(), key=lambda pair: -pair[1])
    result = dict(label=None, candidates=ranked[:3])
    if not ranked or ranked[0][1] < threshold:
        result["reason"] = "insufficient_match"
    elif len(ranked) > 1 and ranked[0][1] - ranked[1][1] < margin:
        result["reason"] = "ambiguous"
    else:
        result.update(label=ranked[0][0], reason="matched")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("image", type=Path)
    parser.add_argument("--box", type=int, nargs=4, metavar=("L","T","R","B"))
    args = parser.parse_args()
    samples = []
    for path in sorted(args.catalog.glob("*/*")):
        if path.suffix.lower() in {".png", ".webp", ".jpg", ".jpeg"}:
            with Image.open(path) as im:
                item = features(im)
                if item is not None:
                    samples.append((path.parent.name, item))
    if not samples:
        parser.error("No usable templates in catalog/<label>/")
    with Image.open(args.image) as im:
        if args.box:
            l, t, r, b = args.box
            if not (0 <= l < r <= im.width and 0 <= t < b <= im.height):
                parser.error("Invalid crop bounds")
            im = im.crop(args.box)
        print(json.dumps(identify(im, samples), ensure_ascii=False))


if __name__ == "__main__":
    main()

