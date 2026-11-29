from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from image_tools.cli import main


class CommandLineTests(unittest.TestCase):
    def test_folder_conversion_and_report(self):
        with tempfile.TemporaryDirectory(prefix="image-tools-cli-") as directory:
            root = Path(directory)
            path = root / "sample.png"
            Image.new("RGBA", (200, 100), "red").save(path)
            report = root / "report.json"
            stdout = StringIO()
            with redirect_stdout(stdout):
                status = main(["batch", str(path), "--output", str(root / "out"), "--width", "80",
                               "--format", "webp", "--rename", "photo_{num:03d}", "--report", str(report)])
            self.assertEqual(status, 0)
            self.assertTrue(report.exists())
            with Image.open(root / "out" / "photo_001.webp") as image:
                self.assertEqual(image.size, (80, 40))
            self.assertIn("1 completed", stdout.getvalue())

    def test_invalid_input_and_settings_have_nonzero_exit_code(self):
        with tempfile.TemporaryDirectory(prefix="image-tools-cli-") as directory:
            with redirect_stderr(StringIO()):
                self.assertEqual(main(["batch", "missing.png", "-o", directory]), 2)
                self.assertEqual(main(["batch", "missing.png", "-o", directory, "--quality", "200"]), 2)


if __name__ == "__main__":
    unittest.main()
