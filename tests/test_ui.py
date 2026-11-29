"""Exercise the real event queue, previews and export through the desktop UI."""

from pathlib import Path
import tempfile
import time
import tkinter as tk
from unittest.mock import patch
import unittest

from PIL import Image

from image_tools.settings import Settings
from image_tools.ui.app import ImageToolsApp


class DesktopTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Display unavailable: {exc}")
        self.root.withdraw()
        self.app = ImageToolsApp(self.root)
        self.addCleanup(self.app.close)
        self.directory = tempfile.TemporaryDirectory(prefix="image-tools-ui-")
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "test image.png"
        Image.new("RGBA", (160, 100), "red").save(self.path)

    def wait_for(self, condition, timeout=20):
        deadline = time.monotonic() + timeout
        while not condition() and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.02)
        self.assertTrue(condition(), "Desktop operation did not complete")

    def test_import_preview_settings_and_export(self):
        self.app.add_paths([self.path])
        self.wait_for(lambda: not self.app.busy)
        self.assertEqual(len(self.app.images), 1)
        self.wait_for(lambda: self.app.preview.images[1] is not None)
        settings = Settings()
        settings.output.format = "png"
        settings.resize.mode = "width"
        settings.resize.width = 80
        self.app.settings.apply(settings)
        self.assertEqual(self.app.settings.read(), settings)
        self.wait_for(lambda: self.app.preview.images[1] is not None and self.app.preview.images[1].size == (80, 50))
        self.app.output_dir.set(str(Path(self.directory.name) / "out"))
        with patch("image_tools.ui.app.messagebox.showerror") as errors:
            self.app.process()
            self.wait_for(lambda: not self.app.busy)
            errors.assert_not_called()
        self.assertEqual(self.app.report.successful, 1)
        self.assertTrue(Path(self.app.report.outputs[0]).exists())

    def test_clearing_selection_invalidates_inflight_preview(self):
        self.app.add_paths([self.path])
        self.wait_for(lambda: not self.app.busy)
        self.app.clear()
        self.root.update()
        self.wait_for(lambda: self.app.preview_timer is None)
        self.assertEqual(self.app.images, [])
        self.assertEqual(self.app.preview.images, [None, None])

    def test_export_controls_remain_visible_at_minimum_window_size(self):
        self.root.geometry("1000x660")
        self.root.deiconify()
        self.root.update()
        bottom = self.root.winfo_rooty() + self.root.winfo_height()
        self.assertTrue(self.app.run_button.winfo_viewable())
        self.assertLessEqual(self.app.run_button.winfo_rooty() + self.app.run_button.winfo_height(), bottom)
        self.assertGreaterEqual(self.app.run_button.winfo_rooty(), self.root.winfo_rooty())
        self.assertTrue(self.app.info_button.winfo_viewable())
        self.assertGreaterEqual(self.app.info_button.winfo_height(), self.app.info_button.winfo_reqheight())


if __name__ == "__main__":
    unittest.main()
