import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from src.hover import hover_box, load_catalog, lookup


class FrameTests(unittest.TestCase):
    def test_no_frame_or_multiple(self):
        im = Image.new("RGB", (1600, 1000), "#554e45")
        self.assertIsNone(hover_box(im))
        draw = ImageDraw.Draw(im)
        draw.rounded_rectangle((50, 851, 161, 962), 26, outline="ivory", width=7)
        self.assertIsNotNone(hover_box(im))
        draw.rounded_rectangle((200, 851, 311, 962), 26, outline="ivory", width=7)
        self.assertIsNone(hover_box(im))

    def test_private_frame_scaling(self):
        root = Path(__file__).resolve().parents[1] / "assets/private/085"
        if not (root / "catalog.json").exists():
            self.skipTest("Local 085 sample unavailable")
        samples, entries = load_catalog(root / "catalog.json")
        for name in ["image.webp", "image(1).webp"]:
            with Image.open(root / name) as im:
                self.assertIsNone(hover_box(im))
        with Image.open(root / "image(2).webp") as im:
            for frame in (im, im.resize((1600, 1000)), im.resize((2560, 1600))):
                for sample in samples:
                    result = lookup(frame, [sample], entries)
                    self.assertIsNotNone(result["box"])
                    self.assertTrue(result["candidates"])
            from src.flowers import identify
            for x in (1115, 1394):
                self.assertIsNone(identify(im.crop((x-64, 1104, x+64, 1232)), samples)["label"])

