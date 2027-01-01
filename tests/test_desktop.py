"""Local desktop state tests without creating windows."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
import logging

from src.desktop import Modules, configure_log


class DesktopTests(TestCase):
    def test_disabled_module_stops_and_stays_disabled(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "modules.json"
            modules = Modules(path)
            stop = Mock()
            modules.register("flowers", "花卉提示", stop)
            self.assertTrue(modules.flags["flowers"])
            modules.enable("flowers", False)
            stop.assert_called_once()
            restored = Modules(path)
            restored.register("flowers", "花卉提示", stop)
            self.assertFalse(restored.flags["flowers"])
            restored.enable("flowers", True)
            self.assertTrue(Modules(path).flags["flowers"])
            stop.assert_called_once()

    def test_invalid_settings(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "modules.json"
            path.write_text('{"flowers":"false"}')
            self.assertEqual(Modules(path).flags, {})
            path.write_text("{")
            self.assertEqual(Modules(path).flags, {})

    def test_rotating_log(self):
        with TemporaryDirectory() as tmp, patch("src.desktop.LOG", logging.Logger("test")) as log:
            path = configure_log(Path(tmp))
            try:
                log.handlers[0].maxBytes = 60
                for i in range(10):
                    log.info("测试日志 %d", i)
                self.assertIn("测试日志 9", path.read_text(encoding="utf8"))
                self.assertEqual(len(list(Path(tmp).glob("mppb.log*"))), 4)
            finally:
                log.handlers[0].close()

    def test_disabled_navigation_and_actions(self):
        from src.desktop import Desktop
        desk = Mock()
        title = "花卉提示"
        desk.modules.registered = {"flowers": (title, Mock())}
        desk.links = {title: Mock()}
        for enabled in (False, True):
            desk.modules.flags = {"flowers": enabled}
            Desktop.apply(desk, "flowers")
            desk.links[title].configure.assert_called_with(
                text=title if enabled else "花卉提示（停用）")
            for button in (desk.bind_button, desk.pause_button):
                self.assertEqual(button.configure.call_args.kwargs["state"],
                                 "normal" if enabled else "disabled")

    def test_toggle_before_callback(self):
        from src.desktop import Switch
        switch = Mock()
        switch.variable.get.return_value = False
        Switch.toggle(switch)
        switch.variable.set.assert_called_once_with(True)
        switch.sync.assert_called_once()
        switch.action.assert_called_once()

    def test_log_hint_by_version(self):
        from src.desktop import log_hint
        self.assertIn("不写入游戏画面或鼠标坐标", log_hint("0.2.1-dev"))
        self.assertNotIn("不写入", log_hint("0.2.1"))
        self.assertIn("仅保存在本机", log_hint("0.2.1"))

    def test_flower_quality_palette(self):
        from src.appearance import COLORS
        self.assertEqual(COLORS, {"1": "#ccccc7", "3": "#85b6bc",
                                 "4": "#9f86a5", "5": "#d3a73d"})
