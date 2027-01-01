import unittest
from PIL import Image, ImageDraw
from src.flowers import features, identify


def flower(color, bg="gray", offset=0):
    im = Image.new("RGB", (80, 80), bg)
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, 0, 79, 79), outline="white", width=4)
    draw.line((36+offset, 28, 36+offset, 64), fill="green", width=5)
    draw.ellipse((21+offset, 13, 51+offset, 41), fill=color)
    draw.text((51, 59), "99" if offset else "1", fill="white", font_size=15)
    return im


class Recognition(unittest.TestCase):
    def setUp(self):
        self.samples = [(c, features(flower(c))) for c in ("red", "blue")]

    def test_shift_background_count(self):
        for color in ("red", "blue"):
            query = flower(color, "#8060ac", 3).resize((112, 112))
            self.assertEqual(identify(query, self.samples)["label"], color)

    def test_unknown(self):
        self.assertIsNone(identify(flower("yellow"), self.samples)["label"])

    def test_empty(self):
        self.assertIsNone(identify(Image.new("RGB", (80,80)), self.samples)["label"])

    def test_close_variants(self):
        self.samples.append(("scarlet", features(flower("#fe0000"))))
        self.assertEqual(identify(flower("red", "gray", 2), self.samples)["reason"], "ambiguous")

    def test_multiple_examples(self):
        self.assertEqual(identify(flower("blue", "gray", 2), self.samples*2)["label"], "blue")
    def test_isolated_noise(self):
        im = flower("red")
        im.putpixel((70, 9), (255,255,255))
        self.assertEqual(identify(im, self.samples)["label"], "red")
