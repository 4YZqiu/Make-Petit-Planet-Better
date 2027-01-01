import sys
import unittest
from unittest.mock import Mock, patch

if sys.platform == "win32":
    from src.live import MODES, Panel, anchor


@unittest.skipUnless(sys.platform == "win32", "Windows panel")
class LiveTests(unittest.TestCase):
    def test_tip_allows_recording(self):
        import ctypes as ct
        from src.live import Tip, user
        tip = Tip()
        try:
            affinity = ct.c_uint()
            self.assertTrue(user.GetWindowDisplayAffinity(
                ct.c_void_p(tip.hwnd), ct.byref(affinity)))
            self.assertEqual(affinity.value, 0)
        finally:
            tip.close()

    def test_overlay_clear_of_capture_strip(self):
        for height in (720, 1080, 1440, 1600, 2160):
            x, y = -2560, -180
            screen = (x, y, x+2560, y+height)
            box = (2370, int(.86*height), 2520, int(.96*height))
            for mode in MODES:
                points = [anchor(mode, screen, box, (x+2490, y+row), (442, 76))
                          for row in (box[1], box[3]-1)]
                for left, top in points:
                    self.assertLess(top+76, y+int(.82*height))
                    self.assertLessEqual(left+442, screen[2])
                if mode == MODES[1]:
                    self.assertLess(points[0][1], points[1][1])

    def test_follow_distance_at_1600p(self):
        screen = (0, 0, 2560, 1600)
        box = (1488, 1379, 1648, 1542)
        for row, expected_bottom in [(1379, 1252), (1460, 1279), (1541, 1306)]:
            x, y = anchor(MODES[1], screen, box, (1560, row), (442, 76))
            self.assertEqual((x, y+76), (1580, expected_bottom))

    def test_tiny_window_hides_tip(self):
        self.assertIsNone(anchor(MODES[0], (0, 0, 600, 60),
                                 (80, 50, 90, 58), (82, 54), (200, 52)))

    def test_anchor(self):
        for mode in MODES:
            for offset in (0, -2560):
                screen = (offset, 0, offset+2560, 1600)
                for left in (0, 1450, 2399):
                    box = (left, 1380, left+160, 1540)
                    mouse = (offset+left+80, 1440)
                    x, y = anchor(mode, screen, box, mouse, (442, 52))
                    self.assertTrue(offset <= x <= offset+2560-442)
                    self.assertTrue(0 <= y <= 1548)
                    if mode == MODES[0]:
                        self.assertLess(y+52, box[1])
                    self.assertIsNone(anchor(mode, screen, box, (offset, 5), (442, 52)))

    def test_hidden_on_focus_change(self):
        panel = Mock()
        panel.target = (11, 22)
        with patch("src.live.active", return_value=(12, 33)), patch("src.live.grab") as grab:
            Panel.scan(panel)
            grab.assert_not_called()
            panel.tip.hide.assert_called_once()

    def test_pause(self):
        panel = Mock()
        panel.timer = "after1"
        Panel.stop(panel)
        panel.root.after_cancel.assert_called_once_with("after1")
        panel.tip.hide.assert_called_once()
        self.assertIsNone(panel.target)

    def test_unknown(self):
        from src.appearance import Settings, render
        self.assertIsNotNone(render(None, Settings(), 1600).getbbox())


    def test_move_while_recognition_busy(self):
        panel = Mock()
        panel.target = (11, 22)
        panel.screen = (0, 0, 2560, 1600)
        panel.current = ((1488, 1379, 1648, 1542), "082")
        panel.pending.done.return_value = False
        with patch("src.live.active", return_value=panel.target), patch(
                "src.live.bounds", return_value=panel.screen), patch(
                "src.live.cursor", side_effect=[(1520, 1450), (1570, 1450), (1700, 1450)]):
            for _ in range(3):
                Panel.scan(panel)
        self.assertEqual(panel.tip.draw.call_count, 2)
        panel.tip.hide.assert_called_once()
        panel.pool.submit.assert_not_called()

    def test_stale_result_on_cell_change(self):
        panel = Mock()
        panel.target = (11, 22)
        panel.screen = (0, 0, 2560, 1600)
        panel.pending.result.return_value = ((1488, 1379, 1648, 1542), "082")
        with patch("src.live.active", return_value=panel.target), patch(
                "src.live.bounds", return_value=panel.screen), patch(
                "src.live.cursor", return_value=(1700, 1450)):
            Panel.scan(panel)
        panel.tip.draw.assert_not_called()
        panel.pool.submit.assert_called_once()

    def test_local_capture(self):
        from pathlib import Path
        from PIL import Image
        from src.live import load_catalog, recognize
        root = Path(__file__).resolve().parents[1] / "assets/private"
        path = root / "085/image(2).webp"
        if not path.exists() or not (root / "wiki/catalog.json").exists():
            self.skipTest("Local screenshot and catalog required")
        catalog = load_catalog(root / "wiki/catalog.json")
        with Image.open(path) as im:
            frame = im.resize((2560, 1600))
        def capture(rect):
            x, y, r, b = rect
            self.assertEqual((r-x, b-y), (512, 288))
            return frame.crop((x+2560, y, r+2560, b))
        with patch("src.live.active", return_value=(11, 22)), patch("src.live.grab", capture):
            for x in (1490, 1560, 1647):
                box, entry = recognize((11, 22), (-2560, 0, 0, 1600), (x-2560, 1450), catalog)
                self.assertEqual(box, (1488, 1379, 1648, 1542))
                self.assertEqual(entry["name"], "红冰凌花苞")


    def test_persist_and_recover(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from src.appearance import Settings, STYLES
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            self.assertEqual(Settings.load(path), Settings())
            for style in STYLES:
                prefs = Settings(style, MODES[1], "大", 70, False, False)
                prefs.save(path)
                self.assertEqual(Settings.load(path), prefs)
            path.write_text('{"opacity":0,"icon":1,"style":"invalid"}')
            self.assertEqual(Settings.load(path), Settings())
            path.write_text("{")
            self.assertEqual(Settings.load(path), Settings())

    def test_appearance(self):
        from src.appearance import Settings, STYLES, render
        entry = dict(name="奶桃冰凌花苞", rarity="3")
        for style in STYLES:
            small = render(entry, Settings(style, size="小", opacity=60), 1600)
            large = render(entry, Settings(style, size="大"), 1600)
            self.assertLess(small.width, large.width)
            self.assertEqual(small.getchannel("A").getextrema(), (0, 153))
            self.assertIs(large, render(entry, Settings(style, size="大"), 1600))
            no_rank = render(entry, Settings(style, size="大", quality=False), 1600)
            self.assertEqual(large.width == no_rank.width, style == STYLES[2])

    def test_modern_transparent_frame(self):
        from src.appearance import Settings, STYLES, render
        for size in ("小", "中", "大"):
            image = render(dict(name="奶桃冰凌花苞", rarity="3"),
                           Settings(style=STYLES[1], size=size, opacity=100), 1600)
            x = image.width // 2
            self.assertEqual(image.getpixel((x, 0))[:3], (255, 255, 255))
            self.assertGreater(image.getpixel((x, 0))[3], 200)
            self.assertEqual(image.getpixel((x, 6))[3], 0)
            self.assertEqual(image.getpixel((0, 0))[3], 0)
