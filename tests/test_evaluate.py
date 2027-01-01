import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw
from src.evaluate import PLAN, load_images, main, crop


class Evaluation(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        colors = ["red", "blue", "yellow", "purple", "cyan", "orange"]
        boxes = {}
        for i, (name, (role, labels)) in enumerate(PLAN.items()):
            im = Image.new("RGB", (80*len(labels), 80), (110+i*5, 110, 110))
            boxes[name] = {}
            for j, key in enumerate(labels):
                x = j*80
                boxes[name][key] = [x, 0, x+80, 80]
                if role == "query" and j == 2:
                    continue
                color = colors[4 if key == "slot7" else 0 if role == "query" and j == 1 else j]
                ImageDraw.Draw(im).ellipse((x+19+i, 18, x+53+i, 52), fill=color)
            im.save(self.root / name, lossless=True)
        _, hashes = load_images(self.root)
        (self.root / "boxes.json").write_text(json.dumps(dict(hashes=hashes, boxes=boxes)))

    def run_cli(self):
        with patch.object(sys, "argv", ["evaluate", "--root", str(self.root)]):
            main()

    def test_report(self):
        self.run_cli()
        result = json.loads((self.root / "report.json").read_text())
        self.assertEqual(result["counts"], dict(correct=3, wrong=1, rejected=1))
        self.assertEqual(len(result["variant_pairs"]), 15)
        with Image.open(self.root / "preview.png") as preview:
            self.assertEqual(preview.size, (160, 1280))

    def test_duplicate(self):
        (self.root / "image(1).webp").write_bytes((self.root / "image.webp").read_bytes())
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            load_images(self.root)

    def test_stale(self):
        Image.new("RGB", (40,40)).save(self.root / "image.webp")
        with patch("sys.stderr"), self.assertRaises(SystemExit):
            self.run_cli()
        self.assertFalse((self.root / "report.json").exists())

    def test_bounds(self):
        with self.assertRaises(ValueError):
            crop(Image.new("RGB", (20,20)), (-1,0,15,15))


class PrivateScreenshots(unittest.TestCase):
    def test_mppb_four_screenshots(self):
        root = Path(__file__).resolve().parents[1] / "assets" / "private"
        path = root / "boxes.json"
        if not path.exists():
            self.skipTest("Local screenshot annotations unavailable")
        from src.evaluate import evaluate
        images, hashes = load_images(root)
        data = json.loads(path.read_text(encoding="utf8"))
        self.assertEqual(hashes, data["hashes"])
        report, _ = evaluate(images, data["boxes"])
        self.assertEqual(report["counts"], dict(correct=5, wrong=0, rejected=0))
        self.assertLess(max(p["similarity"] for p in report["variant_pairs"]), .76)
