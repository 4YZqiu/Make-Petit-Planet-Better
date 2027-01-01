from concurrent.futures import CancelledError
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from PIL import Image, ImageDraw

from src.hover import load_catalog
from src.wiki_import import build_catalog


class SetupTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.manifest = self.root / "catalog.json"
        self.pages = ['<span data-x3="鲜花" data-p="红花" data-no="2"></span>',
                      ''.join(f'<tr data-name="{name}" data-param2="花株" data-param3="3" '
                              f'data-param4="红"><img alt="{name}" '
                              f'src="https://patchwiki.biligame.com/images/xbgd/{i}.png"></tr>'
                              for i, name in enumerate(("红花苞", "红花株")))]
        im = Image.new("RGBA", (96, 96))
        ImageDraw.Draw(im).ellipse((25, 15, 65, 73), fill="red")
        data = BytesIO()
        im.save(data, format="PNG")
        self.png = data.getvalue()

    @patch("src.wiki_import.download")
    def test_setup_and_protect_existing(self, download):
        download.side_effect = [p.encode() for p in self.pages] + [self.png]*2
        self.assertEqual(build_catalog(self.root, online=True), 2)
        self.assertEqual(set(load_catalog(self.manifest)[1]), {"002", "bloom-002"})
        before = self.manifest.read_bytes()
        with self.assertRaises(FileExistsError):
            build_catalog(self.root, online=True)
        self.assertEqual(download.call_count, 4)
        self.assertEqual(before, self.manifest.read_bytes())

    @patch("src.wiki_import.download")
    def test_retry_reuses_valid_cache(self, download):
        def response(url, limit):
            if url.endswith("1.png"):
                raise TimeoutError
            return self.png
        for filename, page in zip(("page.html", "mat.html"), self.pages):
            (self.root / filename).write_text(page, encoding="utf8")
        download.side_effect = response
        with self.assertRaises(TimeoutError):
            build_catalog(self.root)
        self.assertFalse(self.manifest.exists())
        download.reset_mock()
        download.side_effect = None
        download.return_value = self.png
        self.assertEqual(build_catalog(self.root), 2)
        self.assertEqual(download.call_count, 1)

    @patch("src.wiki_import.download")
    def test_cancel(self, download):
        cancel = Event()
        cancel.set()
        with self.assertRaises(CancelledError):
            build_catalog(self.root, online=True, cancel=cancel)
        download.assert_not_called()
        self.assertFalse(self.manifest.exists())

    @patch("src.wiki_import.download", return_value=b"<html></html>")
    def test_invalid_page(self, download):
        with self.assertRaises(ValueError):
            build_catalog(self.root, online=True)
        self.assertFalse(self.manifest.exists())

    @patch("src.wiki_import.download")
    def test_first_launch_until_binding(self, download):
        import sys
        import time
        if sys.platform != "win32":
            self.skipTest("Windows panel")
        from src import live
        download.side_effect = [p.encode() for p in self.pages] + [self.png]*2
        with patch.object(live, "ROOT", self.root):
            window = live.tk.Tk()
            window.withdraw()
            panel = live.Panel(window)
            try:
                setup = panel.setup
                setup.other.invoke()
                panel.arm()
                self.assertIsNone(panel.timer)
                download.assert_not_called()
                setup.action.invoke()
                deadline = time.monotonic() + 10
                while setup.job and time.monotonic() < deadline:
                    window.update()
                    time.sleep(.02)
                self.assertIsNone(setup.job)
                self.assertTrue((self.root / "wiki/catalog.json").exists())
                setup.action.invoke()
                panel.arm()
                self.assertIsNotNone(panel.timer)
                self.assertEqual(len(panel.catalog[1]), 2)
            finally:
                panel.close()
            window = live.tk.Tk()
            window.withdraw()
            panel = live.Panel(window)
            try:
                self.assertIsNone(panel.setup)
                self.assertIsNone(panel.timer)
                self.assertEqual(download.call_count, 4)
            finally:
                panel.close()
