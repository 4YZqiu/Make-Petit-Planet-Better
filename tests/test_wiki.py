import unittest
from pathlib import Path

from PIL import Image

from src.hover import load_catalog, lookup
from src.wiki_import import Plants


class WikiTests(unittest.TestCase):
    def parse(self, name, guide=None, host="patchwiki.biligame.com"):
        parser = Plants()
        if guide:
            parser.feed(f'<span data-x3="鲜花" data-p="{guide}" data-no="85"></span>')
        url = f"https://{host}/images/xbgd/thumb/"
        parser.feed(f'<tr data-param2="花株" data-name="{name}" data-param4="粉色" '
                    f'data-param3="3"><td><img alt="{name}" src="{url}48px-a.png" '
                    f'srcset="{url}96px-a.png 2x"></td></tr>')
        return parser.entries()

    def test_names(self):
        for guide, name in [("奶桃冰凌花", "奶桃冰凌花苞"), ("堇紫雏菊", "堇紫雏菊花苞")]:
            item = self.parse(name, guide)["085"]
            self.assertEqual(item["guide_name"], guide)
            self.assertEqual(item["rarity"], "3")
            self.assertTrue(item["source"].endswith("96px-a.png"))

    def test_unlinked(self):
        item = self.parse("白矮牵牛花苞")["wiki-白矮牵牛花苞"]
        self.assertIsNone(item["guide_name"])

    def test_bloom_and_bud(self):
        for name in ("奶桃冰凌花", "堇紫雏菊"):
            item = self.parse(name+"株", name)["bloom-085"]
            self.assertEqual(item["guide_id"], "085")
            self.assertEqual(item["stage"], "bloom")
        self.assertEqual(self.parse("奶桃冰凌花苗"), {})
        self.assertIsNone(self.parse("白矮牵牛株")["bloom-wiki-白矮牵牛株"]["guide_id"])

    def test_other_host(self):
        with self.assertRaises(ValueError):
            self.parse("白矮牵牛花苞", host="example.org")

    def test_private_wiki(self):
        root = Path(__file__).resolve().parents[1] / "assets/private"
        catalog = root / "wiki/catalog.json"
        query = root / "085/image(2).webp"
        if not catalog.exists() or not query.exists():
            self.skipTest("Local Wiki catalog or game screenshot unavailable")
        samples, entries = load_catalog(catalog)
        self.assertGreater(len(entries), 80)
        from src.flowers import identify
        for name in ("bag.png", "guide.png"):
            with Image.open(query.parent / name) as im:
                result = identify(im, samples)
            self.assertEqual(result["label"], "085")
        self.assertEqual(entries["085"]["name"], "奶桃冰凌花苞")
        if "bloom-085" in entries:
            self.assertEqual(entries["bloom-085"]["guide_id"], entries["085"]["guide_id"])
            with Image.open(query.parent / "image(1).webp") as guide:
                flower = guide.crop((1524, 575, 1644, 695))
            self.assertEqual(identify(flower, samples)["label"], "bloom-085")
        # Player confirmed the highlighted stack of 42 is red (082).
        # Only the bag and guide in this legacy folder show 085.
        with Image.open(query) as im:
            for size in (im.size, (1600, 1000), (1920, 1200), (2560, 1600)):
                with self.subTest(size=size):
                    frame = im if size == im.size else im.resize(size)
                    result = lookup(frame, samples, entries)
                    self.assertEqual(result["label"], "082")
                    self.assertEqual(result["entry"]["name"], "红冰凌花苞")

    def test_white_protea(self):
        from src.flowers import identify
        root = Path(__file__).resolve().parents[1] / "assets/private"
        catalog = root / "wiki/catalog.json"
        if not catalog.exists() or not (root / "image.webp").exists():
            self.skipTest("Local construction bar or catalog unavailable")
        samples, entries = load_catalog(catalog)
        if "bloom-008" not in entries:
            self.skipTest("Bloom catalog unavailable")
        with Image.open(root / "image.webp") as bar:
            for dx in (-2, 0, 2):
                cell = bar.crop((1462+dx, 103, 1594+dx, 235))
                for size in (106, 132, 165):
                    with self.subTest(dx=dx, size=size):
                        result = identify(cell.resize((size, size)), samples)
                        self.assertEqual(result["label"], "bloom-008")
